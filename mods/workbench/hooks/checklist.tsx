import { atom, read, update } from 'claude-code'
import type { Args, On } from 'claude-code'

import type { DevCheck, DevDrift, DevRuns, DevTopic } from '../types'
import {
  asRuns,
  asTally,
  asTopic,
  bareName,
  closeRuns,
  digest,
  digestPrompt,
  driftOf,
  forkPrompt,
  hasOpenRun,
  IDLE_MS,
  isCheckpoint,
  legacyKeys,
  MAX_TOKENS,
  MODEL_TIMEOUT_MS,
  NO_DRIFT,
  NO_RUNS,
  openRun,
  parseSnapshot,
  retitle,
  runsKey,
  sameDrift,
  sameRuns,
  skillEffect,
  SNAPSHOT_TIMEOUT_MS,
  snapshotArgv,
  snapshotTrees,
  staleKeys,
  TALLY,
  TALLY_TOOL,
  tallyText,
  topicKey,
  verdictTopic,
} from '../core/checklist'
import type { Snapshot } from '../core/checklist'
import { debug } from './state'
import type { Dollar } from './state'

type Ask = { sessionId: string; generation: number; serial: number }
type Pending = { ask: Ask; topic: DevTopic | null; answer: string }
type Outcome = 'settled' | 'retry'
export type Tracker = {
  isDirty: boolean
  isForking: boolean
  queued: Pending | undefined
  generation: number
  serial: number
  subagentSkills: Map<string, number>
  classifiedFromLog: string | undefined
  chain: Promise<void>
}

const runsAtom = atom({ plugin: 'workbench', key: 'runs' } as const, NO_RUNS)
const driftAtom = atom({ plugin: 'workbench', key: 'drift' } as const, NO_DRIFT)
const topicAtom = atom({ plugin: 'workbench', key: 'topic' } as const, null)

const KEPT_SESSIONS = 300
const TALLY_TOOL_MATCH = /^(?:mcp__workbench__)?findings$/

async function isCurrentSession($: Dollar, sessionId: string): Promise<boolean> {
  return (await $.session.id()) === sessionId
}

async function put($: Dollar, key: string, value: unknown): Promise<void> {
  await $.store.delete(key)
  await $.store.set(key, value)
}

async function touch($: Dollar, key: string): Promise<unknown> {
  const value = await $.store.get(key)
  if (value !== undefined) await put($, key, value)
  return value
}

async function saveRuns($: Dollar, sessionId: string, runs: DevRuns): Promise<void> {
  await put($, runsKey(sessionId), runs)
  if (await isCurrentSession($, sessionId)) await update($, runsAtom, () => runs)
}

async function saveTopic($: Dollar, sessionId: string, topic: DevTopic | null): Promise<void> {
  await put($, topicKey(sessionId), topic)
  if (await isCurrentSession($, sessionId)) await update($, topicAtom, () => topic)
}

async function storedTopic($: Dollar, sessionId: string): Promise<DevTopic | undefined> {
  return asTopic(await $.store.get(topicKey(sessionId)))
}

async function prune($: Dollar, sessionId: string): Promise<void> {
  const keys = await $.store.keys()
  const dropped = [...staleKeys(keys, KEPT_SESSIONS, sessionId), ...legacyKeys(keys)]
  await Promise.all(dropped.map(key => $.store.delete(key)))
}

async function takeSnapshot($: Dollar, trees: readonly string[]): Promise<Snapshot | undefined> {
  try {
    const ran = await $.process.run(snapshotArgv(trees), { cwd: await $.session.root(), timeoutMs: SNAPSHOT_TIMEOUT_MS })
    if (ran.exitCode === 0) return parseSnapshot(ran.stdout)
    debug($, `snapshot exited ${ran.exitCode}: ${ran.stderr.trim().slice(0, 200)}`)
  } catch (error) {
    debug($, `snapshot failed: ${String(error)}`)
  }
  return undefined
}

function serially($: Dollar, tracker: Tracker, work: () => Promise<void>): Promise<void> {
  const done = tracker.chain.then(work).catch(error => debug($, `checklist update failed: ${String(error)}`))
  tracker.chain = done
  return done
}

async function refreshRuns($: Dollar): Promise<void> {
  const sessionId = await $.session.id()
  const runs = await read($, runsAtom)
  if (Object.keys(runs).length === 0) {
    await update($, driftAtom, () => NO_DRIFT)
    return
  }
  const snapshot = await takeSnapshot($, snapshotTrees(runs))
  if (!(await isCurrentSession($, sessionId))) return
  const closed = closeRuns(runs, snapshot?.tree ?? null)
  if (!sameRuns(closed, runs)) await saveRuns($, sessionId, closed)
  const drift = driftOf(closed, snapshot)
  if (!sameDrift(drift, await read($, driftAtom))) await update($, driftAtom, () => drift)
}

async function startRun($: Dollar, check: DevCheck, open?: number): Promise<void> {
  if (hasOpenRun(await read($, runsAtom))) await refreshRuns($)
  const runs = openRun(await read($, runsAtom), check, await $.clock.now(), open)
  await saveRuns($, await $.session.id(), runs)
  await update($, driftAtom, drift => withoutCheck(drift, check))
}

const withoutCheck = (drift: DevDrift, check: DevCheck): DevDrift => {
  const { [check]: _, ...rest } = drift
  return rest
}

async function applyVerdict($: Dollar, tracker: Tracker, ask: Ask, text: string): Promise<void> {
  const known = (await storedTopic($, ask.sessionId)) ?? null
  const next = verdictTopic(text, known, await $.clock.now())
  if (next === undefined) return debug($, `unparseable verdict: ${text.slice(0, 200)}`)
  if (ask.generation !== tracker.generation) return
  if (next !== known || (await $.store.get(topicKey(ask.sessionId))) === undefined) await saveTopic($, ask.sessionId, next)
}

async function classifyFromLog($: Dollar, tracker: Tracker, ask: Ask): Promise<void> {
  const rows = digest(await $.session.messages())
  if (rows === '') return
  const reply = await $.model.complete({
    model: 'haiku',
    prompt: digestPrompt((await storedTopic($, ask.sessionId)) ?? null, rows),
    maxTokens: MAX_TOKENS,
    effort: 'low',
    timeoutMs: MODEL_TIMEOUT_MS,
  })
  if (reply.isAnswered) return applyVerdict($, tracker, ask, reply.text)
  debug($, `log classification unanswered: ${reply.reason}`)
}

async function classifyTurn($: Dollar, tracker: Tracker, pending: Pending): Promise<Outcome> {
  const reply = await $.model.fork({ prompt: forkPrompt(pending.topic, pending.answer) })
  if (reply.isAnswered) {
    debug($, `fork read ${reply.usage.cache_read_input_tokens} cached tokens`)
    await applyVerdict($, tracker, pending.ask, reply.text)
    return 'settled'
  }
  switch (reply.reason) {
    case 'nothing-to-fork':
      await classifyFromLog($, tracker, pending.ask)
      return 'settled'
    case 'api-error':
    case 'aborted':
      debug($, `fork unanswered: ${reply.reason}`)
      return 'retry'
    case 'empty-reply':
      debug($, 'fork gave an empty reply')
      return 'settled'
    default:
      debug($, `fork unanswered: ${String((reply as { reason: unknown }).reason)}`)
      return 'settled'
  }
}

function runClassification($: Dollar, tracker: Tracker, pending: Pending): void {
  if (pending.ask.serial !== tracker.serial) {
    tracker.isDirty = true
    return
  }
  if (tracker.isForking) {
    tracker.queued = pending
    return
  }
  tracker.isForking = true
  void classifyTurn($, tracker, pending)
    .then(async outcome => {
      if (outcome === 'retry' && (await isCurrentSession($, pending.ask.sessionId))) tracker.isDirty = true
    })
    .catch(error => debug($, `classification failed: ${String(error)}`))
    .finally(() => {
      tracker.isForking = false
      const queued = tracker.queued
      tracker.queued = undefined
      if (queued !== undefined) runClassification($, tracker, queued)
    })
}

function classifyFromLogLater($: Dollar, tracker: Tracker, ask: Ask): void {
  $.clock.after(1, () => {
    void classifyFromLog($, tracker, ask).catch(error => debug($, `classification failed: ${String(error)}`))
  })
}

async function hydrate($: Dollar, tracker: Tracker, sessionId: string, hasHistory: boolean): Promise<void> {
  const runs = asRuns(await touch($, runsKey(sessionId))) ?? NO_RUNS
  const storedTopicValue = await touch($, topicKey(sessionId))
  await update($, runsAtom, () => runs)
  await update($, driftAtom, () => NO_DRIFT)
  await update($, topicAtom, () => asTopic(storedTopicValue) ?? null)
  void serially($, tracker, () => refreshRuns($))
  if (storedTopicValue !== undefined || !hasHistory || tracker.classifiedFromLog === sessionId) return
  tracker.classifiedFromLog = sessionId
  classifyFromLogLater($, tracker, { sessionId, generation: tracker.generation, serial: tracker.serial })
}

function markDirty(tracker: Tracker): void {
  tracker.isDirty = true
  tracker.generation += 1
}

function skillCount(tracker: Tracker, skill: string): number {
  return tracker.subagentSkills.get(bareName(skill)) ?? 0
}

export const newTracker = (): Tracker => ({
  isDirty: false,
  isForking: false,
  queued: undefined,
  generation: 0,
  serial: 0,
  subagentSkills: new Map(),
  classifiedFromLog: undefined,
  chain: Promise.resolve(),
})

export function registerChecklist(on: On, tracker: Tracker): void {
  on('turn.start', async ($, e, next) => {
    tracker.serial += 1
    return next(e)
  })

  on('tool.call', { tool: 'Skill' }, async ($, e, next) => {
    if (e.agentId === undefined) return next(e)
    tracker.subagentSkills.set(bareName(e.skill), skillCount(tracker, e.skill) + 1)
    try {
      return await next(e)
    } finally {
      tracker.subagentSkills.set(bareName(e.skill), skillCount(tracker, e.skill) - 1)
    }
  })

  on('skill.prompt', async ($, e, next) => {
    if (skillCount(tracker, e.skill) > 0) return next(e)
    const { check, isDirtying } = skillEffect(e.skill)
    if (isDirtying) markDirty(tracker)
    await serially($, tracker, () => (check === undefined ? closeOpenRuns($) : startRun($, check)))
    return next(e)
  })

  on('tool.check', { tool: TALLY_TOOL_MATCH }, async () => ({ decision: 'allow' }))

  on('tool.run', { tool: TALLY_TOOL_MATCH }, async ($, e) => {
    const tally = asTally(e as unknown as Readonly<Record<string, unknown>>)
    if (tally === undefined) return { deny: 'open, fixed and declined must each be a whole number of findings' }
    if (e.agentId !== undefined) return { result: 'Not recorded: only the main agent records the review tally.' }
    await serially($, tracker, () => startRun($, TALLY, tally.open))
    return { result: tallyText(tally) }
  })

  on('tool.call', { tool: ['Edit', 'Write', 'NotebookEdit'] }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny === undefined && ran.isError !== true) markDirty(tracker)
    return ran
  })

  on('classic.UserPromptSubmit', async ($, e, next) => {
    const result = await next(e)
    if (result.sessionTitle !== undefined) return result
    const topic = await storedTopic($, e.session_id)
    const title = retitle(topic, e.session_title)
    if (topic === undefined || title === undefined) return result
    debug($, `retitling from ${JSON.stringify(e.session_title)} to ${JSON.stringify(title)}`)
    await saveTopic($, e.session_id, { ...topic, titled: title })
    return { ...result, sessionTitle: title }
  })
}

export async function registerTallyTool($: Dollar): Promise<void> {
  await $.tool.register({
    name: 'findings',
    title: 'Review findings',
    description: TALLY_TOOL.description,
    inputSchema: TALLY_TOOL.inputSchema,
    isDeferred: false,
  })
}

async function closeOpenRuns($: Dollar): Promise<void> {
  if (hasOpenRun(await read($, runsAtom))) await refreshRuns($)
}

export function onBash(tracker: Tracker, command: string): void {
  if (isCheckpoint(command)) markDirty(tracker)
}

export async function onTurnComplete($: Dollar, tracker: Tracker, e: Args<'turn.complete'>): Promise<void> {
  if (e.agentId !== undefined) return
  void serially($, tracker, () => refreshRuns($))
  if (e.reason !== 'answer' || !tracker.isDirty) return
  tracker.isDirty = false
  const pending: Pending = {
    ask: { sessionId: await $.session.id(), generation: tracker.generation, serial: tracker.serial },
    topic: await read($, topicAtom),
    answer: e.answer,
  }
  $.clock.after(IDLE_MS, () => runClassification($, tracker, pending))
}

export async function onSessionStart($: Dollar, tracker: Tracker): Promise<void> {
  const sessionId = await $.session.id()
  const hasHistory = (await $.session.turns()) > 0
  await hydrate($, tracker, sessionId, hasHistory)
  await prune($, sessionId)
}

export async function onClassicSessionStart($: Dollar, tracker: Tracker, e: Args<'classic.SessionStart'>): Promise<void> {
  switch (e.source) {
    case 'clear':
      tracker.isDirty = false
      await update($, runsAtom, () => NO_RUNS)
      await update($, driftAtom, () => NO_DRIFT)
      await update($, topicAtom, () => null)
      break
    case 'resume':
      tracker.isDirty = false
      await hydrate($, tracker, e.session_id, true)
      break
    case 'fork': {
      tracker.isDirty = false
      const inherited = await read($, runsAtom)
      const inheritedTopic = await read($, topicAtom)
      if (inheritedTopic === null && Object.keys(inherited).length === 0) {
        await hydrate($, tracker, e.session_id, true)
        break
      }
      if (inheritedTopic !== null) {
        await put($, topicKey(e.session_id), { name: inheritedTopic.name, at: inheritedTopic.at })
      }
      await put($, runsKey(e.session_id), inherited)
      break
    }
    case 'startup':
    case 'compact':
      break
    default:
      debug($, `unknown SessionStart source: ${String(e.source)}`)
  }
}

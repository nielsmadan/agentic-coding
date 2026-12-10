import type { DevCheck, DevDrift, DevRuns, DevState } from '../types'
import {
  closeRuns,
  digest,
  digestPrompt,
  driftOf,
  hasOpenRun,
  IDLE_MS,
  isCheckpoint,
  MAX_TOKENS,
  MODEL_TIMEOUT_MS,
  NO_DRIFT,
  NO_RUNS,
  openRun,
  parseSnapshot,
  retitle,
  sameDrift,
  sameRuns,
  skillEffect,
  SNAPSHOT_TIMEOUT_MS,
  snapshotArgv,
  snapshotTrees,
  verdictTopic,
} from '../core/checklist'
import type { Snapshot } from '../core/checklist'
import { bandLine } from './band'
import type { BandTheme } from './band'
import {
  ENTRY_TYPE,
  hasHistory,
  lastAssistantStop,
  latestPromptPreview,
  latestState,
  latestTitle,
  skillFromCommand,
  skillFromUserMessage,
  skillResolver,
  toDigestMessages,
  userPromptPreview,
} from './transcript'
import type { PiCommand, PiEntry, SkillOf } from './transcript'

export type Signal = { readonly aborted: boolean }

export type Deps<S extends Signal = Signal> = {
  setTimer(run: () => void, ms: number): unknown
  clearTimer(handle: unknown): void
  now(): number
  abortController(): { signal: S; abort(): void }
  deadline(signal: S, ms: number): S
  truncate(text: string, width: number): string
  createPromptHeader(tui: Repaint, preview: Widget): PromptHeader
  run(argv: readonly string[], options: { cwd: string; timeoutMs: number }): Promise<Ran>
  home: string
  debug(text: string): void
}

export type Ran = { exitCode: number; stdout: string; stderr: string }

type ModelReply = { stopReason: string; content: readonly { type: string; text?: string }[]; errorMessage?: string }

type ModelRegistry<S> = {
  find(provider: string, modelId: string): object | undefined
  hasConfiguredAuth(model: object): boolean
  streamSimple(
    model: object,
    context: { messages: { role: 'user'; content: string; timestamp: number }[] },
    options: { maxTokens: number; signal: S },
  ): { result(): Promise<ModelReply> }
}

type Repaint = { requestRender(): void }

type Widget = { render(width: number): string[]; invalidate(): void; dispose?(): void }

type PromptHeader = { readonly isMounted: boolean; mount(): void; dispose(): void }

export type PiContext<S extends Signal = Signal> = {
  mode: string
  cwd: string
  ui: {
    setWidget(key: string, content: (tui: Repaint, theme: BandTheme) => Widget, options: { placement: 'aboveEditor' }): void
    notify(message: string, type: 'warning'): void
  }
  sessionManager: { getBranch(): readonly PiEntry[] }
  modelRegistry: ModelRegistry<S>
  isIdle(): boolean
}

export type Pi<S extends Signal = Signal> = {
  on(event: string, handler: (event: never, ctx: PiContext<S>) => unknown): unknown
  appendEntry(customType: string, data: DevState): void
  setSessionName(name: string): void
  getSessionName(): string | undefined
  getCommands(): readonly PiCommand[]
}

export type PiEvents = {
  session_start: object
  session_tree: object
  session_shutdown: object
  message_end: { message: unknown }
  agent_start: object
  tool_result: { toolName: string; input: Record<string, unknown>; isError: boolean }
  user_bash: { command: string }
  turn_end: object
  agent_end: { messages: readonly unknown[] }
  agent_settled: { aborted: boolean }
}

type Ask = { generation: number; serial: number }

type Reply = { kind: 'answered'; text: string } | { kind: 'failed'; reason: string; isRetryable: boolean } | { kind: 'unavailable' }

type Outcome = 'settled' | 'retry'

const WIDGET = 'workbench-checklist'
const DIGEST_ENTRIES = 400

// Same picks as bin/extraction.py; the agent-models skill updates both.
const MODELS = [
  ['openrouter', 'deepseek/deepseek-v4.1-flash-1017'],
  ['openrouter', 'google/gemini-3.1-flash-lite'],
] as const

const EMPTY: DevState = { runs: NO_RUNS, topic: null }

const withoutCheck = (drift: DevDrift, check: DevCheck): DevDrift => {
  const { [check]: _, ...rest } = drift
  return rest
}

const replyText = (reply: ModelReply): string =>
  reply.content
    .filter(block => block.type === 'text')
    .map(block => block.text ?? '')
    .join('')

export const createChecklist =
  <S extends Signal>(deps: Deps<S>) =>
  (pi: Pi<S>): void => {
    const shutdown = deps.abortController()
    let ctx: PiContext<S> | undefined
    let isActive = false
    let isDisposed = false
    let state = EMPTY
    let drift = NO_DRIFT
    let epoch = 0
    let chain = Promise.resolve()
    let preview = ''
    let saved: string | undefined
    let isUnsaved = false
    let lastTitle: string | undefined
    let skillOf: SkillOf = () => undefined
    let repaint: Repaint | undefined
    let isDirty = false
    let isClassifying = false
    let hasWarned = false
    let lastRunAnswered = false
    let generation = 0
    let serial = 0
    let queued: Ask | undefined
    let idleTimer: unknown

    const on = <K extends keyof PiEvents>(
      event: K,
      handler: (e: PiEvents[K], c: PiContext<S>) => void | Promise<void>,
    ): void => {
      pi.on(event, handler as (e: never, c: PiContext<S>) => unknown)
    }

    const changed = (): void => {
      isUnsaved = true
      repaint?.requestRender()
    }

    const applyTitle = (): void => {
      const topic = state.topic
      if (topic === null) return
      const title = retitle({ ...topic, titled: topic.titled ?? lastTitle }, pi.getSessionName())
      if (title === undefined) return
      pi.setSessionName(title)
      lastTitle = title
      state = { ...state, topic: { ...topic, titled: title } }
      isUnsaved = true
    }

    const persist = (): void => {
      if (!isUnsaved) return
      isUnsaved = false
      const json = JSON.stringify(state)
      if (json === saved) return
      pi.appendEntry(ENTRY_TYPE, state)
      saved = json
    }

    const commit = (): void => {
      if (isDisposed || !isActive) return
      try {
        applyTitle()
        persist()
      } catch (error) {
        deps.debug(`saving failed: ${String(error)}`)
      }
    }

    const setRuns = (runs: DevRuns): void => {
      if (sameRuns(state.runs, runs)) return
      state = { ...state, runs }
      changed()
      if (ctx?.isIdle() === true) commit()
    }

    const setDrift = (next: DevDrift): void => {
      if (sameDrift(drift, next)) return
      drift = next
      repaint?.requestRender()
    }

    const takeSnapshot = async (cwd: string, trees: readonly string[]): Promise<Snapshot | undefined> => {
      try {
        const ran = await deps.run(snapshotArgv(trees), { cwd, timeoutMs: SNAPSHOT_TIMEOUT_MS })
        if (ran.exitCode === 0) return parseSnapshot(ran.stdout)
        deps.debug(`snapshot exited ${ran.exitCode}: ${ran.stderr.trim().slice(0, 200)}`)
      } catch (error) {
        deps.debug(`snapshot failed: ${String(error)}`)
      }
      return undefined
    }

    const refreshRuns = async (): Promise<void> => {
      const context = ctx
      if (context === undefined || isDisposed) return
      if (Object.keys(state.runs).length === 0) return setDrift(NO_DRIFT)
      const started = epoch
      const runs = state.runs
      const snapshot = await takeSnapshot(context.cwd, snapshotTrees(runs))
      if (started !== epoch || isDisposed) return
      const closed = closeRuns(runs, snapshot?.tree ?? null)
      setRuns(closed)
      setDrift(driftOf(closed, snapshot))
    }

    const serially = (work: () => Promise<void>): Promise<void> => {
      chain = chain.then(work).catch(error => deps.debug(`checklist update failed: ${String(error)}`))
      return chain
    }

    const startRun = async (check: DevCheck): Promise<void> => {
      if (hasOpenRun(state.runs)) await refreshRuns()
      setRuns(openRun(state.runs, check, deps.now()))
      setDrift(withoutCheck(drift, check))
    }

    const markDirty = (): void => {
      isDirty = true
      generation += 1
    }

    const onSkill = (skill: string | undefined): void => {
      if (skill === undefined) return
      const { check, isDirtying } = skillEffect(skill)
      if (isDirtying) markDirty()
      void serially(async () => {
        if (check !== undefined) return startRun(check)
        if (hasOpenRun(state.runs)) await refreshRuns()
      })
    }

    const cancelIdle = (): void => {
      if (idleTimer === undefined) return
      deps.clearTimer(idleTimer)
      idleTimer = undefined
    }

    const askModel = async (context: PiContext<S>, prompt: string): Promise<Reply> => {
      let failure: Reply = { kind: 'unavailable' }
      for (const [provider, id] of MODELS) {
        const model = context.modelRegistry.find(provider, id)
        if (model === undefined || !context.modelRegistry.hasConfiguredAuth(model)) continue
        const reply = await context.modelRegistry
          .streamSimple(
            model,
            { messages: [{ role: 'user', content: prompt, timestamp: deps.now() }] },
            { maxTokens: MAX_TOKENS, signal: deps.deadline(shutdown.signal, MODEL_TIMEOUT_MS) },
          )
          .result()
        switch (reply.stopReason) {
          case 'stop':
          case 'length':
            return { kind: 'answered', text: replyText(reply) }
          case 'aborted':
            if (shutdown.signal.aborted) return { kind: 'failed', reason: 'shut down', isRetryable: false }
            failure = { kind: 'failed', reason: 'timed out', isRetryable: true }
            break
          default:
            failure = { kind: 'failed', reason: reply.errorMessage ?? reply.stopReason, isRetryable: true }
        }
      }
      return failure
    }

    const applyVerdict = (ask: Ask, text: string): void => {
      const topic = verdictTopic(text, state.topic, deps.now())
      if (topic === undefined) return deps.debug(`unparseable verdict: ${text.slice(0, 200)}`)
      if (ask.generation !== generation || isDisposed) return
      state = { ...state, topic }
      changed()
      if (ctx?.isIdle() === true) commit()
    }

    const classify = async (ask: Ask): Promise<Outcome> => {
      const context = ctx
      if (context === undefined) return 'settled'
      const entries = context.sessionManager.getBranch().slice(-DIGEST_ENTRIES)
      const rows = digest(toDigestMessages(entries, skillOf))
      if (rows === '') return 'settled'
      const reply = await askModel(context, digestPrompt(state.topic, rows))
      if (isDisposed) return 'settled'
      switch (reply.kind) {
        case 'answered':
          applyVerdict(ask, reply.text)
          return 'settled'
        case 'failed':
          deps.debug(`log classification unanswered: ${reply.reason}`)
          return reply.isRetryable ? 'retry' : 'settled'
        case 'unavailable':
          if (!hasWarned) {
            hasWarned = true
            context.ui.notify(
              `workbench: no credentials for ${MODELS[0].join('/')}; feature names are off`,
              'warning',
            )
          }
          return 'settled'
      }
    }

    const runClassification = (ask: Ask): void => {
      if (isDisposed) return
      if (ask.serial !== serial) {
        isDirty = true
        return
      }
      if (isClassifying) {
        queued = ask
        return
      }
      isClassifying = true
      void classify(ask)
        .then(outcome => {
          if (outcome === 'retry' && !isDisposed) isDirty = true
        })
        .catch(error => deps.debug(`classification failed: ${String(error)}`))
        .finally(() => {
          isClassifying = false
          const next = queued
          queued = undefined
          if (next !== undefined) runClassification(next)
        })
    }

    const hydrate = (branch: readonly PiEntry[], latest: DevState | undefined): void => {
      state = latest ?? EMPTY
      drift = NO_DRIFT
      epoch += 1
      preview = latestPromptPreview(branch)
      saved = latest === undefined ? undefined : JSON.stringify(latest)
      isUnsaved = false
      lastTitle = latestTitle(branch) ?? lastTitle
      repaint?.requestRender()
      void serially(refreshRuns)
    }

    on('session_start', (e, c) => {
      ctx = c
      isActive = c.mode === 'tui'
      if (!isActive) return
      skillOf = skillResolver(pi.getCommands(), { cwd: c.cwd, home: deps.home })
      const branch = c.sessionManager.getBranch()
      const latest = latestState(branch)
      hydrate(branch, latest)
      c.ui.setWidget(
        WIDGET,
        (tui, theme) => {
          repaint = tui
          const previewLines = (width: number): string[] =>
            preview === '' ? [] : [theme.fg('dim', deps.truncate(preview, width))]
          const header = deps.createPromptHeader(tui, { render: previewLines, invalidate: () => undefined })
          header.mount()
          return {
            render: width => {
              const band = deps.truncate(bandLine(theme, state.runs, drift), width)
              return header.isMounted ? [band] : [...previewLines(width), band]
            },
            invalidate: header.mount,
            dispose: header.dispose,
          }
        },
        { placement: 'aboveEditor' },
      )
      commit()
      if (latest === undefined && hasHistory(branch)) runClassification({ generation, serial })
    })

    on('session_tree', (e, c) => {
      ctx = c
      if (!isActive) return
      cancelIdle()
      generation += 1
      isDirty = false
      const branch = c.sessionManager.getBranch()
      const latest = latestState(branch)
      hydrate(branch, latest)
      if (latest === undefined && hasHistory(branch)) runClassification({ generation, serial })
    })

    on('session_shutdown', () => {
      commit()
      isDisposed = true
      cancelIdle()
      shutdown.abort()
      repaint = undefined
    })

    on('message_end', e => {
      if (!isActive) return
      const nextPreview = userPromptPreview(e.message)
      if (nextPreview !== undefined && nextPreview !== preview) {
        preview = nextPreview
        repaint?.requestRender()
      }
      onSkill(skillFromUserMessage(e.message))
    })

    on('agent_start', () => {
      serial += 1
      lastRunAnswered = false
      if (idleTimer !== undefined) isDirty = true
      cancelIdle()
    })

    on('tool_result', e => {
      if (!isActive) return
      const { path, command } = e.input
      switch (e.toolName) {
        case 'read':
          if (!e.isError && typeof path === 'string') onSkill(skillOf(path))
          return
        case 'edit':
        case 'write':
          if (!e.isError && typeof path === 'string') markDirty()
          return
        case 'bash':
          if (typeof command !== 'string') return
          if (!e.isError) onSkill(skillFromCommand(command, skillOf))
          if (isCheckpoint(command)) markDirty()
          return
      }
    })

    on('user_bash', e => {
      if (isActive && isCheckpoint(e.command)) markDirty()
    })

    on('turn_end', () => commit())

    on('agent_end', e => {
      lastRunAnswered = lastAssistantStop(e.messages) === 'stop'
    })

    on('agent_settled', e => {
      commit()
      if (!isActive) return
      void serially(refreshRuns)
      if (e.aborted || !lastRunAnswered) return
      const isUnclassified = saved === undefined
      if (!(isDirty || isUnclassified)) return
      isDirty = false
      const ask = { generation, serial }
      idleTimer = deps.setTimer(() => {
        idleTimer = undefined
        runClassification(ask)
      }, IDLE_MS)
    })
  }

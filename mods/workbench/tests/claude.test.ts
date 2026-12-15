import type { On, SessionMessage } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { IDLE_MS as IDLE } from '../core/checklist'

const SURFACES = ['terminal', 'desktop'] as const

const BAND = {
  plugin: 'workbench',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 6,
    bodyColumns: 76,
    scroll: { offset: 0, bodyRows: 5 },
    view: {},
  },
} as const

const USAGE = { input_tokens: 0, output_tokens: 0, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 }

const TURN = { answer: 'Done.', durationMs: 1000, isAborted: false, turnId: 't1', reason: 'answer' } as const

const ABORTED = { ...TURN, reason: 'aborted', isAborted: true } as const

const START = { cwd: '/w', surface: 'terminal', isInteractive: true } as const

const EDIT = { tool: 'Edit', file_path: '/w/a.ts', old_string: 'a', new_string: 'b' } as const

const CROSSED = '✗ cr  ✗ fm  ✗ qa  ✗ qt'

const T1 = 'a'.repeat(40)
const T2 = 'b'.repeat(40)
const T3 = 'c'.repeat(40)

const CHANGED = ' 2 files changed, 30 insertions(+), 8 deletions(-)'

type Git = { tree: string; diffs: Record<string, string>; exitCode: number; snapshots: string[][] }

type World = {
  store?: Record<string, unknown>
  turns?: number
  messages?: SessionMessage[]
  fork?: (prompt: string) => unknown
  complete?: (model: string, prompt: string) => unknown
  toolCall?: () => unknown
  promptTitle?: string
  git?: Partial<Git>
}

const answered = (text: string) => ({ isAnswered: true, text, usage: USAGE })

const unanswered = (reason: string) => ({ isAnswered: false, reason, status: 529, error: 'overloaded_error', usage: USAGE })

function snapshotRun(git: Git, argv: readonly string[]) {
  const trees = argv.slice(4)
  git.snapshots.push(trees)
  if (git.exitCode !== 0) return { exitCode: git.exitCode, stdout: '', stderr: 'fatal: not a git repository' }
  const rows = trees.map(tree => `${tree}\t${tree === git.tree ? '' : (git.diffs[tree] ?? '')}\n`)
  return { exitCode: 0, stdout: `${git.tree}\n${rows.join('')}`, stderr: '' }
}

function memoryStore(on: On, entries: Readonly<Record<string, unknown>>): Map<string, unknown> {
  const store = new Map(Object.entries(entries))
  on('store.get', ($, e) => ({ value: store.get(e.key) }))
  on('store.set', ($, e) => {
    store.set(e.key, e.value)
    return { value: undefined }
  })
  on('store.delete', ($, e) => {
    store.delete(e.key)
    return { value: undefined }
  })
  on('store.keys', () => ({ value: [...store.keys()] }))
  return store
}

function engine(on: On, world: World = {}) {
  const store = memoryStore(on, world.store ?? {})
  const clock = mock.clock(on)
  const git: Git = { tree: T1, diffs: {}, exitCode: 0, snapshots: [], ...world.git }
  const tools: string[] = []
  on('tool.register', ($, e) => {
    tools.push(e.name)
    return { value: { tool: `mcp__workbench__${e.name}` } }
  })
  on('session.id', () => ({ value: 'sess-1' }))
  on('session.turns', () => ({ value: world.turns ?? 0 }))
  on('session.messages', () => ({ value: world.messages ?? [] }))
  on('ui.log', () => ({ value: undefined }))
  on('session.root', () => ({ value: '/w' }))
  on('process.run', ($, e) => ({
    value: (e.argv[2]?.includes('write-tree') === true
      ? snapshotRun(git, e.argv)
      : { exitCode: 0, stdout: '', stderr: '' }) as never,
  }))
  on('model.fork', async ($, e) => ({
    value: (await (world.fork ?? (() => answered('FEATURE: none')))(e.prompt)) as never,
  }))
  on('model.complete', async ($, e) => ({
    value: (await (world.complete ?? (() => answered('FEATURE: none')))(e.model, e.prompt)) as never,
  }))
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('turn.start', ($, e) => ({ turnId: e.turnId }))
  on('skill.prompt', ($, e) => ({ text: e.text }))
  on('turn.complete', ($, e) => ({ text: e.answer }))
  on('classic.SessionStart', () => ({}))
  on('classic.UserPromptSubmit', () => (world.promptTitle === undefined ? {} : { sessionTitle: world.promptTitle }))
  on('tool.call', () => (world.toolCall?.() ?? { result: {}, text: 'ok' }) as never)
  return { clock, git, store, tools }
}

function recorder(answers: readonly unknown[]) {
  const prompts: string[] = []
  const reply = (prompt: string) => {
    prompts.push(prompt)
    return answers[Math.min(prompts.length, answers.length) - 1]
  }
  return { prompts, reply }
}

function gate() {
  let open: () => void = () => undefined
  const opened = new Promise<void>(resolve => {
    open = resolve
  })
  return { opened, open }
}

async function rows($: Engine, surface: (typeof SURFACES)[number] = 'terminal'): Promise<string> {
  const ui = await $.ui.mount({ ...BAND, surface })
  const found = await ui.findAll({ type: 'Text' })
  await ui.unmount()
  const groups = found
    .map(element => element.text)
    .reduce<string[]>((items, text) => (/^[✓✗] /.test(text) ? [...items, text] : [...items.slice(0, -1), `${items.at(-1) ?? ''}${text}`]), [])
  return groups.join('  ')
}

async function colors($: Engine): Promise<unknown[]> {
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  const marks = await ui.findAll({ type: 'Text', text: /^[✓✗] $/ })
  await ui.unmount()
  return marks.map(element => element.props.color)
}

async function expectBand($: Engine, band: string): Promise<void> {
  for (const surface of SURFACES) expect(await rows($, surface)).toBe(band)
}

async function settle(clock: { advance: (ms: number) => Promise<void> }): Promise<void> {
  for (let tick = 0; tick < 4; tick += 1) await clock.advance(1)
}

async function title($: Engine, sessionId = 'sess-1'): Promise<string | undefined> {
  return (await $.classic.UserPromptSubmit({ prompt: 'go', session_id: sessionId })).sessionTitle
}

test('a fresh session shows every check crossed in red on one line', async ($, on) => {
  engine(on)
  await $.session.start(START)
  await expectBand($, CROSSED)
  expect(await colors($)).toEqual(['error', 'error', 'error', 'error'])
})

test('a checklist skill ticks its check in green while it runs, and its turn end stores the snapshot', async ($, on) => {
  const { clock, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
  expect(await colors($)).toEqual(['error', 'error', 'success', 'error'])
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0 } })
  await $.turn.complete(TURN)
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0, tree: T1 } })
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
})

test('lines changed since a check ran show after it in yellow', async ($, on) => {
  const { clock, git } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await $.turn.complete(TURN)
  await settle(clock)
  git.tree = T2
  git.diffs = { [T1]: CHANGED }
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa +38  ✗ qt')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  const drift = await ui.find({ type: 'Text', text: ' +38' })
  await ui.unmount()
  expect(await colors($)).toEqual(['error', 'error', 'warning', 'error'])
  expect(drift?.props.color).toBe('warning')
})

test('a tree back where the check ran shows it green again', async ($, on) => {
  const { clock, git } = engine(on, {
    store: { 'runs:sess-1': { qa: { at: 1, tree: T1 } } },
    git: { tree: T2, diffs: { [T1]: CHANGED } },
  })
  await $.session.start(START)
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa +38  ✗ qt')
  git.tree = T1
  await $.turn.complete(TURN)
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
  expect(await colors($)).toEqual(['error', 'error', 'success', 'error'])
})

test('a binary-only change counts its files', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'runs:sess-1': { qa: { at: 1, tree: T1 } } },
    git: { tree: T2, diffs: { [T1]: ' 3 files changed, 0 insertions(+), 0 deletions(-)' } },
  })
  await $.session.start(START)
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa +3  ✗ qt')
})

test('a snapshot git no longer has shows a question mark in yellow', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'runs:sess-1': { 'code-review': { at: 1, tree: T1 } } },
    git: { tree: T2, diffs: { [T1]: '?' } },
  })
  await $.session.start(START)
  await settle(clock)
  await expectBand($, '✓ cr ?  ✗ fm  ✗ qa  ✗ qt')
  expect(await colors($)).toEqual(['warning', 'error', 'error', 'error'])
})

test('a second check closes the first at its start and stays open itself', async ($, on) => {
  const { clock, git, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  git.tree = T2
  await clock.advance(5)
  await $.skill.prompt({ skill: 'code-review', text: 'review' })
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0, tree: T2 }, 'code-review': { at: 5 } })
  await expectBand($, '✓ cr  ✗ fm  ✓ qa  ✗ qt')
})

test('a skill that is no check closes the open check', async ($, on) => {
  const { git, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa-tour', text: 'tour' })
  git.tree = T3
  await $.skill.prompt({ skill: 'chipshot', text: 'next feature' })
  expect(store.get('runs:sess-1')).toEqual({ 'qa-tour': { at: 0, tree: T3 } })
})

test('only a skill that ends an open check takes a snapshot', async ($, on) => {
  const { git } = engine(on)
  await $.session.start(START)
  const before = git.snapshots.length
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await $.skill.prompt({ skill: 'status', text: 'status' })
  expect(git.snapshots.length).toBe(before + 1)
})

test('an interrupted turn keeps and closes the checks it ran', async ($, on) => {
  const { clock, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await $.turn.complete(ABORTED)
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0, tree: T1 } })
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
})

test('outside git a check closes without a tree and stays green', async ($, on) => {
  const { clock, store } = engine(on, { git: { exitCode: 128 } })
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await $.turn.complete(TURN)
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0, tree: null } })
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
  expect(await colors($)).toEqual(['error', 'error', 'success', 'error'])
})

test('each check diffs against its own snapshot', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'runs:sess-1': { 'code-review': { at: 2, tree: T2 }, qa: { at: 1, tree: T1 } } },
    git: { tree: T3, diffs: { [T1]: ' 1 file changed, 40 insertions(+)', [T2]: ' 1 file changed, 2 deletions(-)' } },
  })
  await $.session.start(START)
  await settle(clock)
  await expectBand($, '✓ cr +2  ✗ fm  ✓ qa +40  ✗ qt')
})

test('a skill a subagent runs ticks nothing and asks nothing', async ($, on) => {
  const held = gate()
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply, toolCall: () => held.opened.then(() => ({ result: {}, text: 'ok' })) })
  await $.session.start(START)
  const subagentSkill = { tool: 'Skill', skill: 'code-review', agentId: 'sub-1' } as const
  const call = $.tool.call(subagentSkill)
  await $.skill.prompt({ skill: 'code-review', text: 'review' })
  held.open()
  await call
  await expectBand($, CROSSED)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
})

test('after a subagent finishes a skill, the main agent running it ticks it', async ($, on) => {
  engine(on)
  await $.session.start(START)
  const subagentSkill = { tool: 'Skill', skill: 'plugin:code-review', agentId: 'sub-1' } as const
  await $.tool.call(subagentSkill)
  await $.skill.prompt({ skill: 'code-review', text: 'review' })
  await expectBand($, '✓ cr  ✗ fm  ✗ qa  ✗ qt')
})

test('a skill the main agent runs through the Skill tool ticks its check', async ($, on) => {
  const held = gate()
  engine(on, { toolCall: () => held.opened.then(() => ({ result: {}, text: 'ok' })) })
  await $.session.start(START)
  const mainSkill = { tool: 'Skill', skill: 'qa' } as const
  const call = $.tool.call(mainSkill)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  held.open()
  await call
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
})

test('a subagent turn end leaves the open check open', async ($, on) => {
  const { clock, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  await $.turn.complete({ ...TURN, agentId: 'sub-1' })
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 0 } })
})

test('stored runs come back on resume with their drift worked out again', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'runs:sess-2': { 'qa-tour': { at: 1, tree: T1 } } },
    git: { tree: T2, diffs: { [T1]: ' 1 file changed, 1 insertion(+), 1 deletion(-)' } },
  })
  await $.session.start(START)
  await $.classic.SessionStart({ source: 'resume', session_id: 'sess-2' })
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✗ qa  ✓ qt +2')
})

test('a check stored open when the session ended is closed at the next start', async ($, on) => {
  const { clock, store } = engine(on, { store: { 'runs:sess-1': { qa: { at: 1 } } }, git: { tree: T2 } })
  await $.session.start(START)
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ qa: { at: 1, tree: T2 } })
})

test('clearing the session crosses every check', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'runs:sess-1': { qa: { at: 1, tree: T1 } }, 'topic:sess-1': { name: 'csv export', at: 1 } },
  })
  await $.session.start(START)
  await settle(clock)
  await $.classic.SessionStart({ source: 'clear', session_id: 'sess-3' })
  await expectBand($, CROSSED)
})

test('a forked session inherits the runs and feature', async ($, on) => {
  const { clock, store } = engine(on, {
    store: { 'runs:sess-1': { qa: { at: 1, tree: T1 } }, 'topic:sess-1': { name: 'csv export', at: 1 } },
  })
  await $.session.start(START)
  await settle(clock)
  await $.classic.SessionStart({ source: 'fork', session_id: 'sess-2' })
  expect(store.get('runs:sess-2')).toEqual({ qa: { at: 1, tree: T1 } })
  await $.classic.SessionStart({ source: 'clear', session_id: 'sess-3' })
  await $.classic.SessionStart({ source: 'resume', session_id: 'sess-2' })
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
  expect(await title($, 'sess-2')).toBe('csv export')
})

test('a session forked from one with nothing recorded loads what the fork has stored', async ($, on) => {
  const { clock } = engine(on, { store: { 'runs:sess-2': { qa: { at: 1, tree: T1 } } } })
  await $.session.start(START)
  await $.classic.SessionStart({ source: 'fork', session_id: 'sess-2' })
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
})

test('starting a session drops the checks stored before snapshots', async ($, on) => {
  const { store } = engine(on, {
    store: {
      'session:sess-1': { 'code-review': true, 'fixes-made': true, qa: true, 'qa-tour': true },
      'note:sess-1': { checks: ['qa'], reason: 'rework', at: 1 },
      'topic:sess-1': { name: 'csv export', at: 1 },
    },
  })
  await $.session.start(START)
  expect([...store.keys()]).toEqual(['topic:sess-1'])
  await expectBand($, CROSSED)
})

test('starting a session prunes the least recently used sessions', async ($, on) => {
  const others = Object.fromEntries(Array.from({ length: 300 }, (_, index) => [`runs:s${index}`, { qa: { at: 1, tree: T1 } }]))
  const { clock } = engine(on, { store: { 'runs:sess-1': { 'code-review': { at: 1, tree: T1 } }, ...others } })
  await $.session.start(START)
  await settle(clock)
  await expectBand($, '✓ cr  ✗ fm  ✗ qa  ✗ qt')
  await $.classic.SessionStart({ source: 'resume', session_id: 's299' })
  await settle(clock)
  await expectBand($, '✗ cr  ✗ fm  ✓ qa  ✗ qt')
  await $.classic.SessionStart({ source: 'resume', session_id: 's0' })
  await settle(clock)
  await expectBand($, CROSSED)
})

test('an idle session after an edit asks the fork for the feature only and titles the session', async ($, on) => {
  const fork = recorder([answered('FEATURE: workbench mod')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE - 1)
  expect(fork.prompts).toEqual([])
  await clock.advance(1)
  expect(fork.prompts).toEqual([expect.stringContaining('Answer with exactly one line and nothing else:\nFEATURE: <name|none>')])
  expect(await title($)).toBe('workbench mod')
})

test('a planning skill asks the fork after its turn, which can start a new feature', async ($, on) => {
  const fork = recorder([answered('FEATURE: login bug')])
  const { clock } = engine(on, { store: { 'topic:sess-1': { name: 'csv export', at: 1 } }, fork: fork.reply })
  await $.session.start(START)
  await $.skill.prompt({ skill: 'chipshot', text: 'plan the login fix' })
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([expect.stringContaining('It is currently named "csv export".')])
  expect(await title($)).toBe('login bug')
})

test('a turn with another skill and no edits asks nothing', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.skill.prompt({ skill: 'status', text: 'status' })
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
})

test('a reply before the idle wait moves the question to the next turn', async ($, on) => {
  const fork = recorder([answered('FEATURE: login bug')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await $.turn.start({ text: 'next', turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toHaveLength(1)
  expect(await title($)).toBe('login bug')
})

test('an unanswered fork is asked again after the next turn', async ($, on) => {
  const fork = recorder([unanswered('api-error'), answered('FEATURE: login bug')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.session.start(START)
  await $.tool.call({ tool: 'Bash', command: 'git commit -m x' })
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toHaveLength(2)
  expect(await title($)).toBe('login bug')
})

test('with nothing to fork the log is judged by haiku', async ($, on) => {
  const prompts: string[] = []
  const { clock } = engine(on, {
    messages: [{ role: 'user', text: 'now the login bug', toolUses: [] }],
    fork: () => unanswered('nothing-to-fork'),
    complete: (model, prompt) => {
      prompts.push(prompt)
      return answered('FEATURE: login bug')
    },
  })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  await settle(clock)
  expect(prompts).toEqual([expect.stringContaining('user: now the login bug')])
  expect(await title($)).toBe('login bug')
})

test('only answered main-agent turns ask the fork', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.tool.call(EDIT)
  await $.turn.complete({ ...TURN, agentId: 'sub-1' })
  await $.turn.complete(ABORTED)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
  await $.turn.complete(TURN)
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toHaveLength(1)
})

test('a check run asks the fork, an ordinary shell command does not', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.tool.call({ tool: 'Bash', command: 'ls -la' })
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
  await $.tool.call({ tool: 'Bash', command: 'npm test' })
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toHaveLength(1)
})

test('a written file asks the fork, a denied edit does not', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  let isDenied = true
  const { clock } = engine(on, {
    fork: fork.reply,
    toolCall: () => (isDenied ? { deny: 'not allowed' } : { result: {}, text: 'ok' }),
  })
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
  isDenied = false
  await $.tool.call({ tool: 'Write', file_path: '/w/b.ts', content: 'x' })
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  expect(fork.prompts).toHaveLength(1)
})

test('a failed edit asks nothing', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply, toolCall: () => ({ result: {}, text: 'no match', isError: true }) })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
})

for (const [reason, asks] of [
  ['aborted', 2],
  ['empty-reply', 1],
] as const) {
  test(`a fork that ends ${reason} is asked ${asks === 2 ? 'again' : 'no more'} after the next turn`, async ($, on) => {
    const fork = recorder([unanswered(reason), answered('FEATURE: x')])
    const { clock } = engine(on, { fork: fork.reply })
    await $.tool.call(EDIT)
    await $.turn.complete(TURN)
    await clock.advance(IDLE)
    await $.turn.complete({ ...TURN, turnId: 't2' })
    await clock.advance(IDLE)
    expect(fork.prompts).toHaveLength(asks)
  })
}

test('clearing the session drops an unasked edit', async ($, on) => {
  const fork = recorder([answered('FEATURE: x')])
  const { clock } = engine(on, { fork: fork.reply })
  await $.tool.call(EDIT)
  await $.turn.complete(ABORTED)
  await $.classic.SessionStart({ source: 'clear', session_id: 'sess-3' })
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  expect(fork.prompts).toEqual([])
})

test('a verdict that a later skill overtook is dropped', async ($, on) => {
  const held = gate()
  const { clock } = engine(on, {
    store: { 'topic:sess-1': { name: 'csv export', at: 1 } },
    fork: async () => {
      await held.opened
      return answered('FEATURE: login bug')
    },
  })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  await $.skill.prompt({ skill: 'qa', text: 'qa' })
  held.open()
  await settle(clock)
  expect(await title($)).toBe('csv export')
})

test('a turn that ends while the fork runs is asked about when it returns', async ($, on) => {
  const gates = [gate(), gate()]
  const answers = ['FEATURE: csv export', 'FEATURE: login bug']
  const prompts: string[] = []
  const { clock } = engine(on, {
    fork: async prompt => {
      const index = prompts.push(prompt) - 1
      await gates[index]?.opened
      return answered(answers[index] ?? '')
    },
  })
  await $.session.start(START)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  await $.tool.call(EDIT)
  await $.turn.complete({ ...TURN, turnId: 't2' })
  await clock.advance(IDLE)
  gates[0]?.open()
  await settle(clock)
  gates[1]?.open()
  await settle(clock)
  expect(prompts).toHaveLength(2)
  expect(await title($)).toBe('login bug')
})

test('a stored feature asks nothing when the session starts', async ($, on) => {
  const models: string[] = []
  const { clock } = engine(on, {
    store: { 'topic:sess-1': { name: 'csv export', at: 1 } },
    turns: 3,
    messages: [{ role: 'user', text: 'hi', toolUses: [] }],
    complete: model => {
      models.push(model)
      return answered('FEATURE: x')
    },
  })
  await $.session.start(START)
  await settle(clock)
  expect(models).toEqual([])
  expect(await title($)).toBe('csv export')
})

test('a resumed session with nothing stored is named by haiku once', async ($, on) => {
  const held = gate()
  const models: string[] = []
  const { clock } = engine(on, {
    turns: 3,
    messages: [{ role: 'user', text: 'squash and commit', toolUses: [] }],
    complete: async model => {
      models.push(model)
      await held.opened
      return answered('FEATURE: csv export')
    },
  })
  await $.session.start(START)
  await settle(clock)
  await $.session.start(START)
  await settle(clock)
  held.open()
  await settle(clock)
  expect(models).toEqual(['haiku'])
  expect(await title($)).toBe('csv export')
})

test('a session haiku found no feature in is not asked again on resume', async ($, on) => {
  const models: string[] = []
  const { clock, store } = engine(on, {
    turns: 3,
    messages: [{ role: 'user', text: 'hi', toolUses: [] }],
    complete: model => {
      models.push(model)
      return answered('FEATURE: none')
    },
  })
  await $.session.start(START)
  await settle(clock)
  expect(store.get('topic:sess-1')).toBeNull()
  await $.classic.SessionStart({ source: 'resume', session_id: 'sess-2' })
  await settle(clock)
  await $.classic.SessionStart({ source: 'resume', session_id: 'sess-1' })
  await settle(clock)
  expect(models).toEqual(['haiku', 'haiku'])
})

test('the next prompt titles the session after its feature', async ($, on) => {
  engine(on, { store: { 'topic:sess-1': { name: 'workbench mod', at: 1 } } })
  expect(await title($)).toBe('workbench mod')
})

test('a renamed feature retitles the session the mod titled', async ($, on) => {
  const { clock } = engine(on, {
    store: { 'topic:sess-1': { name: 'workbench mod', at: 1 } },
    fork: () => answered('FEATURE: login bug'),
  })
  await $.session.start(START)
  await title($)
  await $.tool.call(EDIT)
  await $.turn.complete(TURN)
  await clock.advance(IDLE)
  const result = await $.classic.UserPromptSubmit({ prompt: 'go', session_id: 'sess-1', session_title: 'workbench mod' })
  expect(result.sessionTitle).toBe('login bug')
})

test('a title another hook set wins', async ($, on) => {
  engine(on, { store: { 'topic:sess-1': { name: 'workbench mod', at: 1 } }, promptTitle: 'chosen' })
  expect(await title($)).toBe('chosen')
})

test('a title the user chose stays', async ($, on) => {
  engine(on, { store: { 'topic:sess-1': { name: 'workbench mod', at: 1, titled: 'workbench mod' } } })
  const result = await $.classic.UserPromptSubmit({ prompt: 'go', session_id: 'sess-1', session_title: 'my band' })
  expect(result.sessionTitle).toBeUndefined()
})

const TALLY_TOOL = 'mcp__workbench__findings'

const tally = ($: Engine, input: Record<string, unknown>) =>
  $.tool.run({ tool: TALLY_TOOL, tool_use_id: 'tu-1', ...input } as never)

test('the findings tool is offered from the first turn and needs no permission', async ($, on) => {
  const { tools } = engine(on)
  await $.session.start(START)
  expect(tools).toEqual(['findings'])
  expect(await $.tool.check({ tool: TALLY_TOOL, input: { open: 0, fixed: 1, declined: 0 } })).toEqual({ decision: 'allow' })
})

test('a review tally with nothing open ticks fm after the review', async ($, on) => {
  const { clock, store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'code-review', text: 'code-review' })
  await expectBand($, '✓ cr  ✗ fm  ✗ qa  ✗ qt')
  await clock.advance(5)
  const reply = await tally($, { open: 0, fixed: 3, declined: 1 })
  expect(reply).toEqual({ result: 'Recorded: 3 fixed, 1 declined, 0 open.' })
  await expectBand($, '✓ cr  ✓ fm  ✗ qa  ✗ qt')
  await $.turn.complete(TURN)
  await settle(clock)
  expect(store.get('runs:sess-1')).toEqual({ 'code-review': { at: 0, tree: T1 }, 'fixes-made': { at: 5, open: 0, tree: T1 } })
})

test('findings still open show their count in red', async ($, on) => {
  engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'code-review', text: 'code-review' })
  await tally($, { open: 2, fixed: 1, declined: 0 })
  await expectBand($, '✓ cr  ✗ fm 2 open  ✗ qa  ✗ qt')
})

test('a new review crosses fm until its own tally comes in', async ($, on) => {
  const { clock } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'code-review', text: 'code-review' })
  await clock.advance(5)
  await tally($, { open: 0, fixed: 1, declined: 0 })
  await clock.advance(5)
  await $.skill.prompt({ skill: 'code-review', text: 'code-review --re' })
  await expectBand($, '✓ cr  ✗ fm  ✗ qa  ✗ qt')
})

test("a subagent's tally and a malformed one are not recorded", async ($, on) => {
  const { store } = engine(on)
  await $.session.start(START)
  await $.skill.prompt({ skill: 'code-review', text: 'code-review' })
  expect(await tally($, { agentId: 'sub-1', open: 0, fixed: 1, declined: 0 })).toEqual({
    result: 'Not recorded: only the main agent records the review tally.',
  })
  expect(await tally($, { open: -1, fixed: 1, declined: 0 })).toEqual({
    deny: 'open, fixed and declined must each be a whole number of findings',
  })
  await expectBand($, '✓ cr  ✗ fm  ✗ qa  ✗ qt')
  expect(store.get('runs:sess-1')).toEqual({ 'code-review': { at: 0 } })
})

import { describe, expect, test } from 'claude-code/testing'

import { IDLE_MS, SNAPSHOT_TIMEOUT_MS } from '../core/checklist'
import { createChecklist } from '../pi/checklist'
import type { Deps, Pi, PiContext, Ran, TallyToolDefinition } from '../pi/checklist'
import type { BandTheme } from '../pi/band'
import type { PiEntry } from '../pi/transcript'

type FakeSignal = { aborted: boolean }
type Reply = { stopReason: string; content: { type: string; text?: string }[]; errorMessage?: string }
type Timer = { at: number; run: () => void; isCleared: boolean }
type Git = { tree: string; stats: Record<string, string>; isRepo: boolean; held: Promise<void> }
type GitCall = { argv: readonly string[]; cwd: string; timeoutMs: number }
type World = {
  branch?: PiEntry[]
  mode?: string
  sessionName?: string
  hasAuth?: boolean
  isIdle?: () => boolean
  reply?: (call: number) => Reply | Promise<Reply>
  git?: Partial<Git>
}

const COMMIT_SKILL = '/u/.pi/agent/skills/commit/SKILL.md'
const REVIEW_SKILL = '/u/.pi/agent/skills/code-review/SKILL.md'
const QA_SKILL = '/u/.pi/agent/skills/qa/SKILL.md'
const PLAN_SKILL = '/u/.pi/agent/skills/chipshot/SKILL.md'

const said = (text: string): Reply => ({ stopReason: 'stop', content: [{ type: 'text', text }] })
const failed: Reply = { stopReason: 'error', content: [], errorMessage: 'overloaded' }
const timedOut: Reply = { stopReason: 'aborted', content: [] }

const theme: BandTheme = { fg: (color, text) => (color === 'warning' ? `[${text}]` : text) }

const T0 = 'a'.repeat(40)
const T1 = 'b'.repeat(40)
const T2 = 'c'.repeat(40)
const T3 = 'd'.repeat(40)

const ALL = { 'code-review': { at: 1, tree: T0 }, qa: { at: 1, tree: T0 }, 'qa-tour': { at: 1, tree: T0 } }

const CROSSED = '✗ cr  ✗ fm  ✗ qa  ✗ qt'

const TICKED = '✓ cr  ✗ fm  ✓ qa  ✓ qt'

const message = (value: Record<string, unknown>): PiEntry => ({ type: 'message', message: value })

const savedEntry = (data: unknown): PiEntry => ({ type: 'custom', customType: 'dev-phase', data })

const decided = savedEntry({ runs: ALL, topic: null })

function gate() {
  let open: () => void = () => undefined
  const opened = new Promise<void>(resolve => {
    open = resolve
  })
  return { open, opened }
}

async function flush(): Promise<void> {
  for (let i = 0; i < 60; i += 1) await Promise.resolve()
}

function session(world: World = {}) {
  const handlers = new Map<string, (event: never, ctx: PiContext<FakeSignal>) => unknown>()
  let branch = [...(world.branch ?? [])]
  const prompts: string[] = []
  const notices: string[] = []
  const debugs: string[] = []
  const timers: Timer[] = []
  const widgets: string[] = []
  let renders = 0
  let now = 0
  let name = world.sessionName
  let widgetLines: ((width: number) => string[]) | undefined
  const git: Git = { tree: T0, stats: {}, isRepo: true, held: Promise.resolve(), ...world.git }
  const gitCalls: GitCall[] = []

  const deps: Deps<FakeSignal> = {
    setTimer: (run, ms) => timers.push({ at: now + ms, run, isCleared: false }) - 1,
    clearTimer: handle => {
      const timer = timers[handle as number]
      if (timer !== undefined) timer.isCleared = true
    },
    now: () => now,
    abortController: () => {
      const signal = { aborted: false }
      return { signal, abort: () => (signal.aborted = true) }
    },
    deadline: signal => signal,
    truncate: text => text,
    createPromptHeader: () => ({ isMounted: false, mount: () => undefined, dispose: () => undefined }),
    run: async (argv, options): Promise<Ran> => {
      gitCalls.push({ argv, ...options })
      await git.held
      if (!git.isRepo) return { exitCode: 128, stdout: '', stderr: 'fatal: not a git repository\n' }
      const rows = argv.slice(4).map(tree => `${tree}\t${git.stats[tree] ?? ''}\n`)
      return { exitCode: 0, stdout: `${git.tree}\n${rows.join('')}`, stderr: '' }
    },
    tallyParameters: { type: 'object' },
    home: '/u',
    debug: text => debugs.push(text),
  }
  const reply = world.reply ?? (() => said('FEATURE: none'))
  const ctx: PiContext<FakeSignal> = {
    mode: world.mode ?? 'tui',
    cwd: '/u/w',
    ui: {
      setWidget: (key, content) => {
        widgets.push(key)
        const widget = content({ requestRender: () => (renders += 1) }, theme)
        widgetLines = width => widget.render(width)
      },
      notify: text => notices.push(text),
    },
    sessionManager: { getBranch: () => branch },
    modelRegistry: {
      find: (provider, id) => ({ provider, id }),
      hasConfiguredAuth: () => world.hasAuth ?? true,
      streamSimple: (model, context) => {
        prompts.push(context.messages[0]?.content ?? '')
        const call = prompts.length
        return { result: async () => reply(call) }
      },
    },
    isIdle: world.isIdle ?? (() => true),
  }
  const tools: TallyToolDefinition<unknown>[] = []
  const pi: Pi<FakeSignal> = {
    on: (event, handler) => handlers.set(event, handler),
    registerTool: definition => tools.push(definition),
    appendEntry: (customType, data) => branch.push({ type: 'custom', customType, data }),
    setSessionName: next => {
      name = next
    },
    getSessionName: () => name,
    getCommands: () => [
      { name: 'skill:commit', source: 'skill', sourceInfo: { path: COMMIT_SKILL } },
      { name: 'skill:code-review', source: 'skill', sourceInfo: { path: REVIEW_SKILL } },
      { name: 'skill:qa', source: 'skill', sourceInfo: { path: QA_SKILL } },
      { name: 'skill:chipshot', source: 'skill', sourceInfo: { path: PLAN_SKILL } },
    ],
  }
  createChecklist(deps)(pi)

  const emit = async (event: string, payload: object = {}): Promise<void> => {
    await handlers.get(event)?.(payload as never, ctx)
    await flush()
  }

  const tool = (toolName: string, input: Record<string, unknown>, isError = false) =>
    emit('tool_result', { toolName, input, isError })

  const skill = (skillName: string) =>
    emit('message_end', {
      message: { role: 'user', content: `<skill name="${skillName}" location="/s">\n\nbody\n</skill>` },
    })

  const run = async (work: () => Promise<void> = async () => undefined, end = { stop: 'stop', aborted: false }) => {
    await emit('agent_start')
    branch.push(message({ role: 'user', content: 'go on' }))
    await work()
    branch.push(message({ role: 'assistant', content: [{ type: 'text', text: 'Done.' }], stopReason: end.stop }))
    await emit('turn_end')
    await emit('agent_end', { messages: [{ role: 'assistant', stopReason: end.stop }] })
    await emit('agent_settled', { aborted: end.aborted })
  }

  const advance = async (ms: number): Promise<void> => {
    now += ms
    const due = timers.filter(timer => !timer.isCleared && timer.at <= now)
    due.forEach(timer => (timer.isCleared = true))
    due.forEach(timer => timer.run())
    await flush()
  }

  const saved = () => branch.filter(entry => entry.type === 'custom').map(entry => entry.data)

  const moveTo = async (entries: PiEntry[]) => {
    branch = entries
    await emit('session_tree')
  }

  return {
    get branch() {
      return branch
    },
    prompts,
    git,
    gitCalls,
    notices,
    debugs,
    widgets,
    emit,
    tool,
    skill,
    run,
    advance,
    saved,
    moveTo,
    renders: () => renders,
    band: () => widgetLines?.(200).at(-1) ?? '',
    lines: () => widgetLines?.(200) ?? [],
    name: () => name,
    tools,
    findings: async (params: Record<string, unknown>) => {
      const result = await tools[0]?.execute('call-1', params)
      await flush()
      return result
    },
    start: (reason = 'startup') => emit('session_start', { reason }),
  }
}

test('the Pi widget follows the latest delivered user message and restores the active branch', async () => {
  const oldPrompt = message({ role: 'user', content: 'Old branch\nOther details' })
  const s = session({ branch: [oldPrompt, decided] })
  await s.start('resume')
  expect(s.lines()).toEqual(['› Old branch', TICKED])

  await s.emit('message_end', {
    message: { role: 'user', content: [{ type: 'text', text: 'Review the résumé\r\nThen give me details' }] },
  })
  await s.emit('message_end', { message: { role: 'assistant', content: 'I reviewed it.' } })
  expect(s.lines()).toEqual(['› Review the résumé', TICKED])

  await s.moveTo([decided])
  expect(s.lines()).toEqual([TICKED])
  await s.moveTo([oldPrompt, decided])
  expect(s.lines()).toEqual(['› Old branch', TICKED])
})

test('the Pi preview renders the original skill command line', async () => {
  const s = session()
  await s.start()
  await s.emit('message_end', {
    message: { role: 'user', content: '<skill name="qa" location="/s">\nbody\n</skill>\n\nCheck login\nAll browsers' },
  })
  expect(s.lines()).toEqual(['› /skill:qa Check login', '✗ cr  ✗ fm  ✓ qa  ✗ qt'])
})

describe('check runs', () => {
  test('a fresh session shows every check crossed, takes no snapshot and asks nothing', async () => {
    const s = session()
    await s.start()
    expect(s.band()).toBe(CROSSED)
    expect(s.widgets).toEqual(['workbench-checklist'])
    await s.advance(IDLE_MS)
    expect(s.gitCalls).toEqual([])
    expect(s.prompts).toEqual([])
  })

  test('a delivered /skill: message opens a run that its settled run closes with a snapshot', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(async () => {
      await s.skill('qa')
      expect(s.band()).toBe('✗ cr  ✗ fm  ✓ qa  ✗ qt')
      expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: 0 } }, topic: null })
    })
    expect(s.band()).toBe('✗ cr  ✗ fm  ✓ qa  ✗ qt')
    expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: 0, tree: T1 } }, topic: null })
    expect(s.gitCalls).toEqual([
      { argv: ['sh', '-c', expect.stringContaining('git write-tree'), 'sh'], cwd: '/u/w', timeoutMs: SNAPSHOT_TIMEOUT_MS },
    ])
  })

  test('lines changed after a check ran show next to it as a warning', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(() => s.skill('qa'))
    s.git.tree = T2
    s.git.stats[T1] = ' 2 files changed, 10 insertions(+), 2 deletions(-)'
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    expect(s.band()).toBe('✗ cr  ✗ fm  [✓] qa [+12]  ✗ qt')
    expect(s.gitCalls.at(-1)?.argv.slice(3)).toEqual(['sh', T1])
  })

  test('a binary-only change counts its files', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(() => s.skill('qa-tour'))
    s.git.tree = T2
    s.git.stats[T1] = ' 1 file changed, 0 insertions(+), 0 deletions(-)'
    await s.run()
    expect(s.band()).toBe('✗ cr  ✗ fm  ✗ qa  [✓] qt [+1]')
  })

  test('a snapshot git can no longer compare shows a question mark', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(() => s.skill('qa'))
    s.git.tree = T2
    s.git.stats[T1] = '?'
    await s.run()
    expect(s.band()).toBe('✗ cr  ✗ fm  [✓] qa [?]  ✗ qt')
  })

  test('the next check skill closes the run before it at its own start', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(async () => {
      await s.skill('qa')
      s.git.tree = T2
      await s.skill('code-review')
      s.git.tree = T3
      s.git.stats[T2] = ' 1 file changed, 5 insertions(+)'
    })
    expect(s.band()).toBe('✓ cr  ✗ fm  [✓] qa [+5]  ✗ qt')
    expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: 0, tree: T2 }, 'code-review': { at: 0, tree: T3 } }, topic: null })
  })

  test('another skill closes an open run at its start', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(async () => {
      await s.skill('qa')
      s.git.tree = T2
      await s.tool('read', { path: PLAN_SKILL })
      s.git.tree = T3
      s.git.stats[T2] = ' 1 file changed, 3 deletions(-)'
    })
    expect(s.band()).toBe('✗ cr  ✗ fm  [✓] qa [+3]  ✗ qt')
  })

  test('running a check again starts its count over', async () => {
    const s = session({ branch: [decided], git: { tree: T1, stats: { [T0]: ' 1 file changed, 7 insertions(+)' } } })
    await s.start('resume')
    expect(s.band()).toBe('[✓] cr [+7]  ✗ fm  [✓] qa [+7]  [✓] qt [+7]')
    await s.run(() => s.skill('qa'))
    expect(s.band()).toBe('[✓] cr [+7]  ✗ fm  ✓ qa  [✓] qt [+7]')
  })

  test('an aborted run keeps the checks its skills ran and closes them', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(() => s.skill('code-review'), { stop: 'aborted', aborted: true })
    expect(s.band()).toBe('✓ cr  ✗ fm  ✗ qa  ✗ qt')
    expect(s.saved().at(-1)).toEqual({ runs: { 'code-review': { at: 0, tree: T1 } }, topic: null })
  })

  test('outside a git repository a run closes without a snapshot and stays green', async () => {
    const s = session({ git: { isRepo: false } })
    await s.start()
    await s.run(() => s.skill('qa'))
    expect(s.band()).toBe('✗ cr  ✗ fm  ✓ qa  ✗ qt')
    expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: 0, tree: null } }, topic: null })
    expect(s.debugs).toEqual(['snapshot exited 128: fatal: not a git repository'])
  })

  test('a /skill: typed but never delivered opens nothing', async () => {
    const s = session()
    await s.start()
    await s.emit('input', { text: '/skill:qa' })
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    expect(s.band()).toBe(CROSSED)
  })

  test('the model reading a skill file opens its run', async () => {
    const s = session()
    await s.start()
    await s.run(() => s.tool('read', { path: '~/.pi/agent/skills/code-review/SKILL.md' }))
    expect(s.band()).toBe('✓ cr  ✗ fm  ✗ qa  ✗ qt')
  })

  test('the model printing a skill file in the shell opens its run', async () => {
    const s = session()
    await s.start()
    await s.run(() => s.tool('bash', { command: `cat ${QA_SKILL} | head -50` }))
    expect(s.band()).toBe('✗ cr  ✗ fm  ✓ qa  ✗ qt')
  })

  test('a failed read of a skill file opens nothing', async () => {
    const s = session()
    await s.start()
    await s.tool('read', { path: REVIEW_SKILL }, true)
    await s.tool('bash', { command: `cat ${REVIEW_SKILL}` }, true)
    expect(s.band()).toBe(CROSSED)
  })

  test('a run asks the terminal to redraw', async () => {
    const s = session()
    await s.start()
    const before = s.renders()
    await s.tool('read', { path: QA_SKILL })
    expect(s.renders()).toBe(before + 1)
  })
})

describe('feature names', () => {
  test('an edit asks the model after the idle wait, which names the feature', async () => {
    const s = session({ branch: [decided], reply: () => said('FEATURE: CSV export') })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS - 1)
    expect(s.prompts).toEqual([])
    await s.advance(1)
    expect(s.prompts).toEqual([expect.stringContaining('user: go on')])
    expect(s.prompts[0]).toContain('FEATURE: <name|none>')
    expect(s.name()).toBe('CSV export')
    expect(s.band()).toBe(TICKED)
  })

  test('a check skill or a planning skill asks the model after its run', async () => {
    const s = session({ branch: [decided], reply: () => said('FEATURE: login bug') })
    await s.start('resume')
    await s.run(() => s.tool('read', { path: PLAN_SKILL }))
    await s.advance(IDLE_MS)
    await s.run(() => s.skill('qa'))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(2)
    expect(s.name()).toBe('login bug')
  })

  test('another skill without edits asks nothing', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.skill('commit'))
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('an ordinary shell command or an edit without a path asks nothing', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(async () => {
      await s.tool('bash', { command: 'ls -la' })
      await s.tool('edit', {})
    })
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('a failed edit asks nothing', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }, true))
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('a conversation without tools is named once', async () => {
    const s = session({ reply: () => said('FEATURE: CSV export') })
    await s.start()
    await s.run()
    await s.advance(IDLE_MS)
    await s.run()
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(1)
    expect(s.name()).toBe('CSV export')
  })

  test("commits and check runs, including the user's own, ask again", async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.tool('bash', { command: 'git commit -m "x"' }))
    await s.advance(IDLE_MS)
    await s.emit('user_bash', { command: 'npm test' })
    await s.run()
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(2)
  })

  test('a run that starts within the idle wait moves the question to its own end', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS / 2)
    await s.run()
    await s.advance(IDLE_MS / 2)
    expect(s.prompts).toEqual([])
    await s.advance(IDLE_MS / 2)
    expect(s.prompts).toHaveLength(1)
  })

  test('an aborted run asks nothing', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }), { stop: 'stop', aborted: true })
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('a run that ended in an error asks nothing', async () => {
    const s = session({ branch: [decided] })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }), { stop: 'error', aborted: false })
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })
})

describe('model replies', () => {
  test('a failed question is asked again after the next run', async () => {
    const s = session({ reply: call => (call <= 2 ? failed : said('FEATURE: CSV export')) })
    await s.start()
    await s.run(() => s.tool('write', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(2)
    await s.run()
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(3)
    expect(s.name()).toBe('CSV export')
  })

  test('a timed-out model falls back to the second model', async () => {
    const s = session({ reply: call => (call === 1 ? timedOut : said('FEATURE: CSV export')) })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(2)
    expect(s.name()).toBe('CSV export')
  })

  test('a reply cut off by the token limit is still used', async () => {
    const s = session({ reply: () => ({ stopReason: 'length', content: [{ type: 'text', text: 'FEATURE: CSV export\nREA' }] }) })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.name()).toBe('CSV export')
  })

  test('an unparseable reply is logged and keeps the feature', async () => {
    const topic = { name: 'CSV export', at: 1, titled: 'CSV export' }
    const s = session({
      branch: [savedEntry({ runs: ALL, topic })],
      sessionName: 'CSV export',
      reply: () => said('It is the export.'),
    })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.debugs).toEqual(['unparseable verdict: It is the export.'])
    expect(s.saved().at(-1)).toEqual({ runs: ALL, topic })
  })

  test('the same feature keeps the time it was first named', async () => {
    const topic = { name: 'CSV export', at: 1, titled: 'CSV export' }
    const s = session({
      branch: [savedEntry({ runs: ALL, topic })],
      sessionName: 'CSV export',
      reply: () => said('FEATURE: CSV export'),
    })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(1)
    expect(s.saved()).toEqual([{ runs: ALL, topic }])
  })

  test('a verdict that arrives mid-run is saved at the next turn boundary', async () => {
    let isIdle = true
    const held = gate()
    const s = session({
      isIdle: () => isIdle,
      reply: async () => {
        await held.opened
        return said('FEATURE: CSV export')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    const count = s.saved().length
    isIdle = false
    held.open()
    await flush()
    expect(s.saved()).toHaveLength(count)
    await s.emit('turn_end')
    expect(s.saved().at(-1)).toEqual({ runs: {}, topic: { name: 'CSV export', at: IDLE_MS, titled: 'CSV export' } })
    expect(s.name()).toBe('CSV export')
  })

  test('a verdict overtaken by a checklist skill is dropped', async () => {
    const held = gate()
    const s = session({
      reply: async () => {
        await held.opened
        return said('FEATURE: CSV export')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.skill('qa')
    held.open()
    await flush()
    expect(s.prompts).toHaveLength(1)
    expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: IDLE_MS } }, topic: null })
  })

  test('a run that settles while a verdict is pending is asked about after it', async () => {
    const held = gate()
    const s = session({
      reply: async call => {
        if (call === 1) await held.opened
        return said(call === 1 ? 'FEATURE: none' : 'FEATURE: CSV export')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.run(() => s.tool('bash', { command: 'npm test' }))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(1)
    held.open()
    await flush()
    expect(s.prompts).toHaveLength(2)
    expect(s.name()).toBe('CSV export')
  })

  test('a queued question whose run was followed by another waits for that run', async () => {
    const held = gate()
    const s = session({
      reply: async call => {
        if (call === 1) await held.opened
        return said('FEATURE: none')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.run(() => s.tool('bash', { command: 'npm test' }))
    await s.advance(IDLE_MS)
    await s.emit('agent_start')
    held.open()
    await flush()
    expect(s.prompts).toHaveLength(1)
    await s.emit('agent_end', { messages: [{ role: 'assistant', stopReason: 'stop' }] })
    await s.emit('agent_settled', { aborted: false })
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(2)
  })

  test('missing credentials are reported once', async () => {
    const s = session({ hasAuth: false })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.run(() => s.tool('edit', { path: '/u/w/b.ts' }))
    await s.advance(IDLE_MS)
    expect(s.notices).toEqual(['workbench: no credentials for openrouter/deepseek/deepseek-v4.1-flash-1017; feature names are off'])
  })
})

describe('sessions and branches', () => {
  test('a verdict is remembered on the branch so a resume asks nothing', async () => {
    const s = session()
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.saved().at(-1)).toEqual({ runs: {}, topic: null })

    const resumed = session({ branch: [message({ role: 'user', content: 'hi' }), ...s.branch] })
    await resumed.start('resume')
    expect(resumed.prompts).toEqual([])
  })

  test('saved runs come back on start with the lines changed since, without asking', async () => {
    const s = session({
      branch: [
        message({ role: 'user', content: 'hi' }),
        savedEntry({ runs: { qa: { at: 1, tree: T1 } }, topic: { name: 'login bug', at: 5, titled: 'login bug' } }),
      ],
      sessionName: 'login bug',
      git: { tree: T2, stats: { [T1]: ' 1 file changed, 4 insertions(+)' } },
    })
    await s.start('resume')
    expect(s.band()).toBe('✗ cr  ✗ fm  [✓] qa [+4]  ✗ qt')
    expect(s.prompts).toEqual([])
  })

  test('a run saved while still open is closed by the first snapshot', async () => {
    const s = session({
      branch: [message({ role: 'user', content: 'hi' }), savedEntry({ runs: { qa: { at: 1 } }, topic: null })],
      git: { tree: T1 },
    })
    await s.start('resume')
    expect(s.saved().at(-1)).toEqual({ runs: { qa: { at: 1, tree: T1 } }, topic: null })
  })

  test('a session saved before the snapshots starts crossed, keeps its name and asks nothing', async () => {
    const topic = { name: 'login bug', at: 5, titled: 'old name' }
    const legacyChecks = { 'code-review': true, 'fixes-made': true, qa: true, 'qa-tour': true }
    for (const data of [{ checks: legacyChecks, topic }, { record: { phase: 'manual QA', at: 5, source: 'log' }, topic }]) {
      const s = session({ branch: [message({ role: 'user', content: 'hi' }), savedEntry(data)], sessionName: 'old name' })
      await s.start('resume')
      expect(s.band()).toBe(CROSSED)
      expect(s.name()).toBe('login bug')
      expect(s.prompts).toEqual([])
    }
  })

  test('a session with history but nothing saved is named once on start', async () => {
    const s = session({
      branch: [message({ role: 'user', content: 'plan the export' })],
      reply: () => said('FEATURE: CSV export'),
    })
    await s.start('resume')
    expect(s.prompts).toHaveLength(1)
    expect(s.name()).toBe('CSV export')
  })

  test('a name the user chose is kept while the name the mod gave follows the feature', async () => {
    const topic = { name: 'login bug', at: 1, titled: 'old name' }
    const branch = [savedEntry({ runs: {}, topic })]
    const chosen = session({ branch, sessionName: 'mine' })
    await chosen.start('resume')
    expect(chosen.name()).toBe('mine')

    const given = session({ branch, sessionName: 'old name' })
    await given.start('resume')
    expect(given.name()).toBe('login bug')
  })

  test('the mod keeps naming the session after a verdict cleared the feature', async () => {
    const topic = { name: 'login bug', at: 1, titled: 'login bug' }
    const s = session({
      branch: [message({ role: 'user', content: 'hi' }), savedEntry({ runs: {}, topic })],
      sessionName: 'login bug',
      reply: call => said(call === 1 ? 'FEATURE: none' : 'FEATURE: CSV export'),
    })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.run(() => s.tool('edit', { path: '/u/w/b.ts' }))
    await s.advance(IDLE_MS)
    expect(s.name()).toBe('CSV export')
  })

  test('moving to another branch shows its runs with the lines changed since and drops a pending question', async () => {
    const s = session({ branch: [decided], git: { stats: { [T1]: ' 3 files changed, 9 deletions(-)' } } })
    await s.start('resume')
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.moveTo([
      message({ role: 'user', content: 'hi' }),
      savedEntry({ runs: { 'code-review': { at: 1, tree: T1 } }, topic: null }),
    ])
    expect(s.band()).toBe('[✓] cr [+9]  ✗ fm  ✗ qa  ✗ qt')
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('a snapshot that returns after a move to another branch is dropped', async () => {
    const held = gate()
    const s = session({ git: { tree: T1, held: held.opened } })
    await s.start()
    await s.run(() => s.skill('qa'))
    const other = savedEntry({ runs: { 'code-review': { at: 1, tree: T1 } }, topic: null })
    await s.moveTo([message({ role: 'user', content: 'hi' }), other])
    held.open()
    await flush()
    expect(s.band()).toBe('✓ cr  ✗ fm  ✗ qa  ✗ qt')
    expect(s.saved()).toEqual([other.data])
  })

  test('moving to another branch drops a verdict that was still on its way', async () => {
    const held = gate()
    const s = session({
      reply: async () => {
        await held.opened
        return said('FEATURE: CSV export')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    expect(s.prompts).toHaveLength(1)
    await s.moveTo([message({ role: 'user', content: 'hi' }), decided])
    held.open()
    await flush()
    expect(s.saved()).toEqual([decided.data])
  })

  test('moving to a branch with history but nothing saved names it', async () => {
    const s = session({ branch: [decided], reply: () => said('FEATURE: CSV export') })
    await s.start('resume')
    await s.moveTo([message({ role: 'user', content: 'plan it' })])
    expect(s.prompts).toHaveLength(1)
    expect(s.band()).toBe(CROSSED)
    expect(s.name()).toBe('CSV export')
  })

  test('outside the terminal UI nothing is drawn, snapshotted, asked or saved', async () => {
    const s = session({ mode: 'print', branch: [message({ role: 'user', content: 'hi' })] })
    await s.start()
    await s.run(async () => {
      await s.skill('qa')
      await s.tool('edit', { path: '/u/w/a.ts' })
    })
    await s.advance(IDLE_MS)
    expect(s.widgets).toEqual([])
    expect(s.gitCalls).toEqual([])
    expect(s.prompts).toEqual([])
    expect(s.saved()).toEqual([])
  })

  test('shutdown cancels a pending question', async () => {
    const s = session()
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.emit('session_shutdown', { reason: 'quit' })
    await s.advance(IDLE_MS)
    expect(s.prompts).toEqual([])
  })

  test('a verdict that arrives after shutdown is discarded', async () => {
    const held = gate()
    const s = session({
      reply: async () => {
        await held.opened
        return said('FEATURE: CSV export')
      },
    })
    await s.start()
    await s.run(() => s.tool('edit', { path: '/u/w/a.ts' }))
    await s.advance(IDLE_MS)
    await s.emit('session_shutdown', { reason: 'quit' })
    const count = s.saved().length
    held.open()
    await flush()
    expect(s.saved()).toHaveLength(count)
    expect(s.name()).toBeUndefined()
  })
})

describe('review tally', () => {
  test('the findings tool is registered once at load', () => {
    const s = session()
    expect(s.tools.map(tool => tool.name)).toEqual(['workbench_findings'])
  })

  test('a tally with nothing open ticks fm, saved and closed with the snapshot at the run end', async () => {
    const s = session({ git: { tree: T1 } })
    await s.start()
    await s.run(async () => {
      await s.skill('code-review')
      expect(s.band()).toBe('✓ cr  ✗ fm  ✗ qa  ✗ qt')
      const result = await s.findings({ open: 0, fixed: 2, declined: 1 })
      expect(result?.content).toEqual([{ type: 'text', text: 'Recorded: 2 fixed, 1 declined, 0 open.' }])
      expect(s.band()).toBe('✓ cr  ✓ fm  ✗ qa  ✗ qt')
    })
    expect(s.saved().at(-1)).toEqual({
      runs: { 'code-review': { at: 0, tree: T1 }, 'fixes-made': { at: 0, open: 0, tree: T1 } },
      topic: null,
    })
  })

  test('open findings show their count until a later tally clears them', async () => {
    const s = session()
    await s.start()
    await s.run(async () => {
      await s.skill('code-review')
      await s.findings({ open: 3, fixed: 0, declined: 0 })
    })
    expect(s.band()).toBe('✓ cr  ✗ fm 3 open  ✗ qa  ✗ qt')
    await s.run(() => s.findings({ open: 0, fixed: 3, declined: 0 }).then(() => undefined))
    expect(s.band()).toBe('✓ cr  ✓ fm  ✗ qa  ✗ qt')
  })

  test('a malformed tally is refused and records nothing', async () => {
    const s = session()
    await s.start()
    await s.skill('code-review')
    await expect(s.findings({ open: 'none', fixed: 1, declined: 0 })).rejects.toThrow(
      'open, fixed and declined must each be a whole number of findings',
    )
    expect(s.band()).toBe('✓ cr  ✗ fm  ✗ qa  ✗ qt')
  })
})

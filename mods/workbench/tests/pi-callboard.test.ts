import { expect, test } from 'claude-code/testing'

import { createCallboard } from '../pi/callboard'
import type { CallboardContext, CallboardPi } from '../pi/callboard'

type Lookup = { code: number; stdout: string }

async function flush(): Promise<void> {
  for (let i = 0; i < 20; i += 1) await Promise.resolve()
}

function session(lookups: Lookup[], mode = 'tui') {
  const handlers = new Map<string, (event: never, ctx: CallboardContext) => unknown>()
  const channels = new Map<string, (data: unknown) => void>()
  const calls: string[][] = []
  const widgets: string[] = []
  let renders = 0
  let lines: ((width: number) => string[]) | undefined
  const ctx: CallboardContext = {
    mode,
    cwd: '/u/wrksp/flyrail/dev1',
    ui: {
      setWidget: (key, content) => {
        widgets.push(key)
        const widget = content({ requestRender: () => (renders += 1) }, { fg: (color, text) => `<${color}>${text}` })
        lines = width => widget.render(width)
      },
    },
    sessionManager: { getSessionId: () => '01a1e7c3-a33a-7591-abc9-f7943c2c67fb' },
  }
  const pi: CallboardPi = {
    on: (event, handler) => handlers.set(event, handler),
    exec: async (command, args) => {
      calls.push([command, ...args])
      const next = lookups[Math.min(calls.length, lookups.length) - 1] ?? { code: 1, stdout: '' }
      return { ...next, stderr: '' }
    },
    events: {
      on: (channel, handler) => {
        channels.set(channel, handler)
        return () => channels.delete(channel)
      },
    },
  }
  createCallboard({ truncate: (text, width) => text.slice(0, width), debug: () => undefined })(pi)
  const emit = async (event: string, payload: object = {}): Promise<void> => {
    await handlers.get(event)?.(payload as never, ctx)
    await flush()
  }
  const broadcast = async (channel: string): Promise<void> => {
    channels.get(channel)?.('Callboard: This session joined callboard as `fr1`.')
    await flush()
  }
  return { emit, broadcast, calls, widgets, lines: (width = 80) => lines?.(width) ?? [], renders: () => renders }
}

const rows = (...rows: object[]): Lookup => ({ code: 0, stdout: JSON.stringify(rows) })

test('pi shows the callboard line dimmed in its own widget above the editor', async () => {
  const s = session([rows({ handle: 'fr1', channel: 'crew-flyrail' }, { handle: 'fr1', channel: 'flyrail' })])
  await s.emit('session_start')
  expect(s.widgets).toEqual(['workbench-callboard'])
  expect(s.calls[0]?.at(-1)).toContain("WHERE p.route = '01a1e7c3-a33a-7591-abc9-f7943c2c67fb'")
  expect(s.lines()).toEqual(['<dim>channel: flyrail (+1 more), handle: fr1'])
})

test('a callboard command refreshes the line and other commands do not', async () => {
  const s = session([rows({ handle: 'fr1', channel: null }), rows({ handle: 'fr1', channel: 'flyrail' })])
  await s.emit('session_start')
  expect(s.lines()).toEqual(['<dim>handle: fr1'])

  await s.emit('tool_result', { toolName: 'bash', input: { command: 'git status' } })
  expect(s.calls).toHaveLength(1)

  await s.emit('tool_result', { toolName: 'bash', input: { command: 'callboard group join flyrail' } })
  expect(s.calls).toHaveLength(2)
  expect(s.lines()).toEqual(['<dim>channel: flyrail, handle: fr1'])
})

test('the startup join redraws the line with the handle it got', async () => {
  const s = session([{ code: 0, stdout: '' }, rows({ handle: 'fr1', channel: 'flyrail' })])
  await s.emit('session_start')
  expect(s.lines()).toEqual([])

  await s.broadcast('callboard:joined')
  expect(s.calls).toHaveLength(2)
  expect(s.lines()).toEqual(['<dim>channel: flyrail, handle: fr1'])
})

test('a session that never joined draws no line', async () => {
  const s = session([{ code: 0, stdout: '' }])
  await s.emit('session_start')
  expect(s.lines()).toEqual([])
})

test('outside the terminal UI nothing is looked up or drawn', async () => {
  const s = session([rows({ handle: 'fr1', channel: null })], 'print')
  await s.emit('session_start')
  await s.emit('agent_settled')
  expect(s.calls).toEqual([])
  expect(s.widgets).toEqual([])
})

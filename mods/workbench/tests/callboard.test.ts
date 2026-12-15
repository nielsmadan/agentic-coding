import type { On } from 'claude-code'
import { describe, expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { callboardLine, membershipCommand, parseMembership, projectOf } from '../core/callboard'

const ROUTE = '8d500c61-7330-4697-9044-4a31e15162bf'

describe('membershipCommand', () => {
  test('looks the session up by its id as the route', () => {
    const command = membershipCommand(ROUTE)
    expect(command?.slice(0, 2)).toEqual(['sh', '-c'])
    expect(command?.at(-1)).toContain(`WHERE p.route = '${ROUTE}'`)
  })

  test('a route that could break out of the query runs nothing', () => {
    expect(membershipCommand("x' OR '1'='1")).toBeUndefined()
  })
})

describe('parseMembership', () => {
  test('a joined session with no groups has its handle and no channels', () => {
    expect(parseMembership('[{"handle":"ac-c0","channel":null}]\n')).toEqual({ handle: 'ac-c0', channels: [] })
  })

  test('channels keep the order the query gave', () => {
    const stdout = JSON.stringify([
      { handle: 'fr1', channel: 'crew-flyrail' },
      { handle: 'fr1', channel: 'flyrail' },
    ])
    expect(parseMembership(stdout)).toEqual({ handle: 'fr1', channels: ['crew-flyrail', 'flyrail'] })
  })

  test('a session that never joined has no membership', () => {
    expect(parseMembership('')).toBeNull()
  })
})

describe('projectOf', () => {
  test('a workspace checkout is named after its project folder', () => {
    expect(projectOf('/Users/u/wrksp/Callboard/dev1')).toBe('callboard')
  })

  test('anything else is named after its own folder', () => {
    expect(projectOf('/Users/u/ac/')).toBe('ac')
  })
})

describe('callboardLine', () => {
  test("the project's channel leads, with a count of the others", () => {
    expect(callboardLine({ handle: 'ac-c0', channels: ['crew-x', 'ac', 'intro'] }, 'ac')).toBe(
      'channel: ac (+2 more), handle: ac-c0',
    )
  })

  test('without a project channel the latest joined leads', () => {
    expect(callboardLine({ handle: 'fr1', channels: ['crew-flyrail'] }, 'ac')).toBe(
      'channel: crew-flyrail, handle: fr1',
    )
  })

  test('a session in no group shows its handle alone', () => {
    expect(callboardLine({ handle: 'ac-c0', channels: [] }, 'ac')).toBe('handle: ac-c0')
  })

  test('a session that never joined shows nothing', () => {
    expect(callboardLine(null, 'ac')).toBe('')
  })
})

const BAND = {
  plugin: 'workbench',
  component: 'AbovePrompt',
  surface: 'terminal',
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

type Lookup = { exitCode: number; stdout: string }

function engine(on: On, lookups: Lookup[]) {
  const commands: (readonly string[])[] = []
  mock.store(on, {})
  const clock = mock.clock(on)
  on('tool.register', ($, e) => ({ value: { tool: `mcp__workbench__${e.name}` } }))
  on('session.id', () => ({ value: ROUTE }))
  on('session.root', () => ({ value: '/Users/u/ac' }))
  on('session.turns', () => ({ value: 0 }))
  on('session.messages', () => ({ value: [] }))
  on('ui.log', () => ({ value: undefined }))
  on('process.run', ($, e) => {
    commands.push(e.argv)
    const next = lookups[Math.min(commands.length, lookups.length) - 1] ?? { exitCode: 1, stdout: '' }
    return { value: { ...next, stderr: '' } as never }
  })
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('tool.call', () => ({ result: {}, text: 'ok' }) as never)
  return { clock, commands }
}

async function callboardRow($: Engine): Promise<string | undefined> {
  const ui = await $.ui.mount(BAND)
  const found = await ui.findAll({ type: 'Text', text: /handle:/ })
  await ui.unmount()
  return found[0]?.text
}

const rows = (...rows: object[]): Lookup => ({ exitCode: 0, stdout: JSON.stringify(rows) })

test('the band shows the callboard handle and channel under the checklist', async ($, on) => {
  const { clock } = engine(on, [rows({ handle: 'ac-c0', channel: 'crew-x' }, { handle: 'ac-c0', channel: 'ac' })])
  await $.session.start({ cwd: '/Users/u/ac', surface: 'terminal', isInteractive: true })
  await clock.advance(1)
  expect(await callboardRow($)).toBe('channel: ac (+1 more), handle: ac-c0')
})

test('a callboard command the agent runs refreshes the line', async ($, on) => {
  const { clock, commands } = engine(on, [rows({ handle: 'ac-c0', channel: null }), rows({ handle: 'ac-c0', channel: 'ac' })])
  await $.session.start({ cwd: '/Users/u/ac', surface: 'terminal', isInteractive: true })
  await clock.advance(1)
  expect(await callboardRow($)).toBe('handle: ac-c0')

  await $.tool.call({ tool: 'Bash', command: 'callboard group join ac' })
  await clock.advance(1)
  expect(commands).toHaveLength(2)
  expect(await callboardRow($)).toBe('channel: ac, handle: ac-c0')
})

test('a failed lookup leaves the line out', async ($, on) => {
  const { clock } = engine(on, [{ exitCode: 1, stdout: '' }])
  await $.session.start({ cwd: '/Users/u/ac', surface: 'terminal', isInteractive: true })
  await clock.advance(1)
  expect(await callboardRow($)).toBeUndefined()
})

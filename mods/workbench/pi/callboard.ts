import { callboardLine, membershipCommand, parseMembership, projectOf } from '../core/callboard'
import type { BandTheme } from './band'

type Repaint = { requestRender(): void }

type Widget = { render(width: number): string[]; invalidate(): void }

export type CallboardContext = {
  mode: string
  cwd: string
  ui: {
    setWidget(key: string, content: (tui: Repaint, theme: BandTheme) => Widget, options: { placement: 'aboveEditor' }): void
  }
  sessionManager: { getSessionId(): string }
}

export type CallboardPi = {
  on(event: string, handler: (event: never, ctx: CallboardContext) => unknown): unknown
  exec(command: string, args: string[], options?: { timeout?: number }): Promise<{ stdout: string; stderr: string; code: number }>
  events: { on(channel: string, handler: (data: unknown) => void): () => void }
}

export type CallboardEvents = {
  session_start: object
  session_shutdown: object
  tool_result: { toolName: string; input: Record<string, unknown> }
  user_bash: { command: string }
  agent_settled: object
}

export type CallboardDeps = {
  truncate(text: string, width: number): string
  debug(text: string): void
}

const WIDGET = 'workbench-callboard'
const JOINED_CHANNEL = 'callboard:joined'
const LOOKUP_TIMEOUT_MS = 5000

export const createCallboard =
  (deps: CallboardDeps) =>
  (pi: CallboardPi): void => {
    let ctx: CallboardContext | undefined
    let isActive = false
    let isDisposed = false
    let line = ''
    let asked = 0
    let repaint: Repaint | undefined

    const on = <K extends keyof CallboardEvents>(
      event: K,
      handler: (e: CallboardEvents[K], c: CallboardContext) => void,
    ): void => {
      pi.on(event, handler as (e: never, c: CallboardContext) => unknown)
    }

    const show = (next: string): void => {
      if (next === line) return
      line = next
      repaint?.requestRender()
    }

    const lookup = async (context: CallboardContext): Promise<string> => {
      const command = membershipCommand(context.sessionManager.getSessionId())
      if (command === undefined) return ''
      const [bin = '', ...args] = command
      const { code, stdout, stderr } = await pi.exec(bin, args, { timeout: LOOKUP_TIMEOUT_MS })
      if (code !== 0) {
        deps.debug(`callboard lookup exited ${code}: ${stderr.trim().slice(0, 200)}`)
        return ''
      }
      return callboardLine(parseMembership(stdout), projectOf(context.cwd))
    }

    const refresh = (): void => {
      const context = ctx
      if (context === undefined || !isActive || isDisposed) return
      asked += 1
      const ask = asked
      void lookup(context)
        .then(next => {
          if (ask === asked && !isDisposed) show(next)
        })
        .catch(error => deps.debug(`callboard lookup failed: ${String(error)}`))
    }

    on('session_start', (e, c) => {
      ctx = c
      isActive = c.mode === 'tui'
      if (!isActive) return
      c.ui.setWidget(
        WIDGET,
        (tui, theme) => {
          repaint = tui
          return {
            render: width => (line === '' ? [] : [theme.fg('dim', deps.truncate(line, width))]),
            invalidate: () => undefined,
          }
        },
        { placement: 'aboveEditor' },
      )
      refresh()
    })

    on('session_shutdown', () => {
      isDisposed = true
      repaint = undefined
    })

    on('tool_result', e => {
      if (e.toolName === 'bash' && String(e.input.command ?? '').includes('callboard')) refresh()
    })

    on('user_bash', e => {
      if (e.command.includes('callboard')) refresh()
    })

    on('agent_settled', () => refresh())

    pi.events.on(JOINED_CHANNEL, () => refresh())
  }

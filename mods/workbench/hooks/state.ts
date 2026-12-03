import type { EngineInterface } from 'claude-code'

export type Dollar = EngineInterface

export function debug($: Dollar, text: string): void {
  $.ui.log(`workbench: ${text}`, { to: 'debug' })
}

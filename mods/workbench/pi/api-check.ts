import type { TSchema } from 'typebox'

import type { ExtensionAPI, ExtensionContext, ExtensionEvent } from '@earendil-works/pi-coding-agent'

import type { CallboardContext, CallboardEvents, CallboardPi } from './callboard'
import type { Pi, PiContext, PiEvents } from './checklist'
import type { PeerContext, PeerEvents, PeerPi } from './peer'
import workbench from './index'

type Payload<K extends string> = Extract<ExtensionEvent, { type: K }>

export const entry: (pi: Pi<AbortSignal, TSchema> & CallboardPi & PeerPi<AbortSignal>) => void = workbench

export const context = (ctx: ExtensionContext): PiContext<AbortSignal> & CallboardContext & PeerContext<AbortSignal> => ctx

export const api = (pi: ExtensionAPI): Omit<Pi<AbortSignal, TSchema>, 'on'> & Omit<CallboardPi, 'on'> & Omit<PeerPi<AbortSignal>, 'on'> =>
  pi

export const events: { [K in keyof PiEvents]: (event: Payload<K>) => PiEvents[K] } = {
  session_start: event => event,
  session_tree: event => event,
  session_shutdown: event => event,
  message_end: event => event,
  agent_start: event => event,
  tool_result: event => event,
  user_bash: event => event,
  turn_end: event => event,
  agent_end: event => event,
  agent_settled: event => event,
}

export const callboardEvents: { [K in keyof CallboardEvents]: (event: Payload<K>) => CallboardEvents[K] } = {
  session_start: event => event,
  session_shutdown: event => event,
  tool_result: event => event,
  user_bash: event => event,
  agent_settled: event => event,
}

export const peerEvents: { [K in keyof PeerEvents]: (event: Payload<K>) => PeerEvents[K] } = {
  session_start: event => event,
  session_tree: event => event,
  session_shutdown: event => event,
  input: event => event,
}

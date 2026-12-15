import type { Register } from 'claude-code'

import { registerBand } from './band'
import { refresh as refreshCallboard } from './callboard'
import { prunePeers, registerPeer } from './peer'
import {
  newTracker,
  onBash,
  onClassicSessionStart,
  onSessionStart,
  onTurnComplete,
  registerChecklist,
  registerTallyTool,
} from './checklist'

export const register: Register = on => {
  const tracker = newTracker()
  registerChecklist(on, tracker)
  registerBand(on)
  registerPeer(on)

  on('session.start', async ($, e, next) => {
    await registerTallyTool($)
    await onSessionStart($, tracker)
    await prunePeers($)
    const started = await next(e)
    refreshCallboard($)
    return started
  })

  on('classic.SessionStart', async ($, e, next) => {
    await onClassicSessionStart($, tracker, e)
    const result = await next(e)
    refreshCallboard($)
    return result
  })

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    onBash(tracker, e.command)
    if (e.agentId === undefined && e.command.includes('callboard')) refreshCallboard($)
    return ran
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    await onTurnComplete($, tracker, e)
    if (e.agentId === undefined) refreshCallboard($)
    return done
  })
}

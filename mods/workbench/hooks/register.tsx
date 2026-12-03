import type { Register } from 'claude-code'

import { registerBand } from './band'
import { refresh as refreshCallboard } from './callboard'
import { newTracker, onBash, onClassicSessionStart, onSessionStart, onTurnComplete, registerChecklist } from './checklist'
import { onClassicSessionStart as previewSessionStart, onSessionStart as previewStart, registerPreview } from './preview'

export const register: Register = on => {
  const tracker = newTracker()
  registerPreview(on)
  registerChecklist(on, tracker)
  registerBand(on)

  on('session.start', async ($, e, next) => {
    await previewStart($)
    await onSessionStart($, tracker)
    const started = await next(e)
    refreshCallboard($)
    return started
  })

  on('classic.SessionStart', async ($, e, next) => {
    await previewSessionStart($, e)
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

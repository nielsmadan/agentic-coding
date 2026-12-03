import { atom, update } from 'claude-code'
import type { Args, On } from 'claude-code'

import { promptPreview } from '../core/prompt-preview'
import type { Dollar } from './state'

const previewAtom = atom({ plugin: 'workbench', key: 'preview' } as const, '')

async function restorePreview($: Dollar): Promise<void> {
  const prompt = (await $.session.messages()).findLast(
    message => message.role === 'user' && !message.toolResults?.length && message.text.trim() !== '',
  )
  await update($, previewAtom, () => promptPreview(prompt?.text ?? ''))
}

export function registerPreview(on: On): void {
  on('session.append', { door: 'prompt' }, async ($, e, next) => {
    const result = await next(e)
    if (e.agentId !== undefined || (e.origin.kind !== 'composer' && e.origin.kind !== 'bridge')) return result
    const message = result.message
    if (message?.role !== 'user' || message.isMeta) return result
    const firstText = message.content.find(block => block.type === 'text' && typeof block.text === 'string')
    const preview = promptPreview(typeof firstText?.text === 'string' ? firstText.text : '')
    await update($, previewAtom, () => preview)
    return result
  })
}

export async function onSessionStart($: Dollar): Promise<void> {
  if ((await $.session.turns()) > 0) await restorePreview($)
}

export async function onClassicSessionStart($: Dollar, e: Args<'classic.SessionStart'>): Promise<void> {
  switch (e.source) {
    case 'clear':
      await update($, previewAtom, () => '')
      break
    case 'resume':
    case 'fork':
      await restorePreview($)
      break
  }
}

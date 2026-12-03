import { atom, update } from 'claude-code'

import { callboardLine, membershipCommand, parseMembership, projectOf } from '../core/callboard'
import { debug } from './state'
import type { Dollar } from './state'

const callboardAtom = atom({ plugin: 'workbench', key: 'callboard' } as const, '')

async function lookup($: Dollar): Promise<string> {
  const command = membershipCommand(await $.session.id())
  if (command === undefined) return ''
  const { exitCode, stdout, stderr } = await $.process.run(command, { timeoutMs: 5000 })
  if (exitCode !== 0) {
    debug($, `callboard lookup exited ${exitCode}: ${stderr.trim().slice(0, 200)}`)
    return ''
  }
  return callboardLine(parseMembership(stdout), projectOf(await $.session.root()))
}

export function refresh($: Dollar): void {
  void lookup($)
    .then(line => update($, callboardAtom, () => line))
    .catch(error => debug($, `callboard lookup failed: ${String(error)}`))
}

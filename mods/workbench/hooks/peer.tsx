import { atom, read, update } from 'claude-code'
import type { On } from 'claude-code'

import { messageCommand, parseMessage } from '../core/callboard'
import type { StoredMessage } from '../core/callboard'
import { isVerbatim, parsePeer, parseSummary, peerKey, peerParts, stalePeerKeys, summaryPrompt } from '../core/peer'
import type { Ring } from '../core/peer'
import { debug } from './state'
import type { Dollar } from './state'

const NO_PEERS: Readonly<Record<string, string | null>> = {}

const peersAtom = atom({ plugin: 'workbench', key: 'peers' } as const, NO_PEERS)

const KEPT_SUMMARIES = 500

async function remember($: Dollar, id: string, summary: string | null): Promise<void> {
  await update($, peersAtom, peers => ({ ...peers, [id]: summary }))
}

async function storedMessage($: Dollar, id: string): Promise<StoredMessage | undefined> {
  const command = messageCommand(id)
  if (command === undefined) return undefined
  const { exitCode, stdout, stderr } = await $.process.run(command, { timeoutMs: 5000 })
  if (exitCode === 0) return parseMessage(stdout)
  debug($, `callboard message lookup exited ${exitCode}: ${stderr.trim().slice(0, 200)}`)
  return undefined
}

async function summarise($: Dollar, ring: Ring): Promise<string | null> {
  const stored = await $.store.get(peerKey(ring.id))
  if (typeof stored === 'string') return stored
  const message = ring.body === undefined ? await storedMessage($, ring.id) : { body: ring.body, isFlagged: false }
  if (message === undefined || message.isFlagged) return null
  const reply = await $.model.complete({
    model: 'haiku',
    prompt: summaryPrompt(ring.sender, ring.place, message.body),
    maxTokens: 120,
    effort: 'low',
    timeoutMs: 20_000,
  })
  if (!reply.isAnswered) {
    debug($, `peer summary unanswered: ${reply.reason}`)
    return null
  }
  const summary = parseSummary(reply.text) ?? null
  if (summary !== null) await $.store.set(peerKey(ring.id), summary)
  return summary
}

export async function prunePeers($: Dollar): Promise<void> {
  await Promise.all(stalePeerKeys(await $.store.keys(), KEPT_SUMMARIES).map(key => $.store.delete(key)))
}

function request($: Dollar, requested: Set<string>, ring: Ring): void {
  if (requested.has(ring.id) || (ring.body !== undefined && isVerbatim(ring.body))) return
  requested.add(ring.id)
  void summarise($, ring)
    .catch(error => {
      debug($, `peer summary failed: ${String(error)}`)
      return null
    })
    .then(summary => remember($, ring.id, summary))
    .catch(error => debug($, `peer summary not recorded: ${String(error)}`))
}

export function registerPeer(on: On): void {
  const requested = new Set<string>()

  on('session.receive', async ($, e, next) => {
    if (e.origin.kind === 'peer' && e.agentId === undefined) {
      const row = parsePeer(e.text)
      if ('ring' in row) request($, requested, row.ring)
    }
    return next(e)
  })

  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    if (e.props.origin.kind !== 'peer' || e.props.isExpanded) return next(e)
    const row = parsePeer(e.props.text)
    const summary = 'ring' in row ? (await read($, peersAtom))[row.ring.id] : undefined
    if ('ring' in row && summary === undefined && e.props.onScreen !== null) request($, requested, row.ring)
    const { Box, Text } = $.ui.resolve(e)
    const { head, rest } = peerParts(row, summary)
    return (
      <Box paddingLeft={2}>
        <Text wrap="wrap">
          <Text color="cyan">{head}</Text>
          <Text dimColor>{rest}</Text>
        </Text>
      </Box>
    )
  })
}

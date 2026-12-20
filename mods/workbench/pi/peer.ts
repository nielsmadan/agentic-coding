import { messageCommand, parseMessage } from '../core/callboard'
import type { StoredMessage } from '../core/callboard'
import { isVerbatim, parsePeer, parseSummary, peerMarkdown, summaryPrompt } from '../core/peer'
import type { PeerRow, Ring } from '../core/peer'
import { MODELS } from './checklist'
import type { Signal } from './checklist'
import { askModel } from './model'
import type { ModelRegistry } from './model'
import type { PiEntry } from './transcript'

export type PeerEntry = { id: string; summary: string }

export type PeerContext<S> = {
  mode: string
  modelRegistry: ModelRegistry<S>
  sessionManager: { getBranch(): readonly PiEntry[] }
}

type Transform = (markdown: string, context: { messageType: string; messageId?: string }) => string

export type PeerPi<S> = {
  on(event: string, handler: (event: never, ctx: PeerContext<S>) => unknown): unknown
  exec(command: string, args: string[], options?: { timeout?: number }): Promise<{ stdout: string; stderr: string; code: number }>
  appendEntry(customType: string, data: PeerEntry): void
  registerMarkdownTransformer(transformer: Transform, options: { messageTypes: readonly 'user'[] }): void
}

export type PeerEvents = {
  session_start: object
  session_tree: object
  session_shutdown: object
  input: { text: string }
}

export type PeerDeps<S extends Signal> = {
  abortController(): { signal: S; abort(): void }
  deadline(signal: S, ms: number): S
  now(): number
  wait(ms: number): Promise<void>
  debug(text: string): void
}

export const PEER_ENTRY = 'workbench-peer'
const WAIT_MS = 8000
const LOOKUP_TIMEOUT_MS = 5000
const MAX_TOKENS = 120
const MODEL_TIMEOUT_MS = 20_000
const BELLHOP = /^\s*\[bellhop bh_[0-9a-f]+ from /

const peerRow = (text: string): PeerRow | undefined => {
  if (!BELLHOP.test(text)) return undefined
  const row = parsePeer(text)
  return 'text' in row ? undefined : row
}

const needsSummary = (ring: Ring): boolean => ring.body === undefined || !isVerbatim(ring.body)

const savedSummaries = (entries: readonly PiEntry[]): [string, string][] =>
  entries
    .filter(entry => entry.type === 'custom' && entry.customType === PEER_ENTRY)
    .map(entry => entry.data as Partial<PeerEntry> | undefined)
    .filter((data): data is PeerEntry => typeof data?.id === 'string' && typeof data.summary === 'string')
    .map(data => [data.id, data.summary])

export const createPeer =
  <S extends Signal>(deps: PeerDeps<S>) =>
  (pi: PeerPi<S>): void => {
    let ctx: PeerContext<S> | undefined
    let isActive = false
    let isDisposed = false
    const shutdown = deps.abortController()
    const summaries = new Map<string, string | null>()
    const pending = new Map<string, Promise<void>>()

    const on = <K extends keyof PeerEvents>(event: K, handler: (e: PeerEvents[K], c: PeerContext<S>) => unknown): void => {
      pi.on(event, handler as (e: never, c: PeerContext<S>) => unknown)
    }

    const restore = (branch: readonly PiEntry[]): void => {
      savedSummaries(branch).forEach(([id, summary]) => summaries.set(id, summary))
    }

    const storedMessage = async (id: string): Promise<StoredMessage | undefined> => {
      const command = messageCommand(id)
      if (command === undefined) return undefined
      const [bin = '', ...args] = command
      const { code, stdout, stderr } = await pi.exec(bin, args, { timeout: LOOKUP_TIMEOUT_MS })
      if (code === 0) return parseMessage(stdout)
      deps.debug(`callboard message lookup exited ${code}: ${stderr.trim().slice(0, 200)}`)
      return undefined
    }

    const summarise = async (context: PeerContext<S>, ring: Ring): Promise<string | null> => {
      const message = ring.body === undefined ? await storedMessage(ring.id) : { body: ring.body, isFlagged: false }
      if (message === undefined || message.isFlagged) return null
      const reply = await askModel(context.modelRegistry, summaryPrompt(ring.sender, ring.place, message.body), {
        models: MODELS,
        maxTokens: MAX_TOKENS,
        now: deps.now,
        signal: () => deps.deadline(shutdown.signal, MODEL_TIMEOUT_MS),
        isShutDown: () => shutdown.signal.aborted,
      })
      if (reply.kind === 'answered') return parseSummary(reply.text) ?? null
      deps.debug(`peer summary unanswered: ${reply.kind === 'failed' ? reply.reason : 'no model credentials'}`)
      return null
    }

    const record = (id: string, summary: string | null): void => {
      if (isDisposed) return
      summaries.set(id, summary)
      if (summary !== null) pi.appendEntry(PEER_ENTRY, { id, summary })
    }

    const request = (context: PeerContext<S>, ring: Ring): Promise<void> => {
      const known = pending.get(ring.id)
      if (known !== undefined) return known
      const job = summarise(context, ring)
        .catch(error => {
          deps.debug(`peer summary failed: ${String(error)}`)
          return null
        })
        .then(summary => record(ring.id, summary))
        .catch(error => deps.debug(`peer summary not recorded: ${String(error)}`))
        .finally(() => pending.delete(ring.id))
      pending.set(ring.id, job)
      return job
    }

    pi.registerMarkdownTransformer(
      (markdown, { messageId }) => {
        const row = peerRow(markdown)
        if (row === undefined) return markdown
        if (!('ring' in row)) return peerMarkdown(row, null)
        const { ring } = row
        // A live row the input hook missed still gets its summary; a restored one keeps what was saved.
        if (messageId === undefined && ctx !== undefined && isActive && needsSummary(ring) && !summaries.has(ring.id)) {
          void request(ctx, ring)
        }
        return peerMarkdown(row, summaries.has(ring.id) ? summaries.get(ring.id) : pending.has(ring.id) ? undefined : null)
      },
      { messageTypes: ['user'] },
    )

    on('session_start', (e, c) => {
      ctx = c
      isActive = c.mode === 'tui'
      if (isActive) restore(c.sessionManager.getBranch())
    })

    on('session_tree', (e, c) => {
      ctx = c
      if (isActive) restore(c.sessionManager.getBranch())
    })

    on('session_shutdown', () => {
      isDisposed = true
      shutdown.abort()
    })

    // Pi draws a message once, so the summary has to be ready before the ring is added.
    on('input', async (e, c) => {
      if (!isActive || isDisposed) return
      const row = peerRow(e.text)
      if (row === undefined || !('ring' in row) || !needsSummary(row.ring) || summaries.has(row.ring.id)) return
      await Promise.race([request(c, row.ring), deps.wait(WAIT_MS)])
    })
  }

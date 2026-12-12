export type Membership = { handle: string; channels: readonly string[] }

type Row = { handle?: unknown; channel?: unknown }

const ROUTE = /^[A-Za-z0-9-]{1,128}$/u

// Reads callboard's store directly: its CLI names a session's handle but not its groups.
const STORE = 'file:${XDG_DATA_HOME:-$HOME/.local/share}/callboard/callboard.sqlite?mode=rw'

export const membershipQuery = (route: string): string | undefined =>
  ROUTE.test(route)
    ? `SELECT p.handle AS handle, c.name AS channel
FROM participants p
LEFT JOIN members m ON m.handle = p.handle
  AND m.conversation_id IN (SELECT id FROM conversations WHERE kind = 'group')
LEFT JOIN conversations c ON c.id = m.conversation_id
WHERE p.route = '${route}'
ORDER BY p.created_at DESC, m.joined_at DESC;`
    : undefined

const storeQuery = (query: string): readonly string[] => {
  const script = `exec sqlite3 -json -cmd '.timeout 2000' -cmd 'PRAGMA query_only = ON' "${STORE}" "$1"`
  return ['sh', '-c', script, 'sh', query]
}

export const membershipCommand = (route: string): readonly string[] | undefined => {
  const query = membershipQuery(route)
  return query === undefined ? undefined : storeQuery(query)
}

const MESSAGE_ID = /^cb_[0-9a-f]{1,64}$/u

export const messageCommand = (id: string): readonly string[] | undefined =>
  MESSAGE_ID.test(id) ? storeQuery(`SELECT body, flagged FROM messages WHERE id = '${id}';`) : undefined

export type StoredMessage = { body: string; isFlagged: boolean }

export const parseMessage = (stdout: string): StoredMessage | undefined => {
  if (stdout.trim() === '') return undefined
  const rows: unknown = JSON.parse(stdout)
  const row: unknown = Array.isArray(rows) ? rows[0] : undefined
  if (typeof row !== 'object' || row === null) return undefined
  const { body, flagged } = row as { body?: unknown; flagged?: unknown }
  return typeof body === 'string' ? { body, isFlagged: flagged !== 0 } : undefined
}

export const parseMembership = (stdout: string): Membership | null => {
  if (stdout.trim() === '') return null
  const rows: unknown = JSON.parse(stdout)
  if (!Array.isArray(rows)) return null
  const typed = rows.filter((row): row is Row => typeof row === 'object' && row !== null)
  const handle = typed.map(row => row.handle).find(value => typeof value === 'string')
  if (handle === undefined) return null
  const channels = typed
    .filter(row => row.handle === handle && typeof row.channel === 'string')
    .map(row => row.channel as string)
  return { handle, channels: [...new Set(channels)] }
}

export const projectOf = (root: string): string => {
  const inWorkspace = /\/wrksp\/([^/]+)/u.exec(root)?.[1]
  return (inWorkspace ?? root.replace(/\/+$/u, '').split('/').pop() ?? '').toLowerCase()
}

export const callboardLine = (membership: Membership | null, project: string): string => {
  if (membership === null) return ''
  const { handle, channels } = membership
  const lead = channels.find(channel => channel === project) ?? channels[0]
  if (lead === undefined) return `handle: ${handle}`
  const more = channels.length - 1
  return `channel: ${lead}${more > 0 ? ` (+${more} more)` : ''}, handle: ${handle}`
}

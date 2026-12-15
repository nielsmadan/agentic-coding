import type { DevCheck, DevDrift, DevRun, DevRuns, DevState, DevTopic } from '../types'

export type { DevState } from '../types'

export type DigestToolUse = { tool: string; input: Readonly<Record<string, unknown>> }

export type DigestMessage = { role: 'user' | 'assistant'; text: string; toolUses: readonly DigestToolUse[] }

export const CHECKS: readonly DevCheck[] = ['code-review', 'fixes-made', 'qa', 'qa-tour']

const CHECK_LABELS: Record<DevCheck, string> = { 'code-review': 'cr', 'fixes-made': 'fm', qa: 'qa', 'qa-tour': 'qt' }

export const TALLY: DevCheck = 'fixes-made'

export const NO_RUNS: DevRuns = {}

export const NO_DRIFT: DevDrift = {}

export type CheckItem = {
  check: DevCheck
  label: string
  mark: '✓' | '✗'
  color: 'success' | 'warning' | 'error'
  drift: string
}

const checkItem = (check: DevCheck, run: DevRun | undefined, drift: number | null | undefined): CheckItem => {
  const label = CHECK_LABELS[check]
  if (run === undefined) return { check, label, mark: '✗', color: 'error', drift: '' }
  if (drift === null) return { check, label, mark: '✓', color: 'warning', drift: '?' }
  if (drift === undefined || drift === 0) return { check, label, mark: '✓', color: 'success', drift: '' }
  return { check, label, mark: '✓', color: 'warning', drift: `+${drift}` }
}

const tallyItem = (runs: DevRuns, drift: number | null | undefined): CheckItem => {
  const tally = runs[TALLY]
  const review = runs['code-review']
  const isCurrent = tally !== undefined && (review === undefined || review.at <= tally.at)
  if (!isCurrent || (tally.open ?? 0) === 0) return checkItem(TALLY, isCurrent ? tally : undefined, drift)
  return { check: TALLY, label: CHECK_LABELS[TALLY], mark: '✗', color: 'error', drift: `${tally.open} open` }
}

export const checkItems = (runs: DevRuns, drift: DevDrift): CheckItem[] =>
  CHECKS.map(check => (check === TALLY ? tallyItem(runs, drift[check]) : checkItem(check, runs[check], drift[check])))

export const itemText = ({ mark, label, drift }: CheckItem): string => `${mark} ${label}${drift === '' ? '' : ` ${drift}`}`

const NEW_WORK_SKILLS = new Set([
  'chipshot',
  'longshot',
  'approaches',
  'brainstorming',
  'writing-plans',
  'blind-spots',
  'review-plan',
  'ideation',
])

export const bareName = (skill: string): string => skill.slice(skill.lastIndexOf(':') + 1)

export type SkillEffect = { check: DevCheck | undefined; isDirtying: boolean }

export const skillEffect = (skill: string): SkillEffect => {
  const bare = bareName(skill)
  const check = CHECKS.find(name => name === bare && name !== TALLY)
  return { check, isDirtying: check !== undefined || NEW_WORK_SKILLS.has(bare) }
}

export const openRun = (runs: DevRuns, check: DevCheck, at: number, open?: number): DevRuns => ({
  ...runs,
  [check]: open === undefined ? { at } : { at, open },
})

export type Tally = { open: number; fixed: number; declined: number }

const COUNT = { type: 'integer', minimum: 0 }

export const TALLY_TOOL = {
  description:
    'Records how the findings of the latest code-review run stand, for the checklist above the prompt. Call it once the fixes are applied or the user chose not to fix, and again after each re-review. Count every finding in Must Fix, Should Fix and Nice to Have: fixed, declined (the user chose not to fix it, it was declined with a reason, or no chosen fix option covered it), and open (still to be fixed, including any awaiting the user). A review with no findings reports zeros.',
  inputSchema: {
    type: 'object',
    properties: { open: COUNT, fixed: COUNT, declined: COUNT },
    required: ['open', 'fixed', 'declined'],
    additionalProperties: false,
  },
} as const

const isCount = (value: unknown): value is number => typeof value === 'number' && Number.isInteger(value) && value >= 0

export const asTally = (input: Readonly<Record<string, unknown>>): Tally | undefined => {
  const { open, fixed, declined } = input
  return isCount(open) && isCount(fixed) && isCount(declined) ? { open, fixed, declined } : undefined
}

export const tallyText = ({ open, fixed, declined }: Tally): string =>
  `Recorded: ${fixed} fixed, ${declined} declined, ${open} open.`

export const hasOpenRun = (runs: DevRuns): boolean => CHECKS.some(check => runs[check] !== undefined && runs[check].tree === undefined)

export const closeRuns = (runs: DevRuns, tree: string | null): DevRuns =>
  Object.fromEntries(
    CHECKS.flatMap(check => {
      const run = runs[check]
      if (run === undefined) return []
      return [[check, run.tree === undefined ? { ...run, tree } : run]]
    }),
  )

export const sameRuns = (a: DevRuns, b: DevRuns): boolean => JSON.stringify(a) === JSON.stringify(b)

export const sameDrift = (a: DevDrift, b: DevDrift): boolean => CHECKS.every(check => a[check] === b[check])

export const snapshotTrees = (runs: DevRuns): string[] => [
  ...new Set(CHECKS.map(check => runs[check]?.tree).filter((tree): tree is string => typeof tree === 'string')),
]

const TREE = /^[0-9a-f]{40,64}$/

const asRun = (value: unknown): DevRun | undefined => {
  if (typeof value !== 'object' || value === null) return undefined
  const { at, tree, open } = value as Record<string, unknown>
  if (typeof at !== 'number' || (open !== undefined && !isCount(open))) return undefined
  const counted = open === undefined ? {} : { open }
  if (tree === undefined) return { at, ...counted }
  if (tree === null || (typeof tree === 'string' && TREE.test(tree))) return { at, tree, ...counted }
  return undefined
}

export const asRuns = (value: unknown): DevRuns | undefined => {
  if (typeof value !== 'object' || value === null) return undefined
  const fields = value as Record<string, unknown>
  return Object.fromEntries(
    CHECKS.flatMap(check => {
      const run = asRun(fields[check])
      return run === undefined ? [] : [[check, run]]
    }),
  )
}

const SNAPSHOT_SCRIPT = `set -e
cd "$(git rev-parse --show-toplevel)"
real="$(git rev-parse --absolute-git-dir)/index"
index="$(mktemp "\${TMPDIR:-/tmp}/workbench-index.XXXXXX")"
trap 'rm -f "$index"' EXIT
if [ -f "$real" ]; then cp "$real" "$index"; else rm -f "$index"; fi
export GIT_INDEX_FILE="$index"
git add -A
now="$(git write-tree)"
echo "$now"
for tree in "$@"; do
  printf '%s\\t%s\\n' "$tree" "$(git diff --no-ext-diff --no-renames --shortstat "$tree" "$now" 2>/dev/null || echo '?')"
done`

export const SNAPSHOT_TIMEOUT_MS = 10_000

export const snapshotArgv = (trees: readonly string[]): readonly string[] => ['sh', '-c', SNAPSHOT_SCRIPT, 'sh', ...trees]

export type Snapshot = { tree: string; drift: ReadonlyMap<string, number | null> }

const statCount = (line: string, noun: RegExp): number => Number(new RegExp(`(\\d+) ${noun.source}`).exec(line)?.[1] ?? 0)

export const changedLines = (shortstat: string): number | null => {
  const line = shortstat.trim()
  if (line === '?') return null
  if (line === '') return 0
  const lines = statCount(line, /insertions?/) + statCount(line, /deletions?/)
  return lines > 0 ? lines : statCount(line, /files? changed/)
}

export const parseSnapshot = (stdout: string): Snapshot | undefined => {
  const [head, ...rest] = stdout.split('\n')
  const tree = head?.trim() ?? ''
  if (!TREE.test(tree)) return undefined
  const drift = new Map(
    rest.flatMap(row => {
      const tab = row.indexOf('\t')
      return tab === -1 ? [] : [[row.slice(0, tab), changedLines(row.slice(tab + 1))] as const]
    }),
  )
  return { tree, drift }
}

export const driftOf = (runs: DevRuns, snapshot: Snapshot | undefined): DevDrift =>
  Object.fromEntries(
    CHECKS.flatMap(check => {
      const tree = runs[check]?.tree
      if (typeof tree !== 'string' || snapshot === undefined) return []
      return [[check, tree === snapshot.tree ? 0 : (snapshot.drift.get(tree) ?? null)]]
    }),
  )

const GIT_COMMIT = /\bgit\b(?:\s+-C\s+\S+)?\s+commit\b/

export const isGitCommit = (command: string): boolean => GIT_COMMIT.test(command)

const CHECK_RUN =
  /\b(pytest|jest|vitest|mocha|rspec|unittest|cargo test|go test|flutter test|dart test|swift test|xcodebuild test|eslint|ruff|mypy|pyright|tsc|biome|shellcheck|golangci-lint|swiftlint|dart analyze|flutter analyze)\b|\b(npm|yarn|pnpm|bun|make|just|claude plugin)\b.*\b(test|lint|check|typecheck|analyze|validate)\b/

export const isCheckRun = (command: string): boolean => CHECK_RUN.test(command)

export const isCheckpoint = (command: string): boolean => isGitCommit(command) || isCheckRun(command)

export const IDLE_MS = 30_000
export const MODEL_TIMEOUT_MS = 20_000
export const MAX_TOKENS = 60

const RUNS_PREFIX = 'runs:'

export const runsKey = (sessionId: string): string => `${RUNS_PREFIX}${sessionId}`

const TOPIC_PREFIX = 'topic:'

export const topicKey = (sessionId: string): string => `${TOPIC_PREFIX}${sessionId}`

const LEGACY_PREFIXES = ['session:', 'note:']

export const legacyKeys = (keys: readonly string[]): string[] =>
  keys.filter(key => LEGACY_PREFIXES.some(prefix => key.startsWith(prefix)))

const sessionOfKey = (key: string): string | undefined =>
  [RUNS_PREFIX, TOPIC_PREFIX].filter(prefix => key.startsWith(prefix)).map(prefix => key.slice(prefix.length))[0]

export const staleKeys = (keys: readonly string[], kept: number, currentSessionId: string): string[] => {
  const owned = keys.flatMap(key => {
    const sessionId = sessionOfKey(key)
    return sessionId === undefined ? [] : [{ key, sessionId }]
  })
  const lastPosition = new Map(owned.map(({ sessionId }, index) => [sessionId, index]))
  const dropped = new Set(
    [...lastPosition.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(kept)
      .map(([sessionId]) => sessionId)
      .filter(sessionId => sessionId !== currentSessionId),
  )
  return owned.filter(({ sessionId }) => dropped.has(sessionId)).map(({ key }) => key)
}

export const asTopic = (value: unknown): DevTopic | undefined => {
  if (typeof value !== 'object' || value === null) return undefined
  const { name, at, titled } = value as Record<string, unknown>
  if (typeof name !== 'string' || typeof at !== 'number') return undefined
  return typeof titled === 'string' ? { name, at, titled } : { name, at }
}

export const retitle = (topic: DevTopic | null | undefined, title: string | undefined): string | undefined => {
  if (topic == null || topic.name === title) return undefined
  return title === undefined || title === '' || title === topic.titled ? topic.name : undefined
}

export const verdictTopic = (text: string, topic: DevTopic | null, at: number): DevTopic | null | undefined => {
  const name = parseFeature(text)
  if (name === undefined) return undefined
  if (name === null) return null
  if (topic?.name === name) return topic
  return { ...topic, name, at }
}

const featureGuide = (topic: DevTopic | null): string => {
  const keep =
    topic === null
      ? ''
      : ` It is currently named "${topic.name}". If that still names the same work as specifically as asked here, repeat it exactly; otherwise give the new name.`
  return `Feature: the feature, bug or task the session as a whole is working on, as a noun phrase of at most 35 characters, specific enough to tell it apart from other work in the same repository, such as "CSV export with column picker", "login redirect loop on Safari" or "Q3 invoice reconciliation"; not the current step. Name any task, including writing, research or planning that is not software work. Answer none only when the session has not started on any task yet.${keep}`
}

const ANSWER_FORMAT = `Answer with exactly one line and nothing else:
FEATURE: <name|none>`

export const forkPrompt = (
  topic: DevTopic | null,
  answer: string,
): string => `[workbench] A status display is asking a side question. Do not continue the work and do not call tools; just answer.

Which feature, bug or task is this session working on?

${featureGuide(topic)}

Your final reply this turn ended with: """${answer.slice(-1200) || '(no text)'}"""

${ANSWER_FORMAT}`

const oneLine = (text: string, max: number): string => text.replace(/\s+/g, ' ').trim().slice(0, max)

const SECRET_PREFIX = /\b(sk-|ghp_|gho_|ghs_|github_pat_|xox[abpr]-|AKIA)[\w-]+/g
const SECRET_FIELD = /\b((?:[\w-]*(?:token|key|secret|password|passwd)|bearer)["']?(?:\s*[=:]\s*|\s+)["']?)[^\s"']+/gi

export const redact = (command: string): string =>
  command.replace(SECRET_PREFIX, '$1***').replace(SECRET_FIELD, '$1***')

const EDIT_TOOLS = new Set(['Edit', 'MultiEdit', 'Write', 'NotebookEdit'])

const PATH_MAX = 80

const HOME_DIR = /^\/(?:Users|home)\/[^/]+(?=\/|$)/

const shortPath = (path: string): string => {
  const short = oneLine(path.replace(HOME_DIR, '~'), Infinity)
  return short.length > PATH_MAX ? `…${short.slice(1 - PATH_MAX)}` : short
}

const editedPath = (input: Readonly<Record<string, unknown>>): string | undefined =>
  [input.file_path, input.notebook_path, input.path].find((path): path is string => typeof path === 'string')

const describeUse = (use: DigestToolUse): string => {
  const { skill, command } = use.input
  if (use.tool === 'Skill' && typeof skill === 'string') return `Skill(${skill})`
  if (use.tool === 'Bash' && typeof command === 'string') return `Bash(${oneLine(redact(command), 60)})`
  const path = EDIT_TOOLS.has(use.tool) ? editedPath(use.input) : undefined
  return path === undefined ? use.tool : `${use.tool}(${shortPath(path)})`
}

const TOOLS_PER_ROW = 12

const describeUses = (uses: readonly DigestToolUse[]): string => {
  if (uses.length === 0) return ''
  const shown = uses.slice(-TOOLS_PER_ROW).map(describeUse)
  const skipped = uses.length - shown.length
  return ` [${skipped > 0 ? `+${skipped} more, ` : ''}${shown.join(', ')}]`
}

export const digest = (messages: readonly DigestMessage[], rows = 40): string => {
  const kept = messages.filter(message => message.text.trim() !== '' || message.toolUses.length > 0).slice(-rows)
  return kept
    .map((message, index) => {
      const text = oneLine(message.text, index === kept.length - 1 ? 1500 : 300)
      return `${message.role}: ${text}${describeUses(message.toolUses)}`
    })
    .join('\n')
}

export const digestPrompt = (
  topic: DevTopic | null,
  rows: string,
): string => `You track an agent session: which feature, bug or task it is working on. Below are the last messages of its transcript, oldest first; tool calls are in square brackets.

${featureGuide(topic)}

<transcript>
${rows}
</transcript>

${ANSWER_FORMAT}`

const answerLine = (text: string, label: string): string | undefined =>
  [...text.matchAll(new RegExp(`^[\\s>*_#-]*${label}[*_]*:[*_]*[ \\t]*(.*)$`, 'gim'))].at(-1)?.[1]

export const parseFeature = (text: string): string | null | undefined => {
  const named = answerLine(text, 'FEATURE')
    ?.trim()
    .replace(/^["'`*]+|["'`.*]+$/g, '')
    .trim()
  if (named === undefined || named === '') return undefined
  return named.toLowerCase() === 'none' ? null : named.slice(0, 40)
}

export const asState = (runs: unknown, topic: unknown): DevState => ({
  runs: asRuns(runs) ?? NO_RUNS,
  topic: asTopic(topic) ?? null,
})

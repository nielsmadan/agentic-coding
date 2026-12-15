import { describe, expect, test } from 'claude-code/testing'

import {
  asRuns,
  changedLines,
  checkItems,
  closeRuns,
  digest,
  digestPrompt,
  driftOf,
  forkPrompt,
  hasOpenRun,
  isCheckRun,
  isGitCommit,
  itemText,
  legacyKeys,
  NO_DRIFT,
  NO_RUNS,
  openRun,
  parseFeature,
  parseSnapshot,
  redact,
  retitle,
  skillEffect,
  snapshotArgv,
  snapshotTrees,
  staleKeys,
  verdictTopic,
} from '../core/checklist'

const A = 'a'.repeat(40)
const B = 'b'.repeat(40)
const C = 'c'.repeat(40)

describe('skillEffect', () => {
  test('the three checklist skills set their own check and dirty the turn, under a plugin prefix too', () => {
    expect(skillEffect('code-review')).toEqual({ check: 'code-review', isDirtying: true })
    expect(skillEffect('qa')).toEqual({ check: 'qa', isDirtying: true })
    expect(skillEffect('qa-tour')).toEqual({ check: 'qa-tour', isDirtying: true })
    expect(skillEffect('local:qa')).toEqual({ check: 'qa', isDirtying: true })
  })

  test('planning skills dirty the turn without a check, under a plugin prefix too', () => {
    expect(skillEffect('chipshot')).toEqual({ check: undefined, isDirtying: true })
    expect(skillEffect('superpowers:brainstorming')).toEqual({ check: undefined, isDirtying: true })
  })

  test('other skills, review and test ones included, do neither', () => {
    expect(skillEffect('review-correctness')).toEqual({ check: undefined, isDirtying: false })
    expect(skillEffect('test')).toEqual({ check: undefined, isDirtying: false })
    expect(skillEffect('commit')).toEqual({ check: undefined, isDirtying: false })
  })
})

describe('checkItems', () => {
  test('a check that never ran is crossed in red', () => {
    expect(checkItems(NO_RUNS, NO_DRIFT).map(itemText)).toEqual(['✗ cr', '✗ fm', '✗ qa', '✗ qt'])
    expect(checkItems(NO_RUNS, NO_DRIFT).map(item => item.color)).toEqual(['error', 'error', 'error', 'error'])
  })

  test('a run with nothing changed since, or still running, is ticked in green', () => {
    const items = checkItems({ 'code-review': { at: 1, tree: A }, qa: { at: 2 } }, { 'code-review': 0 })
    expect(items.map(itemText)).toEqual(['✓ cr', '✗ fm', '✓ qa', '✗ qt'])
    expect(items.map(item => item.color)).toEqual(['success', 'error', 'success', 'error'])
  })

  test('changes since a run show how many lines, in yellow', () => {
    const [review] = checkItems({ 'code-review': { at: 1, tree: A } }, { 'code-review': 38 })
    expect(review).toEqual({ check: 'code-review', label: 'cr', mark: '✓', color: 'warning', drift: '+38' })
    expect(itemText(review!)).toBe('✓ cr +38')
  })

  test('a run whose snapshot can no longer be compared shows a question mark', () => {
    expect(checkItems({ qa: { at: 1, tree: A } }, { qa: null }).map(itemText)).toEqual(['✗ cr', '✗ fm', '✓ qa ?', '✗ qt'])
  })
})

describe('runs', () => {
  test('opening a run replaces that check and leaves it open', () => {
    const runs = openRun({ qa: { at: 1, tree: A } }, 'qa', 5)
    expect(runs).toEqual({ qa: { at: 5 } })
    expect(hasOpenRun(runs)).toBe(true)
  })

  test('closing gives every open run the snapshot and keeps closed ones', () => {
    const runs = { 'code-review': { at: 1, tree: A }, qa: { at: 2 } }
    expect(closeRuns(runs, B)).toEqual({ 'code-review': { at: 1, tree: A }, qa: { at: 2, tree: B } })
    expect(closeRuns(runs, null)).toEqual({ 'code-review': { at: 1, tree: A }, qa: { at: 2, tree: null } })
    expect(hasOpenRun(closeRuns(runs, B))).toBe(false)
  })

  test('each snapshot tree is compared once', () => {
    expect(snapshotTrees({ 'code-review': { at: 1, tree: A }, qa: { at: 2, tree: A }, 'qa-tour': { at: 3, tree: null } })).toEqual([A])
    expect(snapshotTrees({ qa: { at: 2 } })).toEqual([])
  })

  test('stored runs keep only known checks with a valid time, tree and open count', () => {
    expect(
      asRuns({
        qa: { at: 1, tree: A },
        'qa-tour': { at: 2 },
        'code-review': { at: 3, tree: null },
        'fixes-made': { at: 4, tree: A, open: 2 },
        'fixes-applied': { at: 5 },
      }),
    ).toEqual({ qa: { at: 1, tree: A }, 'qa-tour': { at: 2 }, 'code-review': { at: 3, tree: null }, 'fixes-made': { at: 4, tree: A, open: 2 } })
    expect(
      asRuns({ qa: { at: '1', tree: A }, 'qa-tour': { at: 2, tree: 'HEAD; rm -rf /' }, 'fixes-made': { at: 4, open: -1 } }),
    ).toEqual({})
    expect(asRuns('qa')).toBeUndefined()
  })
})

describe('snapshot', () => {
  test('the script gets the trees to compare as its arguments', () => {
    expect(snapshotArgv([A, B]).slice(0, 2)).toEqual(['sh', '-c'])
    expect(snapshotArgv([A, B]).slice(3)).toEqual(['sh', A, B])
  })

  test('changed lines add insertions and deletions, or count files when only binaries changed', () => {
    expect(changedLines(' 2 files changed, 3 insertions(+), 1 deletion(-)')).toBe(4)
    expect(changedLines(' 1 file changed, 1 insertion(+)')).toBe(1)
    expect(changedLines(' 1 file changed, 7 deletions(-)')).toBe(7)
    expect(changedLines(' 2 files changed')).toBe(2)
    expect(changedLines('')).toBe(0)
    expect(changedLines('?')).toBeNull()
  })

  test('the output names the current tree and the drift of each compared one', () => {
    const snapshot = parseSnapshot(`${C}\n${A}\t 1 file changed, 5 insertions(+)\n${B}\t\n`)
    expect(snapshot?.tree).toBe(C)
    expect([...(snapshot?.drift ?? [])]).toEqual([
      [A, 5],
      [B, 0],
    ])
  })

  test('output without a tree is no snapshot', () => {
    expect(parseSnapshot('fatal: not a git repository\n')).toBeUndefined()
    expect(parseSnapshot('')).toBeUndefined()
  })

  test('drift is read per check, zero for the current tree and unknown for a tree that could not be compared', () => {
    const snapshot = { tree: C, drift: new Map([[A, 12]]) }
    const runs = { 'code-review': { at: 1, tree: A }, qa: { at: 2, tree: C }, 'qa-tour': { at: 3, tree: B } }
    expect(driftOf(runs, snapshot)).toEqual({ 'code-review': 12, qa: 0, 'qa-tour': null })
  })

  test('runs without a tree and a failed snapshot have no drift', () => {
    expect(driftOf({ qa: { at: 1, tree: null }, 'qa-tour': { at: 2 } }, { tree: C, drift: new Map() })).toEqual({})
    expect(driftOf({ qa: { at: 1, tree: A } }, undefined)).toEqual({})
  })
})

describe('parseFeature', () => {
  test('reads the feature line without quotes or markdown', () => {
    expect(parseFeature('FEATURE: "dev-phase mod".')).toBe('dev-phase mod')
    expect(parseFeature('**FEATURE:** csv export')).toBe('csv export')
    expect(parseFeature('FEATURE: none')).toBeNull()
    expect(parseFeature('I think it is the csv export.')).toBeUndefined()
  })
})

describe('verdictTopic', () => {
  const topic = { name: 'csv export', at: 1, titled: 'csv export' }

  test('an unchanged name keeps the topic as it was', () => {
    expect(verdictTopic('FEATURE: csv export', topic, 9)).toBe(topic)
  })

  test('a new name is stamped with the time it was named and keeps the title the mod gave', () => {
    expect(verdictTopic('FEATURE: login bug', topic, 9)).toEqual({ name: 'login bug', at: 9, titled: 'csv export' })
    expect(verdictTopic('FEATURE: login bug', null, 9)).toEqual({ name: 'login bug', at: 9 })
  })

  test('none clears the topic and an answer without the line is unparseable', () => {
    expect(verdictTopic('FEATURE: none', topic, 9)).toBeNull()
    expect(verdictTopic('We are on the csv export.', topic, 9)).toBeUndefined()
  })
})

describe('retitle', () => {
  test('titles an untitled session or one still carrying the mod title', () => {
    expect(retitle({ name: 'login bug', at: 1 }, undefined)).toBe('login bug')
    expect(retitle({ name: 'login bug', at: 1, titled: 'old mod' }, 'old mod')).toBe('login bug')
  })

  test('leaves a title the user chose', () => {
    expect(retitle({ name: 'login bug', at: 1, titled: 'old mod' }, 'my title')).toBeUndefined()
  })
})

describe('prompts', () => {
  test('the fork is told the current feature name so it keeps it', () => {
    expect(forkPrompt({ name: 'dev-phase mod', at: 1 }, 'Done.')).toContain('currently named "dev-phase mod"')
  })

  test('both prompts ask for a name for work that is not software, as one line', () => {
    expect(forkPrompt(null, 'Done.')).toContain('including writing, research or planning')
    expect(forkPrompt(null, 'Done.')).toContain('Answer with exactly one line and nothing else:\nFEATURE: <name|none>')
    expect(digestPrompt(null, 'user: hi')).toContain('Answer none only when the session has not started on any task yet.')
    expect(digestPrompt(null, 'user: hi')).toContain('<transcript>\nuser: hi\n</transcript>')
  })
})

test('command detectors recognise commits and check runs', () => {
  expect(isGitCommit('git -C /w commit -m "x"')).toBe(true)
  expect(isCheckRun('uv run pytest -q')).toBe(true)
  expect(isCheckRun('pnpm run typecheck')).toBe(true)
})

test('digest lists rows with their tool calls', () => {
  const rows = digest([
    { role: 'user', text: 'commit it', toolUses: [] },
    {
      role: 'assistant',
      text: 'Committing.',
      toolUses: [{ tool: 'Bash', input: { command: 'git commit -m "feat: x"' } }],
    },
  ])
  expect(rows).toBe('user: commit it\nassistant: Committing. [Bash(git commit -m "feat: x")]')
})

test('digest names the file an edit changed', () => {
  const rows = digest([
    {
      role: 'assistant',
      text: 'Fixed.',
      toolUses: [
        { tool: 'Edit', input: { file_path: '/w/src/a.ts', old_string: 'a', new_string: 'b' } },
        { tool: 'Write', input: { path: '/home/me/w/README.md', content: 'x' } },
        { tool: 'Read', input: { file_path: '/w/src/b.ts' } },
      ],
    },
  ])
  expect(rows).toBe('assistant: Fixed. [Edit(/w/src/a.ts), Write(~/w/README.md), Read]')
})

test('digest keeps the end of a long edited path, where the file name is', () => {
  const path = `/Users/me/${'deep/'.repeat(20)}InvoiceExportDialog.tsx`
  const row = digest([{ role: 'assistant', text: 'Fixed.', toolUses: [{ tool: 'Edit', input: { file_path: path } }] }])
  const shown = /Edit\((.*)\)/.exec(row)?.[1] ?? ''
  expect(shown).toHaveLength(80)
  expect(shown.startsWith('…')).toBe(true)
  expect(shown.endsWith('deep/InvoiceExportDialog.tsx')).toBe(true)
})

test('digest masks secrets in shell commands', () => {
  expect(redact('export OPENROUTER_API_KEY=sk-or-v1-abc123')).toBe('export OPENROUTER_API_KEY=***')
  expect(redact('curl -H "Authorization: Bearer ghp_abc123" x')).toBe('curl -H "Authorization: Bearer ***" x')
  expect(redact('gh auth login --with-token ghp_abc123')).toBe('gh auth login --with-token ***')
  expect(redact('mysql --password hunter2 db')).toBe('mysql --password *** db')
})

test('digest lists only the last tool calls of a busy row', () => {
  const toolUses = Array.from({ length: 15 }, (_, index) => ({ tool: `T${index}`, input: {} }))
  expect(digest([{ role: 'assistant', text: 'Busy.', toolUses }])).toBe(
    'assistant: Busy. [+3 more, T3, T4, T5, T6, T7, T8, T9, T10, T11, T12, T13, T14]',
  )
})

test('digest keeps the last message long enough to hold its hand-off', () => {
  const long = `${'x'.repeat(1000)} try it yourself`
  const rows = digest([
    { role: 'assistant', text: long, toolUses: [] },
    { role: 'assistant', text: long, toolUses: [] },
  ])
  expect(rows.split('\n')).toEqual([`assistant: ${'x'.repeat(300)}`, `assistant: ${long}`])
})

describe('store keys', () => {
  const keys = ['runs:a', 'topic:a', 'runs:b', 'runs:c', 'topic:b', 'runs:d']

  test('drops every key of the least recently written sessions', () => {
    expect(staleKeys(keys, 2, 'x')).toEqual(['runs:a', 'topic:a', 'runs:c'])
  })

  test('keeps the current session past the limit', () => {
    expect(staleKeys(keys, 2, 'a')).toEqual(['runs:c'])
  })

  test('keys from the old checklist are legacy', () => {
    expect(legacyKeys(['session:a', 'note:a', 'runs:a', 'topic:a'])).toEqual(['session:a', 'note:a'])
  })
})

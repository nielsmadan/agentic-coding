import { expect, test } from 'claude-code/testing'

import { NO_DRIFT, NO_RUNS } from '../core/checklist'
import { bandLine } from '../pi/band'
import type { BandTheme } from '../pi/band'

const theme: BandTheme = { fg: (color, text) => `<${color}>${text}` }

const TREE = 'a'.repeat(40)

test('a fresh session shows every check crossed on one line', () => {
  expect(bandLine(theme, NO_RUNS, NO_DRIFT)).toBe('<error>✗ cr  <error>✗ fm  <error>✗ qa  <error>✗ qt')
})

test('a check run with nothing changed since is a green tick', () => {
  expect(bandLine(theme, { qa: { at: 1, tree: TREE } }, { qa: 0 })).toBe('<error>✗ cr  <error>✗ fm  <success>✓ qa  <error>✗ qt')
})

test('a check still running is a green tick', () => {
  expect(bandLine(theme, { qa: { at: 1 } }, NO_DRIFT)).toBe('<error>✗ cr  <error>✗ fm  <success>✓ qa  <error>✗ qt')
})

test('lines changed since a check ran colour its tick and count as warnings', () => {
  expect(bandLine(theme, { 'code-review': { at: 1, tree: TREE } }, { 'code-review': 38 })).toBe(
    '<warning>✓ cr <warning>+38  <error>✗ fm  <error>✗ qa  <error>✗ qt',
  )
})

test('a check whose snapshot cannot be compared shows a question mark', () => {
  expect(bandLine(theme, { 'qa-tour': { at: 1, tree: TREE } }, { 'qa-tour': null })).toBe(
    '<error>✗ cr  <error>✗ fm  <error>✗ qa  <warning>✓ qt <warning>?',
  )
})

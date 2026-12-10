import type { DevDrift, DevRuns } from '../types'
import { checkItems } from '../core/checklist'
import type { CheckItem } from '../core/checklist'

export type PiColor = CheckItem['color'] | 'dim'

export type BandTheme = {
  fg(color: PiColor, text: string): string
}

export const bandLine = (theme: BandTheme, runs: DevRuns, drift: DevDrift): string =>
  checkItems(runs, drift)
    .map(({ label, mark, color, drift: changed }) => `${theme.fg(color, mark)} ${label}${changed === '' ? '' : ` ${theme.fg(color, changed)}`}`)
    .join('  ')

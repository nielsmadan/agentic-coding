import { atom, read } from 'claude-code'
import type { On } from 'claude-code'

import { checkItems, NO_DRIFT, NO_RUNS } from '../core/checklist'

const runsAtom = atom({ plugin: 'workbench', key: 'runs' } as const, NO_RUNS)
const driftAtom = atom({ plugin: 'workbench', key: 'drift' } as const, NO_DRIFT)
const callboardAtom = atom({ plugin: 'workbench', key: 'callboard' } as const, '')

export function registerBand(on: On): void {
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const items = checkItems(await read($, runsAtom), await read($, driftAtom))
    const callboard = e.props.view?.agentId === undefined ? await read($, callboardAtom) : ''
    return (
      <Box width={e.props.bodyColumns} flexDirection="column">
        <Box gap={2}>
          {items.map(({ check, label, mark, color, drift }) => (
            <Box key={check}>
              <Text color={color}>{`${mark} `}</Text>
              <Text>{label}</Text>
              {drift === '' ? null : <Text color={color}>{` ${drift}`}</Text>}
            </Box>
          ))}
        </Box>
        {callboard === '' ? null : (
          <Text dimColor wrap="truncate-end" maxLines={1}>
            {callboard}
          </Text>
        )}
      </Box>
    )
  })
}

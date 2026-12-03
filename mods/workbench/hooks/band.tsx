import { atom, read } from 'claude-code'
import type { On } from 'claude-code'

import { checkItems, noteSpace, noteText, UNCHECKED } from '../core/checklist'

const checksAtom = atom({ plugin: 'workbench', key: 'checks' } as const, UNCHECKED)
const noteAtom = atom({ plugin: 'workbench', key: 'note' } as const, null)
const previewAtom = atom({ plugin: 'workbench', key: 'preview' } as const, '')
const callboardAtom = atom({ plugin: 'workbench', key: 'callboard' } as const, '')

export function registerBand(on: On): void {
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const note = noteText(await read($, noteAtom), noteSpace(e.props.bodyColumns))
    const isMain = e.props.view?.agentId === undefined
    const preview = isMain ? await read($, previewAtom) : ''
    const callboard = isMain ? await read($, callboardAtom) : ''
    return (
      <Box width={e.props.bodyColumns} flexDirection="column">
        {preview === '' ? null : (
          <Text dimColor wrap="truncate-end" maxLines={1}>
            {preview}
          </Text>
        )}
        <Box gap={2}>
          {checkItems(await read($, checksAtom)).map(({ check, label, mark, color }) => (
            <Box key={check}>
              <Text color={color}>{`${mark} `}</Text>
              <Text>{label}</Text>
            </Box>
          ))}
          {note === undefined ? null : <Text dimColor>{note}</Text>}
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

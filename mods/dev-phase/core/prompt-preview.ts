export const promptPreview = (text: string): string => {
  const [first = ''] = text.trimStart().split(/[\r\n\u2028\u2029]/u, 1)
  const line = first
    .replaceAll('\t', ' ')
    .replace(/\p{Cc}/gu, '')
    .trim()
  return line === '' ? '' : `› ${line}`
}

import { execFile } from 'node:child_process'
import { appendFile } from 'node:fs/promises'
import { homedir } from 'node:os'
import { join } from 'node:path'

import { isViewportTUI, truncateToWidth, VStack } from '@earendil-works/pi-tui'
import { Type } from 'typebox'
import type { TSchema } from 'typebox'
import type { Component, TUI } from '@earendil-works/pi-tui'

import { createCallboard } from './callboard'
import type { CallboardPi } from './callboard'
import { createChecklist } from './checklist'
import type { Pi } from './checklist'
import { createPeer } from './peer'
import type { PeerPi } from './peer'

const LOG = join(process.env.PI_CODING_AGENT_DIR ?? join(homedir(), '.pi', 'agent'), 'workbench.log')

const debug = (text: string): void => {
  if (process.env.PI_WORKBENCH_DEBUG !== '1') return
  void appendFile(LOG, `${new Date().toISOString()}  workbench: ${text}\n`).catch(() => undefined)
}

const checklist = createChecklist({
  setTimer: (run, ms) => setTimeout(run, ms),
  clearTimer: handle => clearTimeout(handle as ReturnType<typeof setTimeout>),
  now: () => Date.now(),
  abortController: () => new AbortController(),
  deadline: (signal, ms) => AbortSignal.any([signal as AbortSignal, AbortSignal.timeout(ms)]),
  truncate: (text, width) => truncateToWidth(text, width),
  createPromptHeader(tui, preview) {
    const renderer = tui as TUI
    // Pi exposes the layout setter and keeps the current root on the renderer.
    const currentRoot = () => (tui as { readonly layoutRoot?: Component }).layoutRoot
    let original: Component | undefined
    let wrapped: Component | undefined
    return {
      get isMounted() {
        return wrapped !== undefined && currentRoot() === wrapped
      },
      mount() {
        if (!isViewportTUI(renderer)) return
        const root = currentRoot()
        if (root === undefined || root === wrapped) return
        original = root
        wrapped = new VStack([
          { component: preview, maxSize: 1, shrink: 0, visible: ({ height }) => height >= 5 },
          { component: root, basis: 0, grow: 1, shrink: 1, minSize: 1 },
        ])
        renderer.setLayoutRoot(wrapped)
      },
      dispose() {
        if (isViewportTUI(renderer) && wrapped !== undefined && currentRoot() === wrapped) {
          renderer.setLayoutRoot(original)
        }
      },
    }
  },
  run: (argv, { cwd, timeoutMs }) =>
    new Promise(resolve => {
      const [file = '', ...args] = argv
      execFile(file, args, { cwd, timeout: timeoutMs, maxBuffer: 4 * 1024 * 1024 }, (error, stdout, stderr) => {
        const exitCode = error === null ? 0 : typeof error.code === 'number' ? error.code : 1
        resolve({ exitCode, stdout, stderr })
      })
    }),
  tallyParameters: Type.Object({
    open: Type.Integer({ minimum: 0 }),
    fixed: Type.Integer({ minimum: 0 }),
    declined: Type.Integer({ minimum: 0 }),
  }),
  home: homedir(),
  debug,
})

const callboard = createCallboard({ truncate: (text, width) => truncateToWidth(text, width), debug })

const peer = createPeer({
  abortController: () => new AbortController(),
  deadline: (signal, ms) => AbortSignal.any([signal, AbortSignal.timeout(ms)]),
  now: () => Date.now(),
  wait: ms => new Promise(resolve => setTimeout(resolve, ms).unref()),
  debug,
})

export default (pi: Pi<AbortSignal, TSchema> & CallboardPi & PeerPi<AbortSignal>): void => {
  checklist(pi)
  callboard(pi)
  peer(pi)
}

export type DevCheck = 'code-review' | 'fixes-made' | 'qa' | 'qa-tour'

export type DevRun = { at: number; tree?: string | null; open?: number }

export type DevRuns = Readonly<Partial<Record<DevCheck, DevRun>>>

export type DevDrift = Readonly<Partial<Record<DevCheck, number | null>>>

export type DevTopic = { name: string; at: number; titled?: string }

export type DevState = { runs: DevRuns; topic: DevTopic | null }

declare module 'claude-code' {
  interface PluginState {
    workbench: {
      runs: DevRuns
      drift: DevDrift
      topic: DevTopic | null
      callboard: string
      peers: Readonly<Record<string, string | null>>
    }
  }
}

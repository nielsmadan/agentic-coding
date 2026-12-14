type ModelReply = { stopReason: string; content: readonly { type: string; text?: string }[]; errorMessage?: string }

export type ModelRegistry<S> = {
  find(provider: string, modelId: string): object | undefined
  hasConfiguredAuth(model: object): boolean
  streamSimple(
    model: object,
    context: { messages: { role: 'user'; content: string; timestamp: number }[] },
    options: { maxTokens: number; signal: S },
  ): { result(): Promise<ModelReply> }
}

export type Reply =
  | { kind: 'answered'; text: string }
  | { kind: 'failed'; reason: string; isRetryable: boolean }
  | { kind: 'unavailable' }

export type Ask<S> = {
  models: readonly (readonly [string, string])[]
  maxTokens: number
  now(): number
  signal(): S
  isShutDown(): boolean
}

const replyText = (reply: ModelReply): string =>
  reply.content
    .filter(block => block.type === 'text')
    .map(block => block.text ?? '')
    .join('')

export const askModel = async <S>(registry: ModelRegistry<S>, prompt: string, ask: Ask<S>): Promise<Reply> => {
  let failure: Reply = { kind: 'unavailable' }
  for (const [provider, id] of ask.models) {
    const model = registry.find(provider, id)
    if (model === undefined || !registry.hasConfiguredAuth(model)) continue
    const reply = await registry
      .streamSimple(
        model,
        { messages: [{ role: 'user', content: prompt, timestamp: ask.now() }] },
        { maxTokens: ask.maxTokens, signal: ask.signal() },
      )
      .result()
    switch (reply.stopReason) {
      case 'stop':
      case 'length':
        return { kind: 'answered', text: replyText(reply) }
      case 'aborted':
        if (ask.isShutDown()) return { kind: 'failed', reason: 'shut down', isRetryable: false }
        failure = { kind: 'failed', reason: 'timed out', isRetryable: true }
        break
      default:
        failure = { kind: 'failed', reason: reply.errorMessage ?? reply.stopReason, isRetryable: true }
    }
  }
  return failure
}

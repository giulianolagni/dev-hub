import type { OllamaStreamEvent } from '../api/types'

/** Parser incremental de Server-Sent Events: aceita pedaços cortados em qualquer ponto. */
export class SseParser {
  private buffer = ''

  push(text: string): OllamaStreamEvent[] {
    this.buffer = (this.buffer + text).replace(/\r\n/g, '\n')
    const blocks = this.buffer.split('\n\n')
    this.buffer = blocks.pop() ?? ''

    const events: OllamaStreamEvent[] = []
    for (const block of blocks) {
      const data = block
        .split('\n')
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).replace(/^ /, ''))
        .join('\n')
      if (!data) continue
      try {
        const event = JSON.parse(data) as OllamaStreamEvent
        if (['meta', 'chunk', 'done', 'error'].includes(event.type)) events.push(event)
      } catch {
        // Bloco malformado é ignorado.
      }
    }
    return events
  }
}

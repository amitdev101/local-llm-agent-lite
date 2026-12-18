export type Mode = 'system' | 'light' | 'dark'
export type Decision = 'pending' | 'approved' | 'declined' | 'undone'
export type Turn = { prompt: string; reply: string; state?: 'writing' | 'stopped' | 'error'; model?: string }
export type Chat = {
  id: string; title: string; prompt: string; answer: string
  draft: string; turns: Turn[]; queue: string[]; pinned: boolean
}

export const models = ['Qwen3 8B', 'Gemma 3 12B', 'Llama 3.2 3B']
export const swatches = [
  ['Pine', '#183F3A'], ['Spruce', '#427069'], ['Mist', '#A5BFAC'],
  ['Sand', '#F1DCBA'], ['Apricot', '#E99770']
]
export const paletteCSS = ':root {\n' + swatches.map(([name, hex]) =>
  '  --' + name.toLowerCase() + ': ' + hex + ';').join('\n') + '\n}'
export const plan = [
  ['Keep the unfinished line', 'Hold the last fragment in a buffer between chunks.'],
  ['Flush at the end of the stream', 'Yield the final buffer once, only when it contains text.'],
  ['Cover the boundary cases', 'Check empty input, a trailing newline and a line split across chunks.']
]
export const decisions: Record<Decision,string> = {
  pending: 'Waiting for your review', approved: 'Edit approved in demo',
  declined: 'Edit declined', undone: 'Demo edit undone'
}
export function chat(id: string, title: string, prompt = '', answer = '', pinned = false): Chat {
  return { id, title, prompt, answer, pinned, draft: '', turns: [], queue: [] }
}

export function fixtures() {
  const alpine = chat('alpine', 'Alpine color palette',
    'Create a five-color palette inspired by the mountains at dusk.',
    'Here’s a palette that moves from deep pine shadows to the last warm light on the peaks.', true)
  alpine.queue.push('Turn this palette into CSS variables.')
  return [
    alpine,
    chat('code', 'Streaming parser plan', 'Plan a fix for the last line getting dropped in our streaming parser.',
      'The parser yields a line whenever it encounters a newline. If the file ends without one, the last fragment stays in the buffer.', true),
    chat('review', 'Review parser changes', 'Show me the smallest change that preserves the final line.',
      'I’d add one guard after the loop in src/parser.py. It keeps the last line without creating an extra blank line when the file ends with a newline.', true),
    chat('context', 'Context window sizing', 'How should I pick a context size?',
      'Start with the longest example you expect to send. Include system instructions, chat history and space for the answer. Measure memory use with that input before increasing the limit.'),
    chat('notes', 'Local model benchmarks', 'Which timings should I compare?',
      'Measure time to first token and tokens per second separately. Use the same prompt, model settings and hardware across runs. Record a cold start and three warm runs.'),
    chat('voice', 'Writing concise prompts', 'Give me a short prompt template for code review.',
      'Review this change for regressions. For each issue, identify the affected line, give a reproducible example and suggest the smallest fix.'),
    chat('ideas', 'Weekend project ideas', 'What can I build with a small local model?',
      'Try a field journal that turns rough notes into a searchable index. Keep the original notes alongside suggested tags so you can correct them later.')
  ]
}

export function sampleReply(id: string, prompt: string) {
  if (id === 'alpine' && /css|variable/i.test(prompt)) return paletteCSS
  if (id === 'alpine') return 'Use Pine for text on Sand and Spruce for primary controls. Save Apricot for a small highlight, such as a selected tab. Check the final color pairs at the size you intend to use.'
  if (id === 'code' || id === 'review') return 'I’d test three inputs first. An empty stream should yield no lines. A single line without a newline should appear once. Two chunks that split a word should still produce the original word.'
  return 'This offline preview uses sample replies. Try writing a second prompt while this one streams, then switch conversations and return to see your draft. You can also change the workspace under Settings.'
}

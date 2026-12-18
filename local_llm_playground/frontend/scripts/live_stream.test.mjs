import assert from 'node:assert/strict'
import test from 'node:test'
import { generate, records } from '../src/live/api.ts'
import { isClosedFence, markdownTokens, splitThinking, webLink } from '../src/live/answer.ts'

const start = { type: 'start', message_id: 'm1' }
const token = { type: 'token', text: 'café 🌍' }

test('NDJSON survives split UTF-8, multiple records and a final line without a newline', async () => {
  const events = [start, token, { type: 'done', metrics: null }]
  const bytes = Buffer.from(events.map(event => JSON.stringify(event)).join('\r\n'))
  const split = bytes.indexOf('🌍') + 1
  const stream = ReadableStream.from([bytes.subarray(0, split), bytes.subarray(split)])
  assert.deepEqual(await Array.fromAsync(records(stream)), events)
})

test('generation rejects malformed records and EOF before a terminal event', async t => {
  const headers = { 'Content-Type': 'application/x-ndjson' }
  const fetch = t.mock.method(globalThis, 'fetch')
  const run = tail => {
    fetch.mock.mockImplementation(() => new Response(JSON.stringify(start) + '\n' + tail, { headers }))
    return generate('chat', {}, () => {})
  }
  await assert.rejects(run('{"type":'), SyntaxError)
  await assert.rejects(run('{"type":"token","text":42}'), /Unexpected event/)
  await assert.rejects(run(JSON.stringify(token)), /Connection ended/)
})

test('answer text excludes partial tags, unfinished reasoning and completed reasoning', () => {
  assert.deepEqual(splitThinking('A<thi', true), { answer: 'A', thinking: '', inProgress: false })
  assert.deepEqual(splitThinking('A<think>', true), { answer: 'A', thinking: '', inProgress: true })
  const partial = { answer: 'A', thinking: 'trace', inProgress: true }
  assert.deepEqual(splitThinking('A<think>trace</thi', true), partial)
  assert.deepEqual(splitThinking('A<think>trace'), partial)
  assert.deepEqual(splitThinking('A<think>trace</think>B'), { ...partial, answer: 'AB', inProgress: false })
})

test('fenced examples retain literal tags at every stream boundary', () => {
  const block = '````html\r\n<think>example</think>\r\n```\r\n<THINK>\r\n````` \t\r\n'
  const prefix = 'Example\n<think>private</think>'
  for (let end = 0; end <= block.length; end++) {
    const part = block.slice(0, end)
    assert.deepEqual(splitThinking(prefix + part, true), {
      answer: 'Example\n' + part, thinking: 'private', inProgress: false,
    })
  }
  const { answer, thinking } = splitThinking(prefix + block + '<think>more</think>Done')
  assert.equal(answer, 'Example\n' + block + 'Done')
  assert.equal(thinking, 'private\n\nmore')
  const code = markdownTokens(answer).find(token => token.type === 'code')
  assert.equal(code.text, '<think>example</think>\n```\n<THINK>')
  assert.ok(isClosedFence(code.raw))
})

test('a closing tag in a reasoning example never exposes the remaining trace', () => {
  const trace = '~~~html\n</think>\n~~~\nprivate <think>nested</think> thought'
  const hidden = '<THINK>' + trace + '</THINK>'
  for (let end = 0; end <= hidden.length; end++) {
    assert.equal(splitThinking(hidden.slice(0, end), true).answer, '')
  }
  assert.deepEqual(splitThinking(hidden + 'Done'), {
    answer: 'Done', thinking: trace.replace('<think>nested</think>', 'nested'), inProgress: false,
  })
})

test('interrupted examples stay copyable, while invalid fence openers leave reasoning private', () => {
  const text = '\tprint("café")\n\n<think>literal <thi'
  const example = '```python\n' + text
  const { answer, thinking } = splitThinking('<think>trace</think>' + example)
  assert.equal(answer, example)
  assert.equal(thinking, 'trace')
  const code = markdownTokens(answer)[0]
  assert.equal(code.text, text)
  assert.equal(isClosedFence(code.raw), false)
  for (const prefix of ['```foo`bar\n', '    ```\n', 'text ```\n']) {
    assert.equal(splitThinking(prefix + '<think>trace</think>Done').answer, prefix + 'Done')
  }
})

test('nested fences protect literal tags only inside their Markdown container', () => {
  const block = '1. Outer\n   - Inner\n     ~~~xml\n     <think>text</think>\n     ~~~~\n'
  const { answer, thinking } = splitThinking(block + '<think>trace</think>')
  assert.equal(answer, block)
  assert.equal(thinking, 'trace')
  const outer = markdownTokens(answer)[0].items[0]
  const inner = outer.tokens.find(token => token.type === 'list').items[0]
  const code = inner.tokens.find(token => token.type === 'code')
  assert.equal(code.text, '<think>text</think>')
  assert.ok(isClosedFence(code.raw))
  const unfinished = '> - ```html\n>   <think>example\n'
  assert.deepEqual(splitThinking(unfinished + '<think>trace'), {
    answer: unfinished, thinking: 'trace', inProgress: true,
  })
})

test('reasoning boundaries can touch fences without swallowing the answer or exposing the trace', () => {
  const trace = '```py\nprivate\n```'
  const code = '```html\n<think>example</think>\n```'
  const raw = '  <think>' + trace + '</think>' + code + '<think>more</think>\nDone'
  assert.deepEqual(splitThinking(raw), {
    answer: '  ' + code + '\nDone', thinking: trace + '\n\nmore', inProgress: false,
  })
  for (let end = 0; end <= raw.length; end++) {
    const answer = splitThinking(raw.slice(0, end), true).answer
    assert.doesNotMatch(answer, /private|more/)
  }
  assert.equal(splitThinking(code + '<thi', true).answer, code)
  assert.equal(splitThinking('<think>' + trace + '</thi', true).thinking, trace)
  const list = '1. Item\n\t```html\n\t<think>literal</think>\n\t```'
  assert.equal(splitThinking(list).answer, list)
  for (const [start, indent] of [['1. ', '   '], ['> ', '> ']]) {
    const block = '```py\n' + indent + '"<think>hi</think>"\n' + indent + '```\n'
    const raw = start + '<think>trace</think>' + block + '<think>private</think>Done'
    assert.deepEqual(splitThinking(raw), {
      answer: start + block + 'Done', thinking: 'trace\n\nprivate', inProgress: false,
    })
  }
})

test('only matching complete fences qualify for highlighting', () => {
  for (const marker of ['```', '~~~~']) {
    const start = '  ' + marker + 'js\n  alert("hello")\n'
    for (let end = 0; end <= marker.length; end++) {
      const code = markdownTokens(start + marker.slice(0, end))[0]
      assert.equal(isClosedFence(code.raw), end === marker.length)
    }
  }
  for (const source of [
    '```', '```\n', '~~~js\nx\n```', '```js\nx\n``` extra',
    '~~~js\nx~~~', '~~~js\nx\n    ~~~\n', '    ```js\n    x\n    ```',
  ]) {
    const code = markdownTokens(source)[0]
    assert.equal(code.type, 'code')
    assert.equal(isClosedFence(code.raw), false, source)
  }
  assert.ok(isClosedFence('```\n   ````\t\n'))
})

test('links allow absolute HTTP(S) URLs without credentials', () => {
  assert.equal(webLink('https://example.org/a b'), 'https://example.org/a%20b')
  assert.equal(webLink('http://example.org'), 'http://example.org/')
  for (const href of ['javascript:alert(1)', 'data:text/html,x', 'file:///tmp', '//example.org', 'https://u:p@example.org', 'https://']) {
    assert.equal(webLink(href), undefined, href)
  }
})

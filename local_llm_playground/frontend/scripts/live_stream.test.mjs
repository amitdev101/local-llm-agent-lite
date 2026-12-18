import assert from 'node:assert/strict'
import test from 'node:test'
import { generate, records } from '../src/live/api.ts'
import { splitThinking, webLink } from '../src/live/answer.ts'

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
  const partial = { answer: 'A', thinking: 'trace', inProgress: true }
  assert.deepEqual(splitThinking('A<think>trace</thi', true), partial)
  assert.deepEqual(splitThinking('A<think>trace'), partial)
  assert.deepEqual(splitThinking('A<think>trace</think>B'), { ...partial, answer: 'AB', inProgress: false })
})

test('links allow absolute HTTP(S) URLs without credentials', () => {
  assert.equal(webLink('https://example.org/a b'), 'https://example.org/a%20b')
  assert.equal(webLink('http://example.org'), 'http://example.org/')
  for (const href of ['javascript:alert(1)', 'data:text/html,x', 'file:///tmp', '//example.org', 'https://u:p@example.org', 'https://']) {
    assert.equal(webLink(href), undefined, href)
  }
})

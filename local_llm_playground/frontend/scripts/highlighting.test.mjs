import assert from 'node:assert/strict'
import test from 'node:test'
import { codeLanguage, maxCodeLength, maxSegments, validSegments } from '../src/live/codeHighlight.ts'
import { tokenize } from '../src/live/tokenize.ts'

test('only explicit fence labels select grammars', () => {
  for (const [label, id] of Object.entries({
    ' PY linenums': 'python', JS:'javascript', ts:'typescript', HTML:'markup', svg:'xml',
    pwsh:'powershell', PS:'powershell', ps1:'powershell', shell:'bash', sh:'bash',
    'c++':'cpp', 'C#':'csharp', cs:'csharp'
  })) assert.equal(codeLanguage(label).id, id)
  for (const label of ['', 'text', 'unknown', 'constructor', '__proto__', '../python', '<img>'])
    assert.equal(codeLanguage(label).id, undefined)
})

test('every shipped grammar produces valid source ranges and semantic colors', () => {
  const samples = {
    javascript: 'const id = 2', typescript: 'let x: number = 3', python: 'def read(): return True',
    markup: '<div id="a">Hi</div>', xml: '<svg width="5"/>', css: 'button { color: red }',
    json: '{"active": true}', sql: 'SELECT 1 FROM users', bash: 'echo "Hello"',
    powershell: 'Write-Output "Hello"', java: 'public class Demo {}', c: 'int main() {}',
    cpp: 'int value = 9;', csharp:'public int Count = 1;'
  }
  for (const [id, source] of Object.entries(samples)) {
    const ranges = tokenize(source, id)
    assert.ok(validSegments(ranges, source.length), id)
    assert.ok(ranges.some(([, role]) => role), id)
    assert.deepEqual(codeLanguage(id).id, id)
  }
})

test('nested tokens preserve Unicode, CRLF, tabs, empty lines and literal markup', () => {
  const source = '\tconst icon = `🌍 ${42}`\r\n\r\n// <img src=x onerror=alert(1)>\r\n'
  const ranges = tokenize(source, 'javascript')
  assert.ok(validSegments(ranges, source.length))
  const parts = ranges.map(([end,role], i) => [source.slice(ranges[i-1]?.[0] ?? 0, end),role])
  assert.deepEqual(parts[0], ['\t',''])
  assert.deepEqual(parts[1], ['const','keyword'])
  assert.ok(parts.some(([s,role]) => s === '42' && role === 'literal'))
  assert.ok(parts.some(([s,role]) => s.includes('<img') && role === 'comment'))
  assert.equal(parts.map(([s]) => s).join(''), source)
})

test('reject excessive, invalid and incomplete token streams', () => {
  assert.equal(tokenize('x'.repeat(maxCodeLength+1), 'python'), null)
  assert.equal(tokenize('1 '.repeat(maxSegments), 'python'), null)
  for (const value of [null, [], [[1,'unknown']], [[2,'']], [[1,''],[1,'']], [[0,'']], [[0.5,'']]])
    assert.equal(validSegments(value,1), false)
})

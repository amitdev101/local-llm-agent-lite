import './prismSetup.ts'
import Prism from 'prismjs'
import 'prismjs/components/prism-python.js'
import 'prismjs/components/prism-typescript.js'
import 'prismjs/components/prism-json.js'
import 'prismjs/components/prism-sql.js'
import 'prismjs/components/prism-bash.js'
import 'prismjs/components/prism-powershell.js'
import 'prismjs/components/prism-java.js'
import 'prismjs/components/prism-c.js'
import 'prismjs/components/prism-cpp.js'
import 'prismjs/components/prism-csharp.js'
import { maxCodeLength, maxSegments, type Language, type Role, type Segment } from './codeHighlight.ts'

function role(type: string, parent: Role): Role {
  switch (type) {
    case 'comment': case 'prolog': case 'doctype': return 'comment'
    case 'keyword': case 'atrule': case 'tag': case 'important': return 'keyword'
    case 'string': case 'char': case 'attr-value': case 'regex': case 'url': return 'string'
    case 'class-name': case 'function': case 'property': case 'selector':
    case 'attr-name': case 'builtin': case 'variable': return 'symbol'
    case 'number': case 'boolean': case 'constant': case 'null': return 'literal'
    case 'punctuation': case 'operator': return ''
    default: return parent
  }
}

// Send only offsets and semantic roles. The browser always renders the original source.
export function tokenize(source: string, language: Language): Segment[] | null {
  if (!source || source.length > maxCodeLength || !Object.hasOwn(Prism.languages,language)) return null
  const parts: Segment[] = []
  let offset = 0
  function visit(token: Prism.TokenStream, color: Role): boolean {
    if (Array.isArray(token)) return token.every(item => visit(item, color))
    if (typeof token !== 'string') return visit(token.content, role(token.type, color))
    if (!token) return true
    if (!source.startsWith(token, offset)) return false
    offset += token.length
    const last = parts.at(-1)
    if (last?.[1] === color) last[0] = offset
    else parts.push([offset, color])
    return parts.length <= maxSegments
  }
  const tokens = Prism.tokenize(source, Prism.languages[language])
  return visit(tokens, '') && offset === source.length ? parts : null
}

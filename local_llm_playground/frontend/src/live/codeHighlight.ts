// Grammar IDs are fixed. Fence labels never select modules or supply CSS classes.
const languages = {
  python: 'Python', javascript: 'JavaScript', typescript: 'TypeScript', json: 'JSON',
  markup: 'HTML', xml: 'XML', css: 'CSS', sql: 'SQL', bash: 'Bash', powershell: 'PowerShell',
  java: 'Java', c: 'C', cpp: 'C++', csharp: 'C#',
} as const
export type Language = keyof typeof languages
const aliases = new Map<string, Language>([
  ['py','python'], ['js','javascript'], ['ts','typescript'], ['html','markup'], ['svg','xml'],
  ['sh','bash'], ['shell','bash'], ['pwsh','powershell'], ['ps','powershell'], ['ps1','powershell'],
  ['c++','cpp'], ['cs','csharp'], ['c#','csharp']
])

export function codeLanguage(info: string) {
  const label = info.trim().split(/\s+/, 1)[0].slice(0, 48)
  const key = label.toLowerCase()
  const id = aliases.get(key) ?? (Object.hasOwn(languages,key) ? key as Language : undefined)
  return { id, label: key === 'svg' ? 'SVG' : id ? languages[id] : label || 'Code' }
}

export const maxCodeLength = 30_000
export const maxSegments = 4_000
const roles = ['', 'keyword', 'string', 'symbol', 'literal', 'comment'] as const
export type Role = typeof roles[number]
export type Segment = [end: number, role: Role]

export function validSegments(data: unknown, length: number): data is Segment[] {
  if (!Array.isArray(data) || !data.length || data.length > maxSegments) return false
  let offset = 0
  for (const part of data) {
    if (!Array.isArray(part) || part.length !== 2 || !roles.includes(part[1]) ||
        !Number.isInteger(part[0]) || part[0] <= offset || part[0] > length) return false
    offset = part[0]
  }
  return offset === length
}

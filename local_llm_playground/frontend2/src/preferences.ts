import type { Mode } from './fixtures'
const pine = ['Pine', '#116b57', '#83debd'] as const
const ocean = ['Ocean', '#275e9f', '#94c9ff'] as const
const iris = ['Iris', '#72509e', '#cfb0ff'] as const
const ink = ['Graphite', '#171717', '#fafafa'] as const
const clay = ['Clay', '#a04126', '#ffb39b'] as const
export const themes = {
  default: {
    name: 'Default', brand: 'Fieldwork', welcome: 'What would you like to try?',
    colors: [pine, ocean, iris, clay]
  },
  chatgpt: {
    name: 'ChatGPT', brand: 'ChatGPT', welcome: 'What can I help with?',
    colors: [ink, pine, ocean, iris]
  },
  claude: {
    name: 'Claude', brand: 'Claude', welcome: 'What’s on your mind?',
    colors: [['Terracotta', '#ad4927', '#f6a580'], pine, iris, ink]
  },
  'github-copilot': {
    name: 'GitHub Copilot', brand: 'GitHub Copilot', welcome: 'What can I help you build?',
    colors: [['Blue', '#0969da', '#58a6ff'], ['Green', '#1a7f37', '#56d364'], iris, ink]
  }
} as const
export type Theme = keyof typeof themes
export const themeIds = Object.keys(themes) as Theme[]
export const layouts = ['Balanced','Reading','Workbench'] as const
export type Prefs = {
  theme: Theme
  mode: Mode
  accents: Record<Theme, number>
  fontSize: number
  preset: typeof layouts[number]
}
export function defaults(): Prefs {
  return {
    theme: 'default', mode: 'system', fontSize: 17, preset: 'Balanced',
    accents: {default: 0, chatgpt: 0, claude: 0, 'github-copilot': 0}
  }
}
export function copyPrefs(p: Prefs): Prefs {
  return {...p, accents: {...p.accents}}
}
const key = 'playground.frontend2.prototype.v1'
export function restore(): Prefs {
  const result = defaults()
  try {
    const p = JSON.parse(localStorage.getItem(key) || 'null')
    if (!p) return result
    if (themeIds.includes(p.theme)) result.theme = p.theme
    if (['light','dark','system'].includes(p.mode)) result.mode = p.mode
    if (Number.isInteger(p.fontSize) && p.fontSize >= 14 && p.fontSize <= 22) result.fontSize = p.fontSize
    if (layouts.includes(p.preset)) result.preset = p.preset
    for (const id of themeIds) {
      // Before themes existed the single Fieldwork accent was stored as p.accent.
      const index = p.accents?.[id] ?? (id === 'default' ? p.accent : undefined)
      if (Number.isInteger(index) && themes[id].colors[index]) result.accents[id] = index
    }
  } catch { /* Storage is optional for the file preview. */ }
  return result
}
export function persist(p: Prefs) {
  try { localStorage.setItem(key, JSON.stringify(p)); return true }
  catch { return false }
}

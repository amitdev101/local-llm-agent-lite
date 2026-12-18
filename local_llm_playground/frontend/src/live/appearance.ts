import { defaults as base, layouts, themes, themeIds, type Prefs, type Theme } from '../preferences.ts'

const key = 'playground.frontend2.appearance.v1'
const previousKey = 'playground.frontend2.prototype.v1'
const originalKey = 'playground.appearance.v1'
export const MAX_BYTES = 16_384
const shortcuts = ['plan','workspace','focus','model','tune','activity','compare'] as const
const modes = ['light','dark','system'] as const
type Accent = { light:string; dark:string }
export type Appearance = Prefs & {
  version:1
  custom:Partial<Record<Theme,Accent>>
  typeface:'theme'|'sans'|'serif'|'system'
  lineHeight:number
  width:number
  density:'compact'|'standard'|'roomy'
  corners:'theme'|'square'|'round'
  history:'open'|'collapsed'
  review:'auto'|'sheet'
  metrics:boolean
  syntaxHighlighting:boolean
  collapseReads:boolean
  shortcuts:(typeof shortcuts[number])[]
}

export function preset(layout:Prefs['preset']) {
  const choices = {
    Balanced: {typeface:'theme',fontSize:17,lineHeight:1.65,width:68,density:'standard',metrics:false},
    Reading: {typeface:'serif',fontSize:18,lineHeight:1.8,width:60,density:'roomy',metrics:false},
    Workbench: {typeface:'sans',fontSize:16,lineHeight:1.45,width:80,density:'compact',metrics:true},
  } as const
  return {preset:layout,...choices[layout]}
}

export function defaults():Appearance {
  return {...base(),...preset('Balanced'),version:1,custom:{},corners:'theme',
    history:'open',review:'auto',syntaxHighlighting:true,collapseReads:true,shortcuts:[]}
}

export function copyPrefs(p:Appearance):Appearance {
  const custom:Appearance['custom'] = {}
  for (const id of themeIds) if (p.custom[id]) custom[id] = {...p.custom[id]}
  return {...p,accents:{...p.accents},custom,shortcuts:[...p.shortcuts]}
}

// Canvas, surface and foreground on filled buttons, matching themes.css and app.css.
const backgrounds = {
  default: {light:['#fcfcf9','#ffffff','#ffffff'],dark:['#141917','#1d2521','#10261e']},
  chatgpt: {light:['#ffffff','#ffffff','#ffffff'],dark:['#212121','#303030','#171717']},
  claude: {light:['#faf9f5','#fffefa','#ffffff'],dark:['#272624','#30302c','#2c201c']},
  'github-copilot': {light:['#ffffff','#ffffff','#ffffff'],dark:['#0d1117','#161b22','#0d1117']}
}

function luminance(hex:string) {
  const [r,g,b] = [1,3,5].map(start => {
    const n = parseInt(hex.slice(start,start+2),16) / 255
    return n <= 0.04045 ? n/12.92 : ((n+0.055)/1.055)**2.4
  })
  return .2126*r + .7152*g + .0722*b
}

export function checkAccent(theme:Theme,pair:Accent):string {
  for (const mode of ['light','dark'] as const) {
    const hex = pair[mode]
    const name = mode==='light'?'Light':'Dark'
    if (typeof hex!=='string' || !/^#[0-9a-f]{6}$/i.test(hex))
      return name+' accent needs a six-digit hex color such as #116b57.'
    const color = luminance(hex)
    for (const background of backgrounds[theme][mode]) {
      const base = luminance(background)
      if ((Math.max(color,base)+.05)/(Math.min(color,base)+.05) < 4.5) {
        const safe = themes[theme].colors[0][mode==='light'?1:2]
        return name+' accent needs at least 4.5:1 contrast. Try '+safe+' or a built-in swatch.'
      }
    }
  }
  return ''
}

function fields(value:unknown, allowed:readonly string[], label:string, partial=false) {
  if (!value || typeof value!=='object' || Array.isArray(value))
    throw new Error(label+' must be an object.')
  if (Object.keys(value).some(key=>!allowed.includes(key)))
    throw new Error(label+' contains an unknown field.')
  if (!partial && allowed.some(key=>!Object.hasOwn(value,key)))
    throw new Error(label+' is missing required fields.')
  return value as Record<string,unknown>
}

function choice<const T extends readonly string[]>(value:unknown, allowed:T, label:string):T[number] {
  if (typeof value!=='string' || !allowed.includes(value)) throw new Error('Invalid '+label+'.')
  return value
}

function numeric(value:unknown, min:number, max:number, label:string, integer=true) {
  if (typeof value!=='number' || !Number.isFinite(value) || value<min || value>max || (integer && !Number.isInteger(value)))
    throw new Error(label+' must be '+(integer?'a whole number ':'')+'between '+min+' and '+max+'.')
  return value
}

function flag(value:unknown,label:string) {
  if (typeof value!=='boolean') throw new Error(label+' must be true or false.')
  return value
}

// Project onto the schema both ways. No chat, path, grant or arbitrary CSS can enter a file.
function validate(input:unknown):Appearance {
  const raw = fields(input,Object.keys(defaults()),'Appearance')
  if (raw.version!==1) throw new Error('Unsupported appearance version. Use a version 1 file.')
  const accents = fields(raw.accents,themeIds,'Accent choices')
  const custom = fields(raw.custom,themeIds,'Custom accents',true)
  const indices = base().accents
  const pairs:Appearance['custom'] = {}
  for (const id of themeIds) {
    indices[id] = numeric(accents[id],0,themes[id].colors.length-1,'Accent index')
    if (!Object.hasOwn(custom,id)) continue
    const entry = fields(custom[id],['light','dark'],'Custom accent')
    if (typeof entry.light!=='string' || typeof entry.dark!=='string')
      throw new Error('Provide hex colors for light and dark modes.')
    const colors = {light:entry.light,dark:entry.dark}
    const message = checkAccent(id,colors)
    if (message) throw new Error(themes[id].name+' · '+message)
    pairs[id] = colors
  }
  if (!Array.isArray(raw.shortcuts) || raw.shortcuts.length>2 || new Set(raw.shortcuts).size!==raw.shortcuts.length)
    throw new Error('Choose up to two distinct composer shortcuts.')
  return {
    version:1, theme:choice(raw.theme,themeIds,'theme'), mode:choice(raw.mode,modes,'color mode'),
    accents:indices, custom:pairs, preset:choice(raw.preset,layouts,'layout preset'),
    fontSize:numeric(raw.fontSize,14,22,'Text size'), lineHeight:numeric(raw.lineHeight,1.35,2,'Line spacing',false),
    width:numeric(raw.width,52,96,'Reading width'), typeface:choice(raw.typeface,['theme','sans','serif','system'],'typeface'),
    density:choice(raw.density,['compact','standard','roomy'],'density'),
    corners:choice(raw.corners,['theme','square','round'],'corner style'),
    history:choice(raw.history,['open','collapsed'],'history panel'),
    review:choice(raw.review,['auto','sheet'],'review panel'),
    metrics:flag(raw.metrics,'Metrics'), collapseReads:flag(raw.collapseReads,'Collapse reads'),
    syntaxHighlighting:flag(raw.syntaxHighlighting,'Syntax highlighting'),
    shortcuts:raw.shortcuts.map(value=>choice(value,shortcuts,'shortcut'))
  }
}

function decode(json:string):unknown {
  if (json.length>MAX_BYTES || new TextEncoder().encode(json).length>MAX_BYTES)
    throw new Error('Choose an appearance file no larger than 16 KiB.')
  try { return JSON.parse(json) } catch { throw new Error('The appearance file is not valid JSON.') }
}

export function parseAppearance(json:string) {
  const input=decode(json)
  // Earlier v1 files lack this one setting. Explicit values still go through flag().
  if (input && typeof input==='object' && !Array.isArray(input) && !Object.hasOwn(input,'syntaxHighlighting'))
    return validate({...input,syntaxHighlighting:defaults().syntaxHighlighting})
  return validate(input)
}
export function exportAppearance(p:Appearance) { return JSON.stringify(validate(p),null,2) }

export function persist(p:Appearance) {
  try { localStorage.setItem(key,exportAppearance(p)); return true }
  catch { return false }
}

export function restore():{prefs:Appearance;warning:string} {
  try {
    const current = localStorage.getItem(key)
    if (current!==null) return {prefs:parseAppearance(current),warning:''}
    // Preserve earlier Fieldwork choices on first use without rewriting the prototype key.
    const old = localStorage.getItem(previousKey)
    if (old===null) return {prefs:defaults(),warning:''}
    const data = fields(decode(old),['theme','mode','preset','fontSize','accents','accent'],'Saved appearance',true)
    const layout = choice(data.preset ?? 'Balanced',layouts,'layout preset')
    const {accent,accents,...other} = data
    const migrated = {...defaults(),...preset(layout),...other,accents:accents ?? {...base().accents,default:accent ?? 0}}
    return {prefs:validate(migrated),warning:''}
  } catch {
    return {prefs:defaults(),warning:'Could not read saved appearance. Using defaults for this session.'}
  }
}

// Only called when the user requests a preview of settings from the original playground.
export function legacyAppearance(p:Appearance):Appearance {
  let json
  try { json = localStorage.getItem(originalKey) }
  catch { throw new Error('Browser storage is unavailable. Choose a theme and mode manually.') }
  if (!json) throw new Error('No saved appearance found for the original playground in this browser.')
  const data = fields(decode(json),['theme','mode'],'Original appearance')
  const theme = data.theme==='playground'?'default':choice(data.theme,themeIds,'original theme')
  return {...copyPrefs(p),theme,mode:choice(data.mode,modes,'original color mode')}
}

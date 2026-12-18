import test from 'node:test'
import assert from 'node:assert/strict'
import { themes, layouts } from '../src/preferences.ts'
import {
  MAX_BYTES, checkAccent, copyPrefs, defaults, exportAppearance, legacyAppearance,
  parseAppearance, persist, preset, restore
} from '../src/live/appearance.ts'

const key = 'playground.frontend2.appearance.v1'
const old = 'playground.frontend2.prototype.v1'
const legacy = 'playground.appearance.v1'
const pine = {light:'#116b57',dark:'#83debd'}

function storage(t) {
  const data = new Map()
  const original = Object.getOwnPropertyDescriptor(globalThis,'localStorage')
  Object.defineProperty(globalThis,'localStorage',{ configurable:true, value:{
    getItem: key => data.get(key) ?? null,
    setItem: (key,value) => data.set(key,value)
  }})
  t.after(()=>{
    if (original) Object.defineProperty(globalThis,'localStorage',original)
    else delete globalThis.localStorage
  })
  return data
}

test('round trip all presets and deep-copy draft values',()=>{
  for (const layout of layouts) {
    const p = {...defaults(),...preset(layout),theme:'claude',custom:{claude:{...pine}},shortcuts:['focus','plan']}
    const draft = copyPrefs(p)
    draft.custom.claude.dark='#ffffff'
    draft.accents.claude=2
    draft.shortcuts.reverse()
    assert.deepEqual(p.custom.claude,pine)
    assert.equal(p.accents.claude,0)
    assert.deepEqual(p.shortcuts,['focus','plan'])
    assert.deepEqual(parseAppearance(exportAppearance(p)),p)
  }
})

test('older v1 files and local settings default only syntax highlighting to on',t=>{
  const data = storage(t)
  const {syntaxHighlighting,...previous} = {...defaults(),theme:'claude',...preset('Workbench'),shortcuts:['plan']}
  assert.equal(syntaxHighlighting,true)
  const expected = {...previous,syntaxHighlighting:true}
  const json = JSON.stringify(previous)
  data.set(key,json)
  assert.deepEqual(parseAppearance(json),expected)
  assert.deepEqual(restore(),{prefs:expected,warning:''})
  assert.equal(data.get(key),json)
  assert.throws(()=>parseAppearance(JSON.stringify({...previous,extra:true})),/unknown field/)
  assert.throws(()=>parseAppearance(JSON.stringify({...previous,metrics:undefined})),/missing required fields/)
})

test('disabling syntax highlighting survives local storage, file and backup round trips',t=>{
  storage(t)
  const prefs = {...defaults(),syntaxHighlighting:false}
  assert.equal(persist(prefs),true)
  assert.deepEqual(restore(),{prefs,warning:''})
  const file = exportAppearance(prefs)
  assert.deepEqual(parseAppearance(file),prefs)
  const backup = {frontend2Appearance:JSON.parse(file)}
  assert.equal(backup.frontend2Appearance.syntaxHighlighting,false)
  assert.deepEqual(parseAppearance(JSON.stringify(backup.frontend2Appearance)),prefs)
  for (const syntaxHighlighting of [null,0,1,'false',[],{}]) {
    const invalid = {...prefs,syntaxHighlighting}
    assert.throws(()=>parseAppearance(JSON.stringify(invalid)),/Syntax highlighting/)
    assert.throws(()=>exportAppearance(invalid),/Syntax highlighting/)
  }
})

test('all swatches meet contrast requirements, including custom pairs in both modes',()=>{
  for (const [id,theme] of Object.entries(themes)) {
    for (const [,light,dark] of theme.colors) assert.equal(checkAccent(id,{light,dark}),'')
    assert.match(checkAccent(id,{...pine,light:'#ffffff'}),/Light.*contrast/)
    assert.match(checkAccent(id,{...pine,dark:'#101010'}),/Dark.*contrast/)
  }
  // Against the dark canvas this has sufficient contrast, but the surface is lighter.
  assert.match(checkAccent('chatgpt',{...pine,dark:'#929292'}),/Dark.*contrast/)
  assert.throws(()=>parseAppearance(JSON.stringify({...defaults(),custom:{claude:{...pine,dark:'#123456'}}})),/contrast/)
})

test('malformed, oversized and incompatible files are rejected',()=>{
  const json = exportAppearance(defaults())
  assert.throws(()=>parseAppearance('{bad}'),/JSON/)
  assert.throws(()=>parseAppearance(json.padEnd(MAX_BYTES+1)),/16 KiB/)
  assert.throws(()=>parseAppearance('é'.repeat(MAX_BYTES/2+1)),/16 KiB/)
  assert.deepEqual(parseAppearance(json.padEnd(MAX_BYTES)),defaults())
  for (const text of ['null','false','[]','{}','{"version":1}']) assert.throws(()=>parseAppearance(text))
  for (const bad of [
    {version:2},{theme:'__proto__'},{mode:'auto'},{preset:'Portable'},{typeface:'url(http://example.org)'},
    {density:'<script>'},{metrics:1},{history:'yes'},{review:'none'},{collapseReads:'true'},{corners:'12px'},
    {fontSize:13},{fontSize:22.5},{fontSize:'18'},{lineHeight:2.01},{lineHeight:1.3},{width:97},{width:51},
    {shortcuts:['plan','plan']},{shortcuts:['compare','model','focus']},{shortcuts:['edit_file']},
    {custom:{chatgpt:{light:'red',dark:'#ffffff'}}},{custom:{claude:{...pine,path:'secret'}}},
    {custom:{default:{...pine,light:'#000000;display:none'}}},{custom:{unknown:pine}},
    {accents:{...defaults().accents,default:4}},{accents:{claude:-1}},{tool_access:{path:'secret'}},
    {extra:'data:text/plain'},{constructor:'constructor'}
  ]) assert.throws(()=>parseAppearance(JSON.stringify({...defaults(),...bad})),JSON.stringify(bad))
  assert.throws(()=>parseAppearance(json.replace('{','{"__proto__":{"x":1},')),/unknown/)
  assert.throws(()=>exportAppearance({...defaults(),chat:'private'}),/unknown/)
})

test('only appearance values persist, and original settings require opt-in',t=>{
  const data = storage(t)
  data.set(legacy,JSON.stringify({theme:'claude',mode:'dark'}))
  data.set('playground.frontend2.live.v1.draft.new','secret prompt')
  assert.deepEqual(restore(),{prefs:defaults(),warning:''})
  const preview = legacyAppearance(defaults())
  assert.equal(preview.theme,'claude')
  assert.equal(preview.mode,'dark')
  assert.equal(data.has(key),false)
  assert.equal(persist(preview),true)
  assert.deepEqual(restore(),{prefs:preview,warning:''})
  assert.doesNotMatch(data.get(key),/secret prompt/)
  data.set(legacy,JSON.stringify({theme:'playground',mode:'light'}))
  assert.equal(legacyAppearance(preview).theme,'default')
  assert.equal(restore().prefs.theme,'claude')
  data.delete(legacy)
  assert.throws(()=>legacyAppearance(defaults()),/No saved/)
})

test('older Fieldwork settings upgrade without writing back to the demo',t=>{
  const data = storage(t)
  const demo = {theme:'chatgpt',mode:'light',preset:'Reading',fontSize:21,accents:{...defaults().accents,chatgpt:3}}
  data.set(old,JSON.stringify(demo))
  assert.deepEqual(restore().prefs,{...defaults(),...preset('Reading'),...demo})
  assert.equal(data.get(old),JSON.stringify(demo))
  assert.equal(data.has(key),false)
  data.set(old,JSON.stringify({accent:2,mode:'dark'}))
  assert.equal(restore().prefs.accents.default,2)
  assert.equal(restore().prefs.mode,'dark')
})

test('bad storage recovers without overwriting saved data',t=>{
  const data = storage(t)
  data.set(key,'bad JSON')
  assert.deepEqual(restore().prefs,defaults())
  assert.ok(restore().warning)
  assert.equal(data.get(key),'bad JSON')
  Object.defineProperty(globalThis,'localStorage',{configurable:true,get(){ throw new Error('Blocked') }})
  assert.ok(restore().warning)
  assert.equal(persist(defaults()),false)
  assert.throws(()=>legacyAppearance(defaults()),/unavailable/)
})

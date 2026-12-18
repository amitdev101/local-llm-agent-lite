<script lang="ts">
  import { onDestroy, tick } from 'svelte'
  import {
    ArrowUp, Check, Monitor, Sun, Moon, RotateCcw, Pipette, Download, Upload, PanelsTopLeft,
    Palette, Type, PanelLeft, ArrowLeftRight, SwatchBook, ChevronRight
  } from '@lucide/svelte'
  import Mark from '../Mark.svelte'
  import CodeBlock from './CodeBlock.svelte'
  import { themes, themeIds, layouts, type Theme } from '../preferences'
  import { defaults, preset, checkAccent, parseAppearance, exportAppearance, legacyAppearance,
    MAX_BYTES, type Appearance } from './appearance'
  import { commands, type Command } from './commands'

  let { prefs = $bindable(), dark, cancel, apply }: {
    prefs:Appearance; dark:boolean; cancel:()=>void; apply:()=>void
  } = $props()

  const sections = [['Theme',Palette],['Layout',Type],['Workspace',PanelLeft],['Transfer',ArrowLeftRight]] as const
  const modes = [['system',Monitor],['light',Sun],['dark',Moon]] as const
  const pins = commands(false,true,true)
  type Section = typeof sections[number][0]
  let section = $state<Section>('Theme')
  let pane:HTMLDivElement
  let file = $state<HTMLInputElement>()
  let colors = $derived(themes[prefs.theme].colors)
  let chosen = $derived(prefs.accents[prefs.theme])
  let editor = $state<{light:string;dark:string}|null>(null)
  let invalid = $derived(editor?checkAccent(prefs.theme,editor):'')
  let error = $state('')
  let message = $state('')
  let reading = $state(false)
  let closed = false
  let edited = $derived(Object.entries(preset(prefs.preset)).some(([key,value])=>prefs[key as keyof Appearance]!==value))
  onDestroy(()=>{closed=true})

  function tab(value:Section) {
    if (reading) return
    section=value
    error=message=''
    editor=null
    pane.scrollTop=0
  }
  function selectTheme(id:Theme) {
    editor=null
    prefs.theme=id
  }
  function swatch(index:number) {
    editor=null
    prefs.accents[prefs.theme]=index
    delete prefs.custom[prefs.theme]
  }
  function showCustom() {
    const pair=prefs.custom[prefs.theme]
    editor=pair?{...pair}:{light:colors[chosen][1],dark:colors[chosen][2]}
    tick().then(()=>pane.querySelector('.custom-pair')?.scrollIntoView({block:'nearest'}))
  }
  function editColor(mode:'light'|'dark',value:string) {
    if (!editor) return
    editor[mode]=value
    if (!checkAccent(prefs.theme,editor)) prefs.custom[prefs.theme]={...editor}
  }
  function pin(id:Command['id']) {
    if (prefs.shortcuts.includes(id)) prefs.shortcuts=prefs.shortcuts.filter(item=>item!==id)
    else if (prefs.shortcuts.length<2) prefs.shortcuts.push(id)
  }
  function reset() {
    editor=null
    prefs=defaults()
    message=error=''
    pane.scrollTop=0
  }
  function exportFile() {
    error=message=''
    try {
      const contents=exportAppearance(prefs)
      const link=document.createElement('a')
      link.href=URL.createObjectURL(new Blob([contents],{type:'application/json'}))
      link.download='fieldwork-'+prefs.theme+'-appearance.json'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),10000)
    } catch(e) {error=e instanceof Error?e.message:'Could not export appearance.'}
  }
  async function importFile(file:HTMLInputElement) {
    const selected=file.files?.[0]
    if (!selected) return
    file.value=''
    reading=true
    error=message=''
    try {
      if (selected.size>MAX_BYTES) throw new Error('Choose a JSON file no larger than 16 KiB.')
      const value=parseAppearance(await selected.text())
      if (closed) return
      prefs=value
      message='Previewing '+themes[value.theme].name+' · '+value.preset+'. Apply to save or Cancel to discard.'
    } catch(e) { error=e instanceof Error?e.message:'Could not open this file.' }
    finally { reading=false }
  }
  function original() {
    error=message=''
    try {
      prefs=legacyAppearance(prefs)
      message='Previewing '+themes[prefs.theme].name+' in '+prefs.mode+' mode. Apply to save.'
    } catch(e) {error=e instanceof Error?e.message:'Could not read original theme.'}
  }
</script>

<div class="sections" role="group" aria-label="Appearance sections">
  {#each sections as [name,Icon]}
    <button aria-pressed={section===name} disabled={reading} onclick={()=>tab(name)}><Icon size={15}/>{name}</button>
  {/each}
</div>

<div class="options-pane" bind:this={pane}>
  {#if section==='Theme' || section==='Layout'}
    <div class="preview" aria-label="Appearance preview" role="group">
      <div class="question">{section==='Layout'?'How do I set a fixed count?':'How do I start?'}</div>
      <div class="reply">
        <Mark theme={prefs.theme} size={21}/>
        {#if section==='Layout'}
          <p>Use <code>const</code> in JavaScript.</p>
        {:else}
          <p>Run <code>pnpm dev</code> to start the local server.</p>
        {/if}
      </div>
      {#if section==='Layout'}
        <CodeBlock source={'const count = 42'} language="javascript" enabled={prefs.syntaxHighlighting} />
      {/if}
      <div class="mock-input"><span>Ask a follow-up…</span><i><ArrowUp size={17}/></i></div>
    </div>
  {/if}
  {#if section==='Theme'}
    <fieldset>
      <legend>Theme</legend>
      <div class="theme-grid">
        {#each themeIds as id}
          {@const item=themes[id]}
          {@const accent=prefs.custom[id]?.[dark?'dark':'light'] ?? item.colors[prefs.accents[id]][dark?2:1]}
          <button aria-pressed={id===prefs.theme} aria-label={item.name} onclick={()=>selectTheme(id)}>
            <span class="mini" data-theme={id} data-mode={dark?'dark':'light'} aria-hidden="true" style:--accent={accent}>
              <span class="mini-rail"><i></i><i></i><i></i></span>
              <span class="mini-main"><i></i><i></i><i></i><b></b></span>
            </span>
            <span class="label"><span style:color={accent}><Mark theme={id} size={16}/></span>{item.name}
              {#if id===prefs.theme}<Check size={15}/>{/if}
            </span>
          </button>
        {/each}
      </div>
    </fieldset>
    <fieldset>
      <legend>Color mode</legend>
      <div class="segments">
        {#each modes as [value,Icon]}
          <button aria-pressed={prefs.mode===value} onclick={()=>prefs.mode=value}><Icon size={16}/>{value[0].toUpperCase()+value.slice(1)}</button>
        {/each}
      </div>
    </fieldset>
    <fieldset>
      <legend>Accent <span>{prefs.custom[prefs.theme]?'Custom':colors[chosen][0]}</span></legend>
      <div class="swatches">
        {#each colors as pair,i}
          {@const enabled=!prefs.custom[prefs.theme] && chosen===i}
          <button aria-pressed={enabled} aria-label={pair[0]} title={pair[0]} onclick={()=>swatch(i)}>
            <i style:background={pair[dark?2:1]}>{#if enabled}<Check size={17}/>{/if}</i>
          </button>
        {/each}
        <button class="custom" aria-pressed={!!prefs.custom[prefs.theme]} aria-label="Custom accent" title="Custom accent"
          onclick={showCustom}><Pipette size={16}/><span>Custom</span></button>
      </div>
      {#if editor}
        <div class="custom-pair">
          {#each (['light','dark'] as const) as key}
            <div class="pair-item">{key==='light'?'Light':'Dark'} accent
              <span class="hex">
                <input type="color" aria-label={'Choose '+key+' accent'} value={/^#[a-f\d]{6}$/i.test(editor[key])?editor[key]:colors[0][key==='light'?1:2]}
                  oninput={e=>editColor(key,e.currentTarget.value)}/>
                <input type="text" aria-label={key==='light'?'Light accent':'Dark accent'} maxlength="7" spellcheck="false" value={editor[key]}
                  oninput={e=>editColor(key,e.currentTarget.value)}/>
              </span>
            </div>
          {/each}
          {#if invalid}
            <div class="warning" role="alert">{invalid} <button onclick={()=>swatch(0)}>Use {colors[0][0]}</button></div>
          {:else}<p>Both accents meet the 4.5∶1 contrast target.</p>{/if}
        </div>
      {/if}
    </fieldset>
  {:else if section==='Layout'}
    <label class="toggle">Syntax highlighting<input type="checkbox" bind:checked={prefs.syntaxHighlighting}/></label>
    <fieldset>
      <legend>Layout preset {#if edited}<span>Customized</span>{/if}</legend>
      <div class="segments">
        {#each layouts as name}
          <button aria-pressed={prefs.preset===name} onclick={()=>Object.assign(prefs,preset(name))}>{name}</button>
        {/each}
      </div>
    </fieldset>
    <div class="selects">
      <label>Typeface<select bind:value={prefs.typeface}>
        <option value="theme">Theme default</option><option value="sans">Source Sans</option>
        <option value="serif">Source Serif</option><option value="system">System</option>
      </select></label>
      <label>Density<select bind:value={prefs.density}>
        <option value="compact">Compact</option><option value="standard">Standard</option><option value="roomy">Roomy</option>
      </select></label>
    </div>
    <div class="sliders">
      <label>Text size <output>{prefs.fontSize}px</output>
        <input aria-label="Text size" type="range" min="14" max="22" step="1" bind:value={prefs.fontSize}/>
      </label>
      <label>Line spacing <output>{prefs.lineHeight.toFixed(2)}</output>
        <input aria-label="Line spacing" type="range" min="1.35" max="2" step="0.05" bind:value={prefs.lineHeight}/>
      </label>
      <label>Reading width <output>{prefs.width}ch</output>
        <input aria-label="Reading width" type="range" min="52" max="96" step="1" bind:value={prefs.width}/>
      </label>
    </div>
    <fieldset>
      <legend>Corners</legend>
      <div class="segments">
        {#each (['theme','square','round'] as const) as value}
          <button aria-pressed={prefs.corners===value} onclick={()=>prefs.corners=value}>
            <i class={'corner '+value}></i>{value==='theme'?'Default':value==='square'?'Square':'Round'}
          </button>
        {/each}
      </div>
    </fieldset>
    <label class="toggle">Show response metrics<input type="checkbox" bind:checked={prefs.metrics}/></label>
  {:else if section==='Workspace'}
    <h3>Side panels</h3>
    <div class="selects panels">
      <label>History panel<select bind:value={prefs.history}>
        <option value="open">Open</option><option value="collapsed">Collapsed</option>
      </select></label>
      <label>Review panel<select bind:value={prefs.review}>
        <option value="auto">Adaptive</option><option value="sheet">Full screen</option>
      </select></label>
    </div>
    <p>Adaptive review opens beside your chat when there’s room. Narrow screens use a full-screen panel.</p>
    <label class="toggle">Collapse successful reads<input type="checkbox" bind:checked={prefs.collapseReads}/></label>
    <fieldset>
      <legend>Composer shortcuts <span>{prefs.shortcuts.length} of 2</span></legend>
      <p>Pin your most useful commands above the message box.</p>
      <div class="pin-grid">
        {#each pins as item}
          {@const pinned=prefs.shortcuts.includes(item.id)}
          <button aria-pressed={pinned} aria-label={'Pin '+item.name} onclick={()=>pin(item.id)} disabled={!pinned && prefs.shortcuts.length===2}>
            <item.icon size={16}/>{item.name}{#if pinned}<Check size={15}/>{/if}
          </button>
        {/each}
      </div>
    </fieldset>
  {:else}
    <h3>Move your appearance</h3>
    <p>Share a look between browsers. The JSON includes colors, layout, panels and shortcuts. Chats, folder paths and permissions stay private.</p>
    <input hidden type="file" aria-label="Appearance file" accept="application/json,.json" bind:this={file} onchange={e=>importFile(e.currentTarget)}/>
    <div class="transfer-list">
      <button disabled={reading} aria-label="Import JSON" onclick={()=>file?.click()}>
        <Upload size={19}/><span>Import JSON<small>Preview a file up to 16 KiB</small></span><ChevronRight size={16}/>
      </button>
      <button disabled={reading} aria-label="Export JSON" onclick={exportFile}>
        <Download size={19}/><span>Export JSON<small>Download the current preview</small></span><ChevronRight size={16}/>
      </button>
      <button disabled={reading} aria-label="Use original playground theme" onclick={original}>
        <PanelsTopLeft size={19}/><span>Use original playground theme<small>Preview the classic interface’s theme and mode</small></span><ChevronRight size={16}/>
      </button>
    </div>
    {#if error}<div class="warning" role="alert">{error}</div>{/if}
    {#if message}<p class="notice" role="status">{message}</p>{/if}
    <div class="summary">
      <SwatchBook size={18}/><strong>{themes[prefs.theme].name}</strong> · {prefs.mode} · {prefs.preset}
      <span>{prefs.fontSize}px · {prefs.width}ch</span>
    </div>
  {/if}
</div>
<footer>
  <button onclick={reset} disabled={reading}><RotateCcw size={15}/>Reset</button>
  <button onclick={cancel}>Cancel</button>
  <button class="apply" disabled={reading || !!invalid} onclick={apply}>Apply</button>
</footer>

<style>
  button, .label, .label span, .swatches, .swatches i, .reply, .mock-input, .mock-input i, footer, .summary, .toggle {
    display:flex;align-items:center;gap:7px
  }
  button {justify-content:center;min-height:38px;border-radius:9px;color:var(--text);font-size:15px}
  button:hover:enabled {background:var(--hover)}
  button :global(svg),.reply :global(svg) {flex:none}
  .sections {display:flex;gap:6px;padding:0 var(--panel-pad) 10px;border-bottom:1px solid var(--line)}
  .sections button {color:var(--muted);flex:1;font-weight:520;gap:6px}
  .sections button[aria-pressed=true],.pin-grid button[aria-pressed=true] {color:var(--text);background:var(--tint);font-weight:630}
  .sections button[aria-pressed=true] :global(svg),.pin-grid button[aria-pressed=true] :global(svg) {color:var(--accent)}
  .options-pane {flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;padding:18px var(--panel-pad) 26px}
  .preview {padding:15px;display:grid;grid-template-columns:minmax(0,1fr);gap:12px;background:var(--bg);border:1px solid var(--line);border-radius:var(--radius);font:var(--font-size)/var(--leading) var(--reading-face)}
  .question {justify-self:end;padding:4px 13px;background:var(--bubble,var(--tint));border-radius:var(--radius)}
  .reply {align-items:baseline;gap:10px;color:var(--accent)}
  .reply :global(svg) {align-self:flex-start;margin-top:3px}
  .reply p {color:var(--text);font:inherit}
  .reply code {font: .86em var(--mono);border:1px solid var(--line);background:var(--side);border-radius:5px;padding:1px 4px;white-space:nowrap}
  .mock-input {padding:5px 7px 5px 13px;color:var(--muted);font:14px 'Source Sans',sans-serif;background:var(--surface);border:1px solid var(--line);border-radius:var(--editor-corner);justify-content:space-between}
  .mock-input i {width:25px;height:25px;border-radius:var(--radius);justify-content:center;background:var(--accent);color:var(--on-accent);outline:1px solid var(--accent);outline-offset:2px}
  h3, legend, label {font-weight:600;font-size:16px}
  h3 {margin:0 0 10px;font-size:18px}
  p,small {color:var(--muted);font-size:14px;font-weight:400}
  fieldset {border:0;margin:21px 0 0;padding:0;min-width:0}
  legend {padding:0 0 9px}
  legend span,output {font-size:14px;font-weight:450;color:var(--muted);margin-left:7px;font-variant-numeric:tabular-nums}
  .theme-grid,.selects,.pin-grid,.custom-pair {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
  .theme-grid button {display:block;overflow:hidden;border:1px solid var(--line);border-radius:12px;text-align:left}
  .theme-grid button[aria-pressed=true],.pin-grid button[aria-pressed=true] {border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
  .theme-grid button:hover {border-color:var(--muted)}
  .label {font-weight:600;font-size:14px;padding:6px 10px}
  .label > :global(svg),.pin-grid button :global(svg + svg) {margin-left:auto;color:var(--accent)}
  .mini {display:flex;height:58px;background:var(--bg);border-bottom:1px solid var(--line)}
  .mini i,.mini b {display:block;border-radius:4px}
  .mini i {height:3px;background:var(--muted);opacity:.42}
  .mini-rail {display:grid;align-content:start;width:25%;gap:6px;padding:10px 6px;background:var(--side);border-right:1px solid var(--line)}
  .mini-rail i:first-child {height:6px;background:var(--accent);opacity:1}
  .mini-rail i:last-child,.mini-main i:nth-child(3) {width:60%}
  .mini-main {display:grid;flex:1;gap:4px;padding:6px 11%}
  .mini-main i:first-child {height:9px;margin-left:auto;width:55%;background:var(--tint);opacity:1}
  .mini-main b {border:1px solid var(--line);border-radius:5px;background:var(--surface);padding:2px}
  .mini-main b::after {content:'';display:block;width:6px;height:6px;background:var(--accent);border-radius:50%;margin-left:auto}
  [data-theme=github-copilot] .mini-main i:first-child {margin-left:0;background:var(--text);height:5px;width:78%}
  .segments {display:flex;align-items:center;gap:4px;background:var(--side);padding:3px;border-radius:12px;border:1px solid var(--line)}
  .segments button {color:var(--muted);flex:1}
  .segments button[aria-pressed=true] {color:var(--text);background:var(--surface);box-shadow:0 1px 4px #0002;font-weight:600}
  .swatches {gap:7px}
  .swatches button {min-width:42px;height:42px;border-radius:50%}
  .swatches i {width:32px;height:32px;justify-content:center;border-radius:50%;color:var(--on-accent)}
  .swatches [aria-pressed=true] i {outline:2px solid var(--accent);outline-offset:3px}
  .swatches .custom {margin-left:auto;border:1px solid var(--line);border-radius:10px;padding:0 11px}
  .swatches .custom[aria-pressed=true] {border-color:var(--accent)}
  .custom-pair {margin-top:10px}
  .pair-item {font-weight:560;font-size:14px}
  .hex {display:flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:10px;margin-top:4px;padding:4px}
  .custom-pair .hex input[type] {margin:0;min-width:0;padding:0;height:32px;border:none;background:none;font:14px var(--mono)}
  .custom-pair .hex input[type=color] {width:32px;flex-shrink:0;cursor:pointer}
  .custom-pair p,.custom-pair .warning {grid-column:1/-1}
  .warning,.notice {margin-top:10px;padding:10px;border:1px solid var(--line);border-radius:9px;font-size:14px;background:var(--side);color:var(--text)}
  .warning {border-left:3px solid #c36742}
  .warning button {color:var(--text);text-decoration:underline;font-weight:580}
  .selects,.sliders {margin-top:18px}
  .panels {margin:8px 0 12px}
  select {display:block;font-size:15px;font-weight:400;background:var(--bg);color:var(--text);border:1px solid var(--line);padding:8px;min-height:42px;width:100%;margin-top:6px;border-radius:10px}
  .sliders {display:grid;gap:10px}
  output {float:right}
  input[type=range] {display:block;width:100%;height:28px;accent-color:var(--accent);margin:0;cursor:pointer}
  .toggle {justify-content:space-between;margin-top:14px;min-height:44px}
  .options-pane .toggle input[type=checkbox] {padding:0;width:19px;height:19px;margin:0 4px;accent-color:var(--accent)}
  .corner {width:14px;height:14px;border-top:2px solid currentColor;border-left:2px solid currentColor;border-top-left-radius:5px}
  .corner.square {border-radius:1px}
  .corner.round {border-radius:12px 0 0}
  .pin-grid {margin-top:12px}
  .pin-grid button {border:1px solid var(--line);padding:8px 10px;justify-content:start}
  .transfer-list {display:grid;gap:10px;margin:18px 0}
  .transfer-list button {text-align:left;gap:13px;border:1px solid var(--line);padding:15px;justify-content:start;font-size:16px;font-weight:600}
  .transfer-list :global(svg:first-child),.summary :global(svg) {color:var(--accent)}
  .transfer-list :global(svg:last-child) {margin-left:auto;color:var(--muted)}
  .transfer-list small {display:block}
  .summary {margin-top:20px;background:var(--side);font-size:14px;padding:12px;border-radius:11px;flex-wrap:wrap}
  .summary span {color:var(--muted);margin-left:auto}
  footer {border-top:1px solid var(--line);padding:12px var(--panel-pad) max(12px,env(safe-area-inset-bottom));justify-content:end;gap:8px}
  footer button {padding:9px 14px;font-weight:560}
  footer button:first-child {margin-right:auto;padding-inline:5px}
  .apply,.apply:hover:enabled {background:var(--accent);color:var(--on-accent);min-width:90px}
  @media(pointer:coarse) {button,.swatches button,select {min-width:44px;min-height:44px}}
  @media(max-width:485px) {
    .sections button {font-size:14px;padding-inline:4px}
    .sections button :global(svg),.corner {display:none}
    .theme-grid,.selects,.pin-grid {gap:8px}
    .selects label, .pin-grid button {font-size:14px}
    .label {gap:4px;font-size:13px;padding:7px 5px}
    .segments button {font-size:14px;gap:4px}
    .preview {padding:12px;gap:8px}
    .mini {height:48px}
    .mini-main {gap:3px}
    .pin-grid button {position:relative;padding:7px}
  }
  @media(max-width:380px) {
    .sections {gap:2px}
    .sections button,.segments button {font-size:13px}
    .segments button :global(svg),.swatches .custom span {display:none}
    .theme-grid .label > :global(svg) {display:none}
    footer button {padding-inline:9px}
  }
</style>

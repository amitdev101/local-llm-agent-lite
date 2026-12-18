<script lang="ts">
  import { Check, Monitor, Sun, Moon, RotateCcw } from '@lucide/svelte'
  import { themes, themeIds, layouts, defaults, type Prefs } from './preferences'
  import Mark from './Mark.svelte'
  let { prefs = $bindable(), dark, cancel, apply }: {
    prefs: Prefs; dark: boolean; cancel: () => void; apply: () => void
  } = $props()
  const modes = [['system', Monitor], ['light', Sun], ['dark', Moon]] as const
  let colors = $derived(themes[prefs.theme].colors)
  let chosen = $derived(prefs.accents[prefs.theme])
</script>

<fieldset class="themes">
  <legend>Theme</legend>
  <div class="grid">
    {#each themeIds as id}
      {@const item = themes[id]}
      {@const color = item.colors[prefs.accents[id]][dark?2:1]}
      <button aria-label={item.name} aria-pressed={prefs.theme===id} onclick={() => prefs.theme=id}>
        <div class="mini" data-theme={id} data-mode={dark?'dark':'light'} style:--accent={color} aria-hidden="true">
          <div class="rail"><i></i><i></i><i></i></div>
          <div class="pane"><i></i><i></i><i></i><div></div></div>
        </div>
        <div class="name">
          <span style:color={id==='github-copilot'?'var(--text)':color}><Mark theme={id} size={17}/></span>{item.name}
          {#if prefs.theme===id}<Check size={15}/>{/if}
        </div>
      </button>
    {/each}
  </div>
</fieldset>
<div class="sample">
  <div>What’s the first step?</div>
  <p class="prose">Start with the smallest example and see what changes.</p>
</div>
<fieldset>
  <legend>Color mode</legend>
  <div class="group">
    {#each modes as [mode, Icon]}
      <button aria-pressed={prefs.mode === mode} onclick={() => prefs.mode = mode}><Icon size={17}/>{mode[0].toUpperCase()+mode.slice(1)}</button>
    {/each}
  </div>
</fieldset>
<fieldset>
  <legend>Accent <span>{colors[chosen][0]}</span></legend>
  <div class="colors">
    {#each colors as color,i}
      <button aria-label={color[0]} title={color[0]} aria-pressed={chosen === i} style:background={color[dark ? 2 : 1]} onclick={() => prefs.accents[prefs.theme]=i}>
        {#if chosen === i}<Check size={17}/>{/if}
      </button>
    {/each}
  </div>
</fieldset>
<fieldset>
  <legend>Layout</legend>
  <div class="group">
    {#each layouts as preset}
      <button aria-pressed={prefs.preset === preset} onclick={() => prefs.preset = preset}>{preset}</button>
    {/each}
  </div>
</fieldset>
<label>Text size <span>{prefs.fontSize}px</span>
  <input type="range" min="14" max="22" step="1" bind:value={prefs.fontSize}/>
</label>
<footer>
  <button class="row" onclick={() => prefs = defaults()}><RotateCcw size={15}/> Reset</button>
  <button class="row" onclick={cancel}>Cancel</button>
  <button class="apply" onclick={apply}>Apply</button>
</footer>

<style>
  .themes {margin:0 0 16px}
  .grid {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
  .grid button {display:block;overflow:hidden;border:1px solid var(--line);border-radius:11px}
  .grid button:hover {border-color:var(--muted)}
  .grid button[aria-pressed=true] {border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
  .name {display:flex;align-items:center;gap:7px;padding:7px 9px;font-size:14px;font-weight:600}
  .name span {display:flex;margin:0}
  .name > :global(svg) {margin-left:auto;color:var(--accent)}
  .mini {display:flex;background:var(--bg);height:60px;border-bottom:1px solid var(--line)}
  .rail {width:24%;padding:10px 5px;border-right:1px solid var(--line);background:var(--side)}
  .mini i {display:block;height:3px;border-radius:4px;background:var(--muted);opacity:.38}
  .rail i {margin-bottom:6px}
  .rail i:first-child {height:6px;background:var(--accent);opacity:.85}
  .rail i:last-child,.pane i:nth-child(3) {width:62%}
  .pane {flex:1;padding:8px 12%;display:flex;flex-direction:column;gap:4px}
  .pane i:first-child {height:9px;margin:0 0 3px auto;width:55%;opacity:1;background:var(--tint)}
  .pane div {display:flex;align-items:center;justify-content:end;margin-top:auto;border:1px solid var(--line);border-radius:5px;height:13px;background:var(--surface);padding-right:3px}
  .pane div::after {content:"";background:var(--accent);width:7px;height:7px;border-radius:50%}
  [data-theme=chatgpt] .pane div {border-radius:10px}
  [data-theme=claude] .pane div::after,[data-theme=github-copilot] .pane div::after {border-radius:2px}
  [data-theme=github-copilot] .pane i:first-child {margin-left:0;width:75%;height:5px;background:var(--text)}
  [data-theme=github-copilot] .pane {padding-inline:8%}
  .sample { background:var(--bg);border:1px solid var(--line);border-radius:var(--radius);padding:12px;display:grid;gap:6px }
  .sample div {font-size:var(--font-size);justify-self:end;background:var(--tint);padding:6px 12px;border-radius:var(--radius);color:var(--accent)}
  .sample p { margin:0 }
  fieldset,label { display:block;border:0;margin:16px 0 0;padding:0;min-width:0 }
  legend,label {font-weight:600}
  legend {padding:0 0 9px}
  span {font-weight:400;color:var(--muted);margin-left:10px}
  .group,.colors,footer {display:flex;align-items:center;gap:5px}
  .group {background:var(--side);border:1px solid var(--line);border-radius:11px;padding:3px}
  button {display:flex;align-items:center;justify-content:center;gap:6px;border-radius:8px}
  .group button {font-size:15px;text-transform:capitalize;flex:1;min-height:40px;color:var(--muted)}
  .group button[aria-pressed=true] {background:var(--surface);box-shadow:0 1px 4px #0001;color:var(--text);font-weight:600}
  .colors {gap:16px;padding:3px}
  .colors button {border-radius:50%;width:33px;height:33px;color:var(--on-accent)}
  .colors button[aria-pressed=true] {outline:2px solid var(--accent);outline-offset:3px}
  input {display:block;width:100%;margin:12px 0 0;accent-color:var(--accent)}
  footer {position:sticky;bottom:0;background:var(--surface);margin-top:18px;justify-content:end;border-top:1px solid var(--line);padding:12px 0 max(12px,env(safe-area-inset-bottom))}
  footer button:first-child { margin-right:auto }
  .apply {background:var(--accent);color:var(--on-accent);font-weight:600;padding:10px 20px}
  @media(max-width:440px){.group button {font-size:13px;gap:2px} .group button :global(svg){display:none} .apply{padding-inline:12px}}
  @media(max-width:400px){
    .name {font-size:13px;gap:4px;padding:8px 5px}
    .mini {height:52px}
    .pane {padding-block:5px}
    .grid {gap:7px}
  }
  @media(max-height:710px){
    fieldset,label{margin-top:12px}
    .mini{height:45px}
    .pane {padding-block:4px;gap:2px}
    .sample{padding:8px;gap:3px}
    footer{margin-top:12px;padding-top:10px}
  }
</style>

<script lang="ts">
  import { Copy, Check } from '@lucide/svelte'
  import { swatches } from './fixtures'
  let { copy }: { copy: (value: string) => void } = $props()
  let picked = $state('')
  // Reproducible, irregular ridge lines and evergreen silhouettes.
  let seed = 205
  function noise() { seed = seed * 16807 % 2147483647; return seed / 2147483647 }
  function ridge(points: number[], rough: number) {
    const heights: number[] = []
    for (let x=0; x<=960; x++) {
      const i = Math.min(points.length-2, Math.floor(x/40))
      const y = points[i] + (points[i+1] - points[i]) * (x-i*40) / 40
      heights.push(Math.round(y + rough * (Math.sin(x*.22) + .55*Math.sin(x*.47) + (noise()-.5)*1.8)))
    }
    return { d: 'M0 230 ' + heights.map((h,x) => x + ' ' + h).join(' ') + ' 960 230Z', heights }
  }
  const distant = ridge([57,55,64,43,62,63,79,69,45,75,94,88,108,101,102,92,86,89,73,59,72,52,68,48,27], 1.9)
  const peaks = ridge([28,62,82,98,81,102,86,116,97,76,101,124,112,131,119,99,108,96,109,92,97,82,79,64,65], 1.35)
  const mist = ridge([91,83,99,106,114,130,124,143,139,148,147,136,135,122,138,124,115,118,103,95,83,75,56,44,51], .85)
  const mid = ridge([71,90,95,110,130,141,135,152,156,163,160,171,164,168,152,151,140,135,130,110,94,102,91,99,80], .7)
  const near = ridge([102,128,139,142,161,166,171,180,185,189,201,199,204,187,176,172,160,159,147,146,133,129,115,108,90], .5)
  const front = ridge([137,149,156,175,190,189,207,210,217,233,231,224,227,213,204,202,181,184,178,168,151,144,153,134,120], .6)
  function forest(row: typeof mid, size: number) {
    let d = ''
    for(let x=0; x<960; x+=1+Math.floor(noise()*size*.28)) {
      const h=Math.round((.35+noise()*.9)*size*(.4+Math.abs(x-460)/570))
      const y=row.heights[x]+3
      d += 'M'+x+' '+(y-h)+'l'+(h*.18)+' '+h+'h'+(-h*.36)+'z'
    }
    return d
  }
  const forest1 = forest(mid,10)
  const forest2 = forest(near,18)
  const forest3 = forest(front,32)
</script>

<figure aria-label="Alpine Dusk. Choose a color to copy its hex value.">
  <div class="vista">
    <svg viewBox="0 0 960 222" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x2=".1" y2="1">
          <stop stop-color="#f3b797"/><stop offset=".4" stop-color="#ffdaae"/><stop offset="1" stop-color="#fbefd2"/>
        </linearGradient>
        <radialGradient id="glow"><stop stop-color="#fff4be" stop-opacity=".88"/><stop offset="1" stop-color="#ffe3aa" stop-opacity="0"/></radialGradient>
        <linearGradient id="peaks" x2=".95" y2=".12">
          <stop stop-color="#789790"/><stop offset=".58" stop-color="#e7b690"/><stop offset="1" stop-color="#86a39b"/>
        </linearGradient>
        <linearGradient id="mist" x2=".1" y2="1"><stop stop-color="#739491"/><stop offset=".6" stop-color="#c4c6a7"/></linearGradient>
        <linearGradient id="mid" x2=".78" y2=".65"><stop stop-color="#34625d"/><stop offset=".58" stop-color="#7c9e8b"/><stop offset="1" stop-color="#4e7870"/></linearGradient>
        <linearGradient id="near" x2=".2" y2="1"><stop stop-color="#244d4d"/><stop offset=".8" stop-color="#427069"/></linearGradient>
        <path id="fir" d="M0 0 -3 17 -1 16 -6 26 -3 25 -9 38 -5 36 -12 47 -7 45 -15 58 -10 56 -16 69 -9 66 -19 81 -9 78 -21 94 -2 89 -2 103 2 103 2 89 21 94 10 78 18 81 10 67 17 70 8 55 14 58 7 45 11 47 5 36 9 38 3 25 6 26 1 16 3 17Z"/>
      </defs>
      <path fill="url(#sky)" d="M0 0H960V222H0Z"/>
      <ellipse fill="url(#glow)" cx="618" cy="70" rx="320" ry="172"/>
      <circle cx="618" cy="70" r="36" fill="#fff9dc"/>
      <g fill="#fff2cf" opacity=".55">
        <path d="M28 36 130 30 226 38 335 42 178 41Z M678 35 798 25 903 30Z M472 68 606 66 512 71 383 72Z"/>
      </g>
      <path fill="#e1a883" d={distant.d}/>
      <path fill="url(#peaks)" d={peaks.d}/>
      <path fill="url(#mist)" d={mist.d}/>
      <path fill="url(#mid)" d={mid.d + forest1}/>
      <path fill="url(#near)" d={near.d + forest2}/>
      <g fill="#183F3A">
        <path d={front.d + forest3}/>
        {#each [[0,65,1],[20,90,.76],[47,68,1],[79,116,.62],[98,112,.56],[808,116,.55],[835,82,.85],[853,60,1],[874,99,.6],[912,71,.8],[940,28,1.28],[957,54,1]] as [x,y,z]}
          <use href="#fir" transform={'translate('+x+' '+y+') scale('+z+')'}/>
        {/each}
      </g>
      <g fill="none" stroke="#634f3c" stroke-width="1.6" stroke-linecap="round">
        <path d="M401 45q6 -1 9 4q1 -6 9 -7 M435 32q5 0 7 3q2 -5 6 -5 M442 54q4 -1 7 3q1 -4 6 -5"/>
      </g>
    </svg>
    <span class="caption">Alpine Dusk</span>
  </div>
  <div class="swatches">
    {#each swatches as [name,hex], i}
      <button title={'Copy '+name+' '+hex} aria-label={'Copy '+name+' '+hex} onclick={() => { copy(hex); picked = hex }} onmouseleave={() => picked = ''}>
        <span class="paint" style:background={hex} style:color={i < 2 ? 'white' : '#183f3a'}>
          {#if picked === hex}<Check size={16}/>{:else}<Copy size={15}/>{/if}
        </span>
        <b>{name}</b><span class="hex">{hex}</span>
      </button>
    {/each}
  </div>
</figure>

<style>
  figure { margin:16px 0 0;border-radius:var(--radius);overflow:hidden;background:var(--surface);box-shadow:0 0 0 1px var(--line) }
  .vista { position:relative;height:clamp(132px,19vh,197px);max-height:27cqw }
  svg { width:100%;height:100%;display:block }
  .caption { position:absolute;left:4%;bottom:11%;color:white;font:520 clamp(22px,4.5cqw,35px)/1 'Source Serif',serif;letter-spacing:-.04em;text-shadow:0 2px 9px #123b3b66 }
  .swatches { display:flex }
  button { flex:1;min-width:0;text-align:left;padding-bottom:13px }
  button:focus-visible { outline-offset:-3px }
  .paint { display:grid;place-items:center;height:clamp(31px,5vh,56px);margin-bottom:10px }
  .paint :global(svg) { opacity:0 }
  button:hover .paint :global(svg),button:focus-visible .paint :global(svg) { opacity:1 }
  b,.hex { display:block;padding-left:12%;line-height:1.4 }
  b { font-weight:600;font-size:15px }
  .hex { font:12px/1.6 var(--mono);color:var(--muted) }
  @container (max-width: 480px) {
    .vista {height:29cqw;max-height:none}
    .paint {height:30px;margin-bottom:6px}
    button {padding-bottom:7px}
    b,.hex {padding:0;text-align:center}
    b {font-size:clamp(11px,3.8cqw,14px)}
    .hex {font-size:clamp(9px,3cqw,12px)}
  }
</style>

<script lang="ts">
  import type { Theme } from './preferences'
  let { size = 32, theme }: { size?: number; theme: Theme } = $props()
</script>
{#if theme === 'chatgpt'}
  <svg viewBox="0 0 48 48" width={size} height={size} fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="2.8" aria-hidden="true">
    {#each [0,60,120,180,240,300] as angle}
      <path transform={'rotate('+angle+' 24 24)'} d="M24 30.928 12 24V14a12 12 0 0 1 21.78-6.94"/>
    {/each}
  </svg>
{:else if theme === 'claude'}
  <svg viewBox="0 0 48 48" width={size} height={size} fill="currentColor" aria-hidden="true">
    {#each [0,24,42,63,87,112,131,153,178,197,224,242,259,282,313,334] as angle,i}
      <path transform={'rotate('+angle+' 24 24)'} d={i%3===0 ? 'M22 26 21 4Q23 -1 26 3L25 26Z' : i%3===1 ? 'M21 25 23 2 26 3 25 26Z':'M23 26 21 6Q22 3 25 5L26 26Z'}/>
    {/each}
  </svg>
{:else if theme === 'github-copilot'}
  <svg viewBox="0 0 48 48" width={size} height={size} fill="currentColor" aria-hidden="true">
    <path fill-rule="evenodd" d="M24 4Q42 4 42 14V21L46 25V34L41 36Q36 43 24 44Q12 43 7 36L2 34V25L6 21V14Q6 4 24 4ZM10 12Q12 8 20 8Q24 9 21 15Q18 21 12 20Q8 19 10 12ZM38 12Q36 8 28 8Q24 9 27 15Q30 21 36 20Q40 19 38 12ZM10 23V33Q15 40 24 40Q33 40 38 33V23Q28 26 24 16Q20 26 10 23Z"/>
    <rect x="17" y="26" width="3.5" height="8" rx="1.75"/><rect x="27.5" y="26" width="3.5" height="8" rx="1.75"/>
  </svg>
{:else}
<svg viewBox="0 0 36 36" width={size} height={size} fill="currentColor" aria-hidden="true">
  <path d="M2 30 14.9 5.8a3.4 3.4 0 0 1 6 0l1.4 2.6L10.7 30z"/>
  <path d="m14 30 10-18.8 4.3 8.1L22.6 30z" opacity=".79"/>
  <path d="m26 30 4-7.6 4 7.6z" opacity=".58"/>
</svg>
{/if}

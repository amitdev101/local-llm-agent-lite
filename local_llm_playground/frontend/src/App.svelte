<script lang="ts">
  import { tick, onDestroy } from 'svelte'
  import { Dialog } from 'bits-ui'
  import {
    PanelLeft, SquarePen, Search, MessageSquare, CodeXml, GitPullRequest, Pin, PinOff,
    ChevronDown, Settings as Gear, Moon, Sun, X, Check, Copy, ArrowUp, ArrowDown, Play,
    Pencil, Plus, ListPlus, Square, Send, FlaskConical, FileCode,
    Folder, LoaderCircle, ChevronRight, BookOpen, ListChecks, RotateCcw, CircleAlert,
    CornerDownLeft, TextCursorInput, List, Palette as Swatch, Sparkles
  } from '@lucide/svelte'
  import Mark from './Mark.svelte'
  import Palette from './Palette.svelte'
  import Settings from './Settings.svelte'
  import Review from './Review.svelte'
  import { chat, fixtures, models, decisions, plan, swatches, paletteCSS, sampleReply, type Chat, type Decision, type Turn } from './fixtures'
  import { restore, persist, copyPrefs, themes } from './preferences'

  type Sheet = 'search' | 'settings' | 'demo' | 'model' | 'prompts' | 'queue' | 'context' | 'nav' | 'diff'
  const system = window.matchMedia('(prefers-color-scheme: dark)')
  let prefersDark = $state(system.matches)
  let width = $state(window.innerWidth)
  let saved = restore()
  let prefs = $state(copyPrefs(saved))
  let theme = $derived(themes[prefs.theme])
  let color = $derived(theme.colors[prefs.accents[prefs.theme]])
  let dark = $derived(prefs.mode === 'system' ? prefersDark : prefs.mode === 'dark')
  let chats = $state(fixtures())
  let id = $state('alpine')
  let active = $derived(chats.find(c => c.id === id)!)
  let collapsed = $state(false)
  let review = $state(false)
  let decision = $state<Decision>('pending')
  let sheet = $state<Sheet>('demo')
  let open = $state(false)
  let query = $state('')
  let model = $state(models[0])
  let running = $state('')
  let loading = $state(false)
  let editing = $state(0)
  let editText = $state('')
  let toast = $state('')
  let transcript: HTMLElement
  let composer: HTMLTextAreaElement
  let nearEnd = $state(true)
  let timer: ReturnType<typeof setInterval>
  let noticeTimer: ReturnType<typeof setTimeout>
  let loadingTimer: ReturnType<typeof setTimeout>
  let lastFocus: HTMLElement | null
  let inlineReview = $derived(id === 'review' && review && width >= 960)
  let sidebar = $derived(width >= 800 && !collapsed && !(inlineReview && width < 1220))
  let busy = $derived(running === id)
  let blocked = $derived(loading || Boolean(running && !busy))
  let queued = $derived(active.queue.length > 0 || busy)
  let context = $derived(id === 'long' ? 87 : Math.min(95,(active.prompt ? 12 : 0) + active.turns.length * 3))
  const titles = {search:'Search chats',settings:'Appearance',demo:'Preview scenarios',model:'Choose a sample model',prompts:'Insert a prompt',queue:'Edit queued prompt',context:'Context usage',nav:'Conversations',diff:'Review changes'}
  const prompts = ['Turn this palette into CSS variables.', 'Suggest accessible color combinations.', 'Plan a small weekend project.', 'Which edge cases should I test?']
  const examples = [
    ['alpine', 'Chat · Paused queue', MessageSquare], ['code','Coding · Read-only plan', CodeXml],
    ['review','Review · Proposed change', GitPullRequest], ['settings','Settings · Appearance',Swatch],
    ['new','Empty conversation',SquarePen], ['loading','Model loading',LoaderCircle],
    ['stream','Streaming reply', Sparkles], ['error','Failed response',CircleAlert],
    ['long','Long conversation · 500 turns',List]
  ] as const

  function notify(message: string) {
    toast = message
    clearTimeout(noticeTimer)
    noticeTimer = setTimeout(() => toast = '', 2450)
  }
  function systemChange() { prefersDark = system.matches }
  system.addEventListener('change',systemChange)
  onDestroy(() => {
    system.removeEventListener('change',systemChange)
    clearTimeout(noticeTimer); clearTimeout(loadingTimer); clearInterval(timer)
  })
  function show(which: Sheet) {
    if (!open) lastFocus = document.activeElement as HTMLElement
    toast = ''
    query = ''
    sheet = which
    open = true
    if (which === 'search' || which === 'queue') tick().then(() => document.getElementById('first-field')?.focus())
  }
  function dismiss() {
    if (sheet === 'settings') prefs = copyPrefs(saved)
    open = false
    tick().then(() => lastFocus?.isConnected && lastFocus.focus({preventScroll:true}))
  }
  function apply() {
    saved = copyPrefs(prefs)
    notify(persist(saved) ? 'Appearance saved' : 'Applied for this session only')
    dismiss()
  }
  function toggleTheme() {
    prefs.mode = dark ? 'light' : 'dark'
    saved = copyPrefs(prefs)
    if (!persist(saved)) notify('Applied for this session only')
  }
  async function copy(text: string) {
    try { await navigator.clipboard.writeText(text); notify('Copied to clipboard') }
    catch { notify('Clipboard unavailable. Select the text to copy it.') }
  }
  async function bottom() {
    await tick()
    transcript.scrollTop = transcript.scrollHeight
    nearEnd = true
  }
  const positions = new Map<string,number>()
  async function select(target: string) {
    if (transcript) positions.set(id,transcript.scrollTop)
    if (open) dismiss()
    id = target
    review = target === 'review'
    await tick()
    transcript.scrollTop = positions.get(id) ?? (id === 'long' ? transcript.scrollHeight : 0)
    checkScroll()
    if (review && width < 960) { review = false; show('diff') }
  }
  function toggleNav() {
    if (width < 800 || (inlineReview && width < 1220)) show('nav')
    else collapsed = !collapsed
  }
  async function fresh() {
    const c = chat('new-'+Date.now(),'New chat')
    chats.unshift(c)
    await select(c.id)
    if (width >= 800) composer.focus()
  }
  function revealReview() { if(width < 960) show('diff'); else review = true }
  function add(text: string) {
    active.draft += (active.draft ? '\n' : '') + text
    if (open) dismiss()
    tick().then(() => composer.focus())
  }
  function addNote(text: string) {
    active.draft += (active.draft ? '\n' : '') + text
    notify('Note added to draft')
  }
  function checkScroll() { nearEnd = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 54 }
  function simulate(c: Chat, prompt: string, retry = false) {
    if (running || loading) return
    running = c.id
    if (!c.prompt && !c.turns.length) c.title = prompt.slice(0,40)
    const turn: Turn = {prompt,reply:'',state:'writing',model}
    if (retry) c.turns[c.turns.length-1] = turn
    else c.turns.push(turn)
    const row = c.turns.at(-1)!
    const answer = sampleReply(c.id,prompt)
    let index = 0
    bottom()
    timer = setInterval(() => {
      index += 3
      row.reply = answer.slice(0,index)
      if (nearEnd && id === c.id) bottom()
      if (index >= answer.length) {
        clearInterval(timer)
        row.state = undefined
        running = ''
        if (c.queue.length && !(open && sheet === 'queue' && id === c.id)) simulate(c,c.queue.shift()!)
      }
    },100)
  }
  function stop() {
    if (!busy) return
    clearInterval(timer)
    active.turns.at(-1)!.state = 'stopped'
    running = ''
    notify('Reply stopped' + (active.queue.length ? ' · Queue paused' : ''))
  }
  function submit() {
    const prompt = active.draft.trim()
    if (blocked || !prompt) return
    if (queued) {
      active.queue.push(prompt)
      notify('Prompt queued')
    } else simulate(active,prompt)
    active.draft = ''
    tick().then(() => composer.focus())
  }
  function openEditor(i: number) {
    editing = i
    editText = active.queue[i]
    show('queue')
  }
  function saveEdit() {
    if (!editText.trim()) return
    active.queue[editing] = editText.trim()
    dismiss()
  }
  function keyboard(event: KeyboardEvent) {
    if (event.isComposing || event.repeat || event.defaultPrevented || open) return
    if (event.ctrlKey || event.metaKey) {
      if (event.key.toLowerCase()==='k') {event.preventDefault(); show('search')}
      if (event.shiftKey && event.key.toLowerCase()==='x' && busy) {event.preventDefault();stop()}
    } else if (event.key === 'Escape') review = false
  }
  async function scenario(key: string) {
    if (key === 'settings') {show('settings');return}
    if (key === 'new') {await fresh();return}
    if (key === 'review') decision = 'pending'
    if (key === 'alpine' && !running) {
      const a = chats.find(c => c.id === 'alpine')!
      if (!a.queue.length) a.queue.push(prompts[0])
    }
    if (['loading','stream','error','long'].includes(key)) {
      if (key !== 'long' || !chats.some(c => c.id === 'long')) {
        const c = chat(key === 'long' ? key : key+Date.now(), {loading:'Model loading',stream:'Streaming demo',error:'Interrupted answer',long:'Conversation archive'}[key]!)
        if (key === 'long') c.turns = Array.from({length:500},(_,i)=>({prompt:'Field note '+(i+1), reply:sampleReply('code','')}))
        if (key === 'error') c.turns.push({prompt:prompts[3], reply:'I’d test three inputs first.',state:'error'})
        chats.unshift(c)
        await select(c.id)
      } else await select('long')
      if (key === 'loading') {
        loading = true
        loadingTimer = setTimeout(() => {loading=false;notify('Sample model ready')},3400)
      }
      if (key === 'stream') simulate(active,prompts[2])
      return
    }
    await select(key)
  }
</script>

<svelte:window bind:innerWidth={width} onkeydown={keyboard}/>

{#snippet navigation()}
  <nav aria-label="Chat history">
    <div class="brand">
      <span class="logo"><Mark theme={prefs.theme}/></span>{theme.brand}
      <button class="icon" aria-label="Collapse sidebar" title="Collapse sidebar" onclick={() => open ? dismiss() : toggleNav()}><PanelLeft size={18}/></button>
    </div>
    <button class="new row" onclick={fresh}>
      {#if prefs.theme === 'claude' || prefs.theme === 'github-copilot'}<Plus size={17}/>{:else}<SquarePen size={17}/>{/if}
      {prefs.theme === 'github-copilot' ? 'New conversation' : 'New chat'}
    </button>
    <button class="row search" onclick={() => show('search')}><Search size={17}/> Search chats <kbd>Ctrl K</kbd></button>
    <div class="history">
      {#each [true,false] as pinned}
        {@const group = chats.filter(c => c.pinned === pinned)}
        {#if group.length}
          <h2>{#if pinned}<Pin size={13}/>Pinned{:else if prefs.theme==='github-copilot'}Conversations{:else if prefs.theme==='chatgpt'}Your chats{:else}Recent{/if}</h2>
          {#each group as c (c.id)}
            <button class="row item" aria-current={id === c.id ? 'page' : undefined} onclick={() => select(c.id)}>
              {#if c.id === 'code'}<CodeXml size={17}/>{:else if c.id === 'review'}<GitPullRequest size={17}/>{:else}<MessageSquare size={16}/>{/if}
              <span>{c.title}</span>
              {#if c.id === running}<LoaderCircle class="spin" size={14}/>{:else if c.id==='review' && decision==='pending'}<i title="Needs review"></i>{/if}
            </button>
          {/each}
        {/if}
      {/each}
    </div>
    <div class="sidefoot">
      <button class="row" onclick={() => show('settings')}><Gear size={18}/>Settings</button>
      <button class="icon" aria-label={dark ? 'Use light mode' : 'Use dark mode'} onclick={toggleTheme}>
        {#if dark}<Sun size={18}/>{:else}<Moon size={18}/>{/if}
      </button>
    </div>
  </nav>
{/snippet}

{#snippet diff()}
  <Review status={decision} decide={v => decision=v} {addNote} close={() => open ? dismiss() : review=false}/>
{/snippet}

{#snippet author(name:string)}
  <div class="author"><span class="logo"><Mark theme={prefs.theme}/></span><strong>{name}</strong></div>
{/snippet}

{#snippet user(text:string)}
  <div class="bubble">{text}</div>
{/snippet}

<div class="workspace" data-mode={dark?'dark':'light'} data-preset={prefs.preset} data-theme={prefs.theme}
  style:--accent={color[dark?2:1]} style:--font-size={prefs.fontSize+'px'}>
  {#if sidebar}{@render navigation()}{/if}
  <main>
    <header class="bar">
      {#if !sidebar}<button class="icon" onclick={toggleNav} aria-label="Open sidebar"><PanelLeft size={19}/></button>{/if}
      <h1>{active.title}</h1>
      <button class="icon pin" aria-label={active.pinned?'Unpin chat':'Pin chat'} title={active.pinned?'Unpin chat':'Pin chat'} onclick={() => active.pinned=!active.pinned}>
        {#if active.pinned}<PinOff size={15}/>{:else}<Pin size={15}/>{/if}
      </button>
      <button class="row demo" title="Preview scenarios" onclick={() => show('demo')}><FlaskConical size={15}/>Demo<ChevronDown size={14}/></button>
      <button class="row theme-trigger" aria-label="Appearance settings" title="Change theme" onclick={() => show('settings')}>
        <Swatch size={17}/><span>{theme.name}</span>
      </button>
    </header>
    <section class="transcript" aria-label="Conversation" bind:this={transcript} onscroll={checkScroll}>
      <div class="read">
        {#if !active.prompt && !active.turns.length}
          <div class="empty">
            {#if loading}<LoaderCircle class="spin" size={32}/><h2>Loading {model}…</h2>
              <button class="row" onclick={() => {clearTimeout(loadingTimer);loading=false}}>Cancel load</button>
            {:else}
              <span class="logo"><Mark theme={prefs.theme}/></span>
              <h2>{theme.welcome}</h2>
              <div><button class="row" onclick={() => show('prompts')}><TextCursorInput size={16}/>Insert a prompt</button>
              <button class="row" onclick={() => show('search')}><BookOpen size={16}/>Open recent</button></div>
            {/if}
          </div>
        {:else if active.prompt}
          {@render user(active.prompt)}
          {@render author(models[0])}
          <div class="prose">{active.answer}</div>
          {#if id==='alpine'}
            <Palette {copy}/>
          {:else if id==='code'}
            <section class="steps">
              <h2><ListChecks size={20}/> Implementation plan</h2>
              {#each plan as [title,detail],i}
                <div><span>{i+1}</span><div><b>{title}</b><p>{detail}</p></div></div>
              {/each}
              <button class="row" onclick={() => select('review')}>Review sample change <ChevronRight size={16}/></button>
            </section>
          {:else if id==='review'}
            <button class="proposal" onclick={revealReview}>
              <FileCode size={20}/><span><b>src/parser.py</b><small>{decisions[decision]}</small></span>
              <b class="plus">+2</b> <b class="minus">−1</b><ChevronRight size={15}/>
            </button>
          {/if}
          <div class="tools">
            <button class="icon" title="Copy answer" aria-label="Copy answer" onclick={() => copy(active.answer + (id==='alpine'?'\n'+swatches.map(pair=>pair.join(' ')).join('\n'):id==='code'?'\n'+plan.map(pair=>pair.join(' — ')).join('\n'):''))}><Copy size={16}/></button>
            {#if id==='alpine'}<button class="row" onclick={() => copy(paletteCSS)}><CodeXml size={16}/> Copy CSS</button>{/if}
          </div>
        {/if}
        {#each active.turns as turn,i}
          {@render user(turn.prompt)}
          {@render author(turn.model || models[0])}
          {#if turn.reply.startsWith(':root')}<pre>{turn.reply}</pre>{:else}<div class="prose">{turn.reply}{#if turn.state==='writing'}<i class="caret"></i>{/if}</div>{/if}
          <div class="tools">
            {#if turn.reply}<button class="icon" title="Copy answer" aria-label="Copy answer" onclick={() => copy(turn.reply)}><Copy size={16}/></button>{/if}
            {#if turn.state==='stopped'||turn.state==='error'}
              <span>{turn.state==='error'?'Demo connection lost':'Stopped'}</span>
              {#if i === active.turns.length-1}<button class="row" disabled={!!running||loading} onclick={() => simulate(active, turn.prompt, true)}><RotateCcw size={14}/>Retry</button>{/if}
            {/if}
          </div>
        {/each}
      </div>
    </section>
    <div class="dock">
      {#if !nearEnd}<button class="jump icon" aria-label="Jump to latest" onclick={bottom}><ArrowDown size={17}/></button>{/if}
      {#if running && !busy}<button class="background row" onclick={() => select(running)}>Reply running · Return to chat <ChevronRight size={16}/></button>{/if}
      {#if active.queue.length}
        <div class="queue">
          {#each active.queue as prompt,i}
            <div class="queued">
              {#if !busy && !i}<button class="icon" aria-label="Resume queue" title="Resume queue" disabled={blocked} onclick={() => simulate(active,active.queue.shift()!)}><Play size={14} fill="currentColor"/></button>
              {:else}<ListPlus size={17}/>{/if}
              <b>{i===0&&!busy?'Paused':'Queued'}</b><span title={prompt}>{prompt}</span>
              <button class="icon" aria-label="Edit queued prompt" onclick={() => openEditor(i)}><Pencil size={14}/></button>
              <button class="icon" aria-label="Remove queued prompt" onclick={() => active.queue.splice(i,1)}><X size={16}/></button>
            </div>
          {/each}
        </div>
      {/if}
      <div class="composer">
        <textarea aria-label="Message" placeholder={queued?'Queue a follow-up…':active.prompt || active.turns.length?'Ask a follow-up…':'Ask anything…'} rows="1" bind:this={composer} bind:value={active.draft}
          onkeydown={e => {if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();if(!e.repeat)submit()}}}></textarea>
        <div class="controls">
          <button class="icon insert" aria-label="Insert prompt" title="Insert prompt" onclick={() => show('prompts')}><Plus size={20}/></button>
          <button class="row model" onclick={() => show('model')} disabled={loading||!!running}><span>{model}</span><ChevronDown size={15}/></button>
          {#if id==='code'||id==='review'}
            <span class="scope"><Folder size={15}/>{id==='code'?'Read only':'Ask before changes'}</span>
          {/if}
          <button class="row usage" aria-label="Context usage" onclick={() => show('context')}><i style:--used={context+'%'}></i>{context}%</button>
          {#if busy}<button class="icon stop" title="Stop" aria-label="Stop reply" onclick={stop}><Square size={14} fill="currentColor"/></button>{/if}
          <button class="icon send" title={queued?'Queue prompt':'Send'} aria-label={queued?'Queue prompt':'Send'} disabled={blocked||!active.draft.trim()} onclick={submit}>
            {#if queued}<ListPlus size={19}/><span>Queue</span>{:else if prefs.theme === 'github-copilot'}<Send size={17}/>{:else}<ArrowUp size={21}/>{/if}
          </button>
        </div>
      </div>
      <small class="foot">Simulated responses · No model connected</small>
    </div>
  </main>
  {#if inlineReview}<div class="reviewWrap">{@render diff()}</div>{/if}
  <div class="toast" role="status" class:visible={!!toast}>{toast}</div>
  <Dialog.Root {open} onOpenChange={v => {if(!v) dismiss()}}>
    <Dialog.Overlay class="overlay"/>
    <Dialog.Content class={'sheet '+sheet} onCloseAutoFocus={e=>e.preventDefault()}>
      {#if sheet==='nav' || sheet==='diff'}
        <Dialog.Title class="sr-only">{titles[sheet]}</Dialog.Title>
        {#if sheet==='nav'}{@render navigation()}{:else}{@render diff()}{/if}
      {:else}
        <div class="sheetTop">
          <Dialog.Title>{titles[sheet]}</Dialog.Title>
          <button class="icon" aria-label="Close" onclick={dismiss}><X size={20}/></button>
        </div>
        {#if sheet==='settings'}
          <Settings bind:prefs {dark} cancel={dismiss} {apply}/>
        {:else if sheet==='demo'}
          <p>Explore with sample data. No files or models are accessed.</p>
          {#each examples as [key,label,Icon]}
            <button class="row option" disabled={(!!running||loading)&&['stream','loading'].includes(key)} onclick={() => scenario(key)}><Icon size={17}/>{label}<ChevronRight size={15}/></button>
          {/each}
        {:else if sheet==='search'}
          <input id="first-field" placeholder="Search by chat title" aria-label="Search by chat title" bind:value={query}/>
          {#each chats.filter(c=>c.title.toLowerCase().includes(query.toLowerCase())) as c}
            <button class="row option" onclick={() => select(c.id)}><MessageSquare size={16}/>{c.title}<ChevronRight size={16}/></button>
          {:else}<p>No matching conversations.</p>{/each}
        {:else if sheet==='prompts'}
          {#each prompts as text}
            <button class="row option" onclick={() => add(text)}>{text}<CornerDownLeft size={16}/></button>
          {/each}
        {:else if sheet==='queue'}
          <form onsubmit={e=>{e.preventDefault();saveEdit()}}>
            <textarea id="first-field" rows="4" aria-label="Queued prompt" bind:value={editText}></textarea>
            <button class="row option" disabled={!editText.trim()}>Save changes <Check size={17}/></button>
          </form>
        {:else if sheet==='model'}
          <p>Sample names only. Replies are simulated.</p>
          {#each models as name}
            <button class="row option" onclick={() => {model=name;dismiss()}}>{name}{#if name===model}<Check size={17}/>{/if}</button>
          {/each}
        {:else if sheet==='context'}
          <p>{context}% of 8,192 tokens used · Sample estimate</p>
          <progress max="100" value={context}></progress>
          <p>The model’s context includes your prompt and previous messages. Older turns may be omitted as it fills up.</p>
        {/if}
      {/if}
    </Dialog.Content>
  </Dialog.Root>
</div>

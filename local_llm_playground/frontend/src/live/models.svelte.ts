import { api, problem } from './api'

export type ResponseSettings = {
  system_prompt: string
  thinking: boolean
  lfm_thinking: boolean | null
  temperature: number
  top_p: number
  top_k: number
  min_p: number
  repeat_penalty: number
  seed: number
}

type LoadSettings = { context_size: number; gpu_layers: number; threads: number }
export type Settings = ResponseSettings & LoadSettings & {
  model_path: string
  model_load_profiles?: Record<string, LoadSettings>
  idle_unload_minutes: number
  searxng_url?: string
  searxng_enabled?: boolean
}

type Thinking = {
  thinking_support: 'unknown' | 'supported' | 'unsupported'
  thinking_default: boolean
}
export type LocalModel = Thinking & { path: string; name: string; size: number }
export type Status = Thinking & {
  status: 'not_loaded' | 'loading' | 'unloading' | 'error' | 'ready' | 'generating'
  model_path: string
  active_chat_id: string | null
  agent?: {version:number; access:string; model_instance_id:string|null; active_run_id:string|null; raw_logs?:boolean; reviewable?:('edit_file'|'run_check')[]}
  loaded_settings: Partial<LoadSettings & { model_path: string }>
  error: string
  auto_load_suppressed: boolean
  unloaded_for_idle: boolean
  can_unload: boolean
}

const defaults: Settings = {
  model_path: '', context_size: 8192, gpu_layers: 0,
  threads: Math.max(1, (navigator.hardwareConcurrency || 4) - 2), idle_unload_minutes: 0,
  system_prompt: '', temperature: .15, top_p: .95, top_k: 40, min_p: .05,
  repeat_penalty: 1, seed: -1, thinking: false, lfm_thinking: null
}

function profileKey(path: string) {
  // The backend stores profiles by os.path.normcase(path).
  return /^(?:[a-z]:[\\/]|\\\\)/i.test(path) ? path.replaceAll('/', '\\').toLowerCase() : path
}

function tuning({ context_size, gpu_layers, threads }: LoadSettings) {
  return { context_size, gpu_layers, threads }
}

export class ModelsState {
  initialized = $state(false)
  list = $state.raw<LocalModel[]>([])
  settings = $state.raw<Settings>(defaults)
  status = $state.raw<Status>({
    status: 'not_loaded', model_path: '', loaded_settings: {}, active_chat_id: null,
    error: '', thinking_support: 'unknown', thinking_default: false,
    auto_load_suppressed: false, unloaded_for_idle: false, can_unload: false
  })
  selected = $state('')
  tuning = $state(tuning(defaults))
  private loadId = $state('')
  private releasing = $state(false)
  private connectionError = $state('')
  private settingsError = $state('')
  private discoveryError = $state('')
  private operationError = $state('')
  private poll?: ReturnType<typeof setTimeout>
  private polling = false
  private revision = 0
  private reading = $state(false)

  offline = $derived(!!this.connectionError)
  idle = $derived(this.status.unloaded_for_idle)
  canRetry = $derived(!!(this.connectionError || this.discoveryError || this.settingsError))
  error = $derived([this.connectionError, this.settingsError, this.discoveryError,
    this.operationError || this.status.error].filter(Boolean).join(' '))
  modelName = $derived(this.status.model_path.split(/[\\/]/).pop() || '')
  selectedName = $derived(this.selected.split(/[\\/]/).pop() || '')
  pending = $derived(!!this.selected && this.selected !== this.status.model_path)
  unloading = $derived(this.releasing || this.status.status === 'unloading')
  loading = $derived(!!this.loadId || this.status.status === 'loading' || this.unloading)
  ready = $derived(this.initialized && !this.offline && !this.loading && !!this.selected && !this.pending &&
    (this.status.status === 'ready' || (this.status.status === 'generating' && !this.status.active_chat_id)))
  reload = $derived(!!this.selected && !this.pending &&
    (['context_size', 'gpu_layers', 'threads'] as const).some(key =>
      this.status.loaded_settings[key] !== undefined && this.status.loaded_settings[key] !== this.tuning[key]))
  busy = $derived(this.reading || this.loading || this.status.status === 'generating')

  select(path: string) {
    this.selected = path
    const profile = this.settings.model_load_profiles?.[profileKey(path)]
    const active = path === this.status.model_path ? this.status.loaded_settings : {}
    this.tuning = tuning({ ...this.settings, ...profile, ...active })
    this.operationError = ''
  }

  async refreshSettings() {
    try {
      const settings = await api<Settings>('/api/settings')
      this.settings = { ...defaults, ...settings }
      this.settingsError = ''
    } catch (error) {
      this.settingsError = 'Could not read settings. ' + problem(error)
      throw error
    }
  }

  private async discover() {
    try {
      this.list = await api<LocalModel[]>('/api/models')
      this.discoveryError = ''
    } catch (error) {
      this.discoveryError = 'Could not list models. ' + problem(error)
    }
  }

  async start() {
    this.polling = true
    await this.retry()
  }

  async retry() {
    if (this.reading || this.loadId || this.releasing) return
    this.reading = true
    this.operationError = ''
    const [, , runtime] = await Promise.allSettled([this.discover(), this.refreshSettings(), this.refresh()])
    this.reading = false
    if (!this.polling) return
    const saved = this.list.find(model => model.path === this.settings.model_path)
    if (!this.loading && (!this.selected || (this.selected !== this.status.model_path && !this.list.some(m => m.path === this.selected)))) {
      this.select(this.status.model_path || saved?.path || this.list[0]?.path || '')
    }
    // Only startup may initiate a load. Refreshing after an error or an idle unload is read-only.
    const auto = !this.initialized && !this.error && runtime.status === 'fulfilled' &&
      saved && this.status.status === 'not_loaded' &&
      this.status.auto_load_suppressed === false
    this.initialized = true
    if (auto) void this.load()
  }

  stopPolling() {
    this.polling = false
    this.revision++
    clearTimeout(this.poll)
  }

  private applyStatus(next: Status) {
    // A no-op poll must not schedule another context preview and reset the server's idle timer.
    if (JSON.stringify(next) === JSON.stringify(this.status)) return
    this.status = next
    if (this.initialized && !this.selected && !this.loading) this.select(next.model_path || this.list[0]?.path || '')
  }

  async refresh(): Promise<Status> {
    clearTimeout(this.poll)
    const revision = ++this.revision
    try {
      const current = await api<Status>('/api/status')
      // A Stop or Send preflight must never act on a superseded snapshot.
      if (revision !== this.revision) throw new Error('Model status changed. Please try again.')
      this.connectionError = ''
      this.applyStatus(current)
      return this.status
    } catch (error) {
      if (revision === this.revision) this.connectionError = 'Could not check model status. ' + problem(error)
      throw error
    } finally {
      if (this.polling && revision === this.revision) {
        this.poll = setTimeout(() => void this.refresh().catch(() => {}), this.busy ? 1000 : 5000)
      }
    }
  }

  async load(): Promise<boolean> {
    if (!this.selected || this.busy || this.offline || !this.initialized) return false
    const load_id = this.loadId = crypto.randomUUID()
    const model_path = this.selected
    const values = tuning(this.tuning)
    this.operationError = ''
    this.revision++
    clearTimeout(this.poll)
    try {
      const result = await api<Status & { load_settings_saved?: boolean; load_cancelled?: boolean }>(
        '/api/model/load', { ...values, model_path, load_id })
      // Unload can complete before this request does, even before the server starts loading.
      if (this.loadId !== load_id || result.load_cancelled || result.status !== 'ready') return false
      const profiles = { ...this.settings.model_load_profiles }
      if (this.settings.model_path) profiles[profileKey(this.settings.model_path)] ??= tuning(this.settings)
      profiles[profileKey(model_path)] = values
      this.settings = { ...this.settings, ...values, model_path, model_load_profiles: profiles }
      if (result.load_settings_saved === false) this.operationError = 'Model loaded. The server could not save its settings.'
      this.applyStatus(result)
    } catch (error) {
      if (this.loadId === load_id) this.operationError = problem(error)
    } finally {
      if (this.loadId === load_id) {
        await this.refresh().catch(() => {})
        if (this.loadId === load_id) this.loadId = ''
      }
    }
    return this.ready && !this.error && this.selected === model_path
  }

  async unload(): Promise<void> {
    if (this.unloading || this.status.status === 'generating' ||
        !(this.loading || this.status.can_unload || this.status.model_path)) return
    const load_id = this.loadId || null
    this.releasing = true
    this.loadId = ''
    this.operationError = ''
    this.revision++
    clearTimeout(this.poll)
    try {
      this.applyStatus(await api<Status>('/api/model/unload', { load_id }))
    } catch (error) {
      this.operationError = problem(error)
    } finally {
      await this.refresh().catch(() => {})
      this.releasing = false
    }
  }
}

import { validSegments, type Language, type Segment } from './codeHighlight'

type Job = {source: string; language: Language; deliver?: (parts: Segment[] | null) => void}

// One in-flight job keeps the timeout scoped to actual work, not time spent queued.
let worker: Worker | undefined
let ready = false
let timer: ReturnType<typeof setTimeout>
let active: Job | undefined
const queue = new Set<Job>()

function reset() {
  clearTimeout(timer)
  worker?.terminate()
  worker = undefined
  ready = false
  const pending = [...queue]
  queue.clear()
  active?.deliver?.(null)
  active = undefined
  for (const job of pending) job.deliver?.(null)
}

function dispatch() {
  if (active || !queue.size) return
  if (!worker) {
    try {
      const instance = new Worker(new URL('./highlight.worker.ts', import.meta.url), {type:'module'})
      worker = instance
      timer = setTimeout(reset, 5000)
      instance.onerror = instance.onmessageerror = () => { if (worker === instance) reset() }
      instance.onmessage = ({data}) => {
        if (instance !== worker) return
        clearTimeout(timer)
        if (!ready && data === 'ready') ready = true
        else if (active) {
          const job = active
          active = undefined
          job.deliver?.(validSegments(data, job.source.length) ? data : null)
        } else return reset()
        dispatch()
      }
    } catch { reset() }
    return
  }
  if (!ready) return
  const job = queue.values().next().value!
  queue.delete(job)
  active = job
  timer = setTimeout(reset, 1000)
  try {
    worker.postMessage({source:job.source, language:job.language})
  } catch { reset() }
}

export function highlight(source: string, language: Language, deliver: NonNullable<Job['deliver']>) {
  const job: Job = {source,language,deliver}
  queue.add(job)
  dispatch()
  return () => {
    queue.delete(job)
    job.deliver = undefined
  }
}

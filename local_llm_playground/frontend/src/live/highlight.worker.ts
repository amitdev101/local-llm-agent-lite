import { tokenize } from './tokenize'

self.onmessage = ({ data }) => {
  try {
    self.postMessage(tokenize(data.source, data.language))
  } catch {
    self.postMessage(null)
  }
}
self.postMessage('ready')

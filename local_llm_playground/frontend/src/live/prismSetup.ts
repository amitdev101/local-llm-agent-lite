// Prism reads these flags at module evaluation. Our worker owns the message protocol.
Object.assign(globalThis, { Prism: { manual: true, disableWorkerMessageHandler: true } })
export {}

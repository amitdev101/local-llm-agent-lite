import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import { readFile } from 'node:fs/promises'
import project from './package.json' with { type: 'json' }

export default defineConfig(({mode}) => ({
  plugins: [svelte(), {
    name: 'live-license-notices',
    async generateBundle() {
      if (mode === 'demo') return
      const notices = await Promise.all(Object.keys(project.dependencies).map(async name => {
        const license = name === 'svelte' ? 'LICENSE.md' : 'LICENSE'
        const file = new URL('./node_modules/'+name+'/'+license,import.meta.url)
        return name+'\n'+await readFile(file,'utf8')
      }))
      this.emitFile({type:'asset',fileName:'licenses.txt',source:notices.join('\n\n')})
    }
  }, {
    name: 'standalone-demo',
    transformIndexHtml: {
      order: 'pre',
      handler: html => mode === 'demo' ? html.replace('/src/main.ts','/src/demo.ts') : html
    }
  }],
  base: mode === 'demo' ? './' : '/frontend2/',
  server: { proxy: {
    '/api': 'http://127.0.0.1:8000',
    '/classic': 'http://127.0.0.1:8000',
    '/assets': 'http://127.0.0.1:8000',
  } },
  build: {
    outDir: mode === 'demo' ? 'dist-demo' : 'dist',
    assetsInlineLimit: 100_000,
    modulePreload: false,
    cssCodeSplit: false,
  },
}))

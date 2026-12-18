// Package the single-entry fixture with no file:// module or font fetches.
import { readFile, writeFile, readdir } from 'node:fs/promises'
import { join } from 'node:path'

const read = path => readFile(path, 'utf8')
const assets = await readdir('dist-demo/assets')
const js = assets.filter(name => name.endsWith('.js'))
const css = assets.filter(name => name.endsWith('.css'))
if (js.length !== 1 || css.length !== 1 || assets.length !== 2) {
  throw Error('Expected one script and one stylesheet with embedded fonts. Found ' + assets)
}
const licenses = []
for (const name of ['svelte', 'bits-ui', '@lucide/svelte', '@fontsource-variable/source-sans-3', '@fontsource-variable/source-serif-4']) {
  const dir = join('node_modules', name)
  const file = (await readdir(dir)).find(f => /^licen[sc]e(\.md|\.txt)?$/i.test(f))
  if (!file) throw Error('Missing license for ' + name)
  licenses.push(name + '\n' + await read(join(dir, file)))
}
const script = await read(join('dist-demo/assets', js[0]))
const style = await read(join('dist-demo/assets', css[0]))
const html = (await read('dist-demo/index.html'))
  .replace(/<script\b[^>]*src="[^"]+"[^>]*><\/script>/, () => '<script type="module">' + script.replace(/<\/script/gi, '<\\/script') + '</script>')
  .replace(/<link\b[^>]*rel="stylesheet"[^>]*>/, () => '<style>' + style + '</style>')
  .replace('</body>', () => '<!--\n' + licenses.join('\n\n').replaceAll('--', '—') + '\n-->\n</body>')
if (html.includes('./assets/') || !html.includes('<style>')) throw Error('External asset in preview')
await writeFile('preview.html', html)

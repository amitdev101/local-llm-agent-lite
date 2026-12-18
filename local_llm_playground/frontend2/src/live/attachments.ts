export type Attachment = {id:string; name:string; contents?:string}
export type PageRange = {start:number; end:number}

export function compose(text:string, files:Attachment[]) {
  return [text.trim(), ...files.map(({name, contents})=>{
    if (contents===undefined) throw new Error('Remove or reattach '+name+' before sending.')
    const ticks=String.fromCharCode(96)
    let size=3
    for (const match of contents.matchAll(/`+/g)) size=Math.max(size,match[0].length+1)
    const fence=ticks.repeat(size)
    return [name,fence,contents,fence].join('\n')
  })].filter(Boolean).join('\n\n')
}

export async function extract(file:File, range?:PageRange):Promise<Attachment|{page_count:number}> {
  const ext=file.name.toLowerCase().match(/\.[^.]+$/)?.[0] || ''
  const pdf=ext==='.pdf' || file.type==='application/pdf'
  const office=['.docx','.pptx','.xlsx'].includes(ext)
  let contents:string
  if (pdf || office) {
    if (file.size>10*1024*1024) throw new Error('Choose a document up to 10 MiB.')
    const pages=range?'?start_page='+range.start+'&end_page='+range.end:''
    const response=await fetch('/api/attachments/'+(pdf?'pdf'+pages:'office?extension='+ext),{
      method:'POST', body:file, headers:{'Content-Type':pdf?'application/pdf':'application/octet-stream'}
    })
    const data=await response.json()
    if (!response.ok) throw new Error(typeof data.detail==='string'?data.detail.replace('Settings → Add-ons','Add → Add-ons'):'Could not read this document.')
    if (pdf && Number.isInteger(data.page_count)) return {page_count:data.page_count}
    contents=data.contents
  } else {
    if (file.size>65536) throw new Error('Choose a UTF-8 text or code file up to 64 KiB.')
    try {
      contents=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
      if (contents.includes('\0')) throw new Error()
    } catch { throw new Error('Choose UTF-8 text, code, a PDF or an Office document.') }
  }
  if (!contents?.trim()) throw new Error('This file contains no readable text.')
  const name=file.name.replace(/[\r\n]/g,' ')+(range?' (pages '+range.start+'–'+range.end+')':'')
  return {name,contents,id:crypto.randomUUID()}
}

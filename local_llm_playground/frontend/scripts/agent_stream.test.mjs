import assert from 'node:assert/strict'
import test from 'node:test'
import { agentGenerate, agentRecords } from '../src/live/api.ts'
const start={type:'start',run_id:'r',message_id:'m',control_token:'secret'}
const read={type:'tool_activity',run_id:'r',id:'a',name:'read_file',status:'OK',target:'src/a.py',output:'1: café'}
const done={type:'done',run_id:'r',answer:'café',references:[{id:'E1',action_id:'a',path:'src/a.py',start_line:1,end_line:1}],metrics:null}
const headers={'Content-Type':'application/x-ndjson'}
test('agent stream handles split UTF-8 and final line',async()=>{
 const bytes=Buffer.from([start,read,done].map(JSON.stringify).join('\n'))
 const split=bytes.indexOf('é')+1
 assert.deepEqual(await Array.fromAsync(agentRecords(ReadableStream.from([bytes.subarray(0,split),bytes.subarray(split)]))),[start,read,done])
})
test('agent stream validates evidence, ordering, and terminal',async t=>{
 const fetch=t.mock.method(globalThis,'fetch')
 const run=async events=>{
  fetch.mock.mockImplementation(()=>new Response(events.map(JSON.stringify).join('\n'),{headers}))
  return agentGenerate('chat',{},new AbortController().signal,()=>{})
 }
 await run([start,read,done])
 for(const events of [[done],[start,{...done,run_id:'other'}],[start],[start,read,done,done],
  [start,done],[start,read,{...done,references:[]}], [start,{...read,name:'unknown'},done],
  [start,{...read,name:'edit_file'},read,done],[start,{...read,name:'run_check'},read,done],
  [start,{...read,status:'FAILED'},done],[start,{...read,target:'other.py'},done],
  [start,{...read,output:undefined},done]]) await assert.rejects(run(events))
})
test('agent rejects untrusted paths and invalid UTF-8',async()=>{
 const bad={...done,references:[{...done.references[0],path:'../secret'}]}
 await assert.rejects(Array.fromAsync(agentRecords(ReadableStream.from([Buffer.from(JSON.stringify(bad))]))))
 await assert.rejects(Array.fromAsync(agentRecords(ReadableStream.from([Uint8Array.of(0xff)]))))
})

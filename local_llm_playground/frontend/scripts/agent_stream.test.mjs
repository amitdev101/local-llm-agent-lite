import assert from 'node:assert/strict'
import test from 'node:test'
import { agentGenerate, agentRecords } from '../src/live/api.ts'
import { asksForFileEdit } from '../src/live/workspace.ts'
import { savedEditTargets, restoreAgentDraft } from '../src/live/agentOutcome.ts'

test('interrupted progress includes only confirmed edits, once per target',()=>{
 const edit={id:'a',name:'edit_file',status:'OK',target:'<notes>.txt'}
 assert.deepEqual(savedEditTargets([edit,edit,{...edit,id:'b'},
  {...edit,id:'c',status:'approval',target:'pending.txt'},
  {...edit,id:'d',name:'run_check',target:'check'}]),['<notes>.txt'])
 assert.deepEqual(savedEditTargets(),[])
})
test('restore a cleared prompt only after a saved, effect-free failure',()=>{
 const read={id:'r',name:'read_file',status:'OK'}
 assert.equal(restoreAgentDraft([],true,false),true)
 assert.equal(restoreAgentDraft([read],true,false),true)
 assert.equal(restoreAgentDraft(undefined,true,false),false)
 assert.equal(restoreAgentDraft([],false,false),false)
 assert.equal(restoreAgentDraft([],true,true),false)
 for (const name of ['edit_file','run_check']) {
   for (const status of ['OK','CONFLICT','FAILED','CANCELLED','running','TIMED_OUT']) {
     assert.equal(restoreAgentDraft([{id:'a',name,status},read],true,false),false)
   }
   assert.equal(restoreAgentDraft([{id:'a',name,status:'DECLINED'}],true,false),true)
 }
})

test('prompt for edit review on direct file commands and leave project questions alone',()=>{
 for (const task of ['create a python helloworld.py file','Please create foo.txt','Could you edit src/main.ts?','Add a new file']) {
  assert.equal(asksForFileEdit(task),true,task)
 }
 for (const task of ['Read loader.py','Where does this code create a file?', 'Write a summary of README.md',
   'Make a list of files','Explain how to change file permissions','Show me how to write code','Create a plan to update x.py']) {
  assert.equal(asksForFileEdit(task),false,task)
 }
})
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

test('review actions require opt-in and validate previews',async t=>{
 const fetch=t.mock.method(globalThis,'fetch')
 const action={type:'tool_activity',run_id:'r',id:'edit',name:'edit_file',status:'approval',target:'src/a.py',output:'--- a\n+++ b',fingerprint:'a'.repeat(64)}
 const empty={...done,references:[]}
 const run=async(events,review={})=>{
  fetch.mock.mockImplementation(()=>new Response(events.map(JSON.stringify).join('\n'),{headers}))
  return agentGenerate('chat',{},new AbortController().signal,()=>{},review)
 }
 await assert.rejects(run([start,action]))
 await run([start,action,{...action,status:'OK'},empty],{allow_edits:true})
 await assert.rejects(run([start,action,empty],{allow_edits:true}))
 await assert.rejects(run([start,{...action,fingerprint:'bad'}],{allow_edits:true}))
 await assert.rejects(run([start,{...action,output:'x'.repeat(65537)}],{allow_edits:true}))
 await assert.rejects(run([start,{...action,name:'run_check'}],{allow_edits:true}))
})

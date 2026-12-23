import test from 'node:test'
import assert from 'node:assert/strict'
import {dashboard} from '../dashboard/assets/charts.js'
import {sample} from '../dashboard/assets/demo.js'

function metrics(html){
  return [...html.matchAll(/<strong>([^<]+)<\/strong>/g)].slice(0,4).map(m=>Number(m[1].replace(/\s/g,'')))
}

test('La vue fictive de 14 jours conserve les 749 analyses',()=>{
  const fixture=sample(14)
  assert.equal(fixture.decisions.length,749)
  assert.equal(metrics(dashboard(fixture.decisions,14))[0],749)
  assert.equal(fixture.tickets.length,749)
})

for(const role of ['support','admin'])test('Simulation isolée pour '+role,async t=>{
  const nodes={},events={},calls=[]
  const node=key=>nodes[key]??={
    addEventListener(){},insertAdjacentHTML(_,html){this.innerHTML+=html},
    querySelector(){return null},showModal(){},close(){}
  }
  const mocks={
    document:{querySelector:node,addEventListener:(name,fn)=>events[name]=fn,
      body:{classList:{add(){},remove(){}}}},
    window:{scrollTo(){}},FormData:class extends Map{},setInterval(){},
    fetch:async path=>{
      calls.push(path)
      if(path.endsWith('/login'))return Response.json({access_token:'test'})
      if(path.endsWith('/me'))return Response.json({username:'test',role})
      return Response.json([])
    }
  }
  for(const [key,value] of Object.entries(mocks)){
    const old=Object.getOwnPropertyDescriptor(globalThis,key)
    t.after(()=>{if(old)Object.defineProperty(globalThis,key,old);else delete globalThis[key]})
    globalThis[key]=value
  }
  const tick=()=>new Promise(resolve=>setImmediate(resolve))
  async function click(action,id){
    events.click({target:{closest:()=>({dataset:{action,id}})}})
    await tick()
  }
  await import('../dashboard/assets/app.js?'+role)
  await click('login')
  node('form').onsubmit({preventDefault(){}})
  await tick()
  const content=node('#content')
  assert.equal(metrics(content.innerHTML)[0],0)
  assert.match(node('#sidebar').innerHTML,/Analyses fictives/)
  const before=calls.length
  await click('go','simulation')
  assert.equal(metrics(content.innerHTML)[0],749)
  assert.doesNotMatch(content.innerHTML,/data-action="(new|event|ticket)"/)
  await click('simulationNext')
  assert.match(content.innerHTML,/26 – 50 sur 749/)
  assert.equal(calls.length,before)
  await click('go','home')
  assert.equal(metrics(content.innerHTML)[0],0)
})

test('Les courbes restent valides sans analyse',()=>{
  const html=dashboard([],7)
  assert.deepEqual(metrics(html),[0,0,0,0])
  assert.doesNotMatch(html,/NaN|Infinity|undefined/)
})

test('Une lecture ne compte pas comme une seconde analyse',()=>{
  const item={action:'analyze_ticket',risk_level:'LOW',decision:'ALLOW',created_at:new Date()}
  const history=[item,{...item,action:'read_ticket'},
    {...item,risk_level:'HIGH',decision:'BLOCK'},
    {...item,risk_level:'UNKNOWN',decision:'REQUIRE_APPROVAL'},
    {...item,risk_level:null,decision:'DENY'}]
  const html=dashboard(history,7)
  assert.deepEqual(metrics(html),[3,1,1,1])
  assert.match(html,/Indisponible/)
})

test('La période exclut les jours antérieurs',()=>{
  const date=new Date()
  date.setDate(date.getDate()-7)
  const items=[{action:'analyze_ticket',risk_level:'HIGH',decision:'BLOCK',created_at:date}]
  assert.deepEqual(metrics(dashboard(items,7)),[0,0,0,0])
  assert.deepEqual(metrics(dashboard(items,14)),[1,0,0,1])
})

test('Les données de démonstration sont isolées et cohérentes',()=>{
  const first=sample(),second=sample()
  first.tickets.pop()
  assert.notEqual(first.tickets.length,second.tickets.length)
  for(const n of [7,14,30]){
    const [all,allowed,pending,blocked]=metrics(dashboard(first.decisions,n))
    assert.equal(all,allowed+pending+blocked)
    assert.ok(allowed&&pending&&blocked)
  }
})

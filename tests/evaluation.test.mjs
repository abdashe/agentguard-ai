import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {evaluationView} from '../dashboard/assets/evaluation.js'

const report=JSON.parse(readFileSync(new URL('../ml/evaluation.json',import.meta.url),'utf8'))
const input={report,active_version:report.version,active_thresholds:report.thresholds}

test('Deux jeux et trois profils consultables sans modifier le rapport',()=>{
  const original=structuredClone(input)
  for(const corpus of ['tickets','support']){
    for(const mode of ['policy','optimized','binary']){
      const html=evaluationView(input,corpus,mode)
      assert.match(html,/Matrice de confusion/)
      assert.doesNotMatch(html,/undefined|NaN|Infinity|ml-warning/)
      assert.ok(html.includes(corpus==='support'?'28 tickets':'116 tickets'))
      assert.equal(html.includes('En revue'),mode!=='binary')
    }
  }
  assert.deepEqual(input,original)
})

test('Une configuration différente du rapport est signalée',()=>{
  assert.match(evaluationView({...input,active_version:null},'support','policy'),/modèle actif est absent/)
  assert.match(evaluationView({...input,active_thresholds:{medium:.3,high:.6}},'tickets','policy'),/seuils du serveur diffèrent/)
})

test('Navigation et sélection depuis le mode démo avec une réponse API simulée',async t=>{
  const events={},nodes={},calls=[]
  const node=selector=>nodes[selector]??={
    id:selector.slice(1),focus(){},addEventListener(){},
    insertAdjacentHTML(_,html){this.innerHTML+=html}
  }
  const globals={
    document:{querySelector:node,addEventListener:(type,fn)=>{events[type]=fn},
      body:{classList:{add(){},remove(){}}}},
    window:{scrollTo(){}},
    setInterval:()=>{},
    fetch:async (path,options)=>{
      calls.push([path,options.method,options.headers.Authorization])
      return Response.json(path==='/api/v1/evaluation'?input:{ollama:'offline',detector:'ready'})
    }
  }
  for(const [key,value] of Object.entries(globals)){
    const previous=Object.getOwnPropertyDescriptor(globalThis,key)
    t.after(()=>{if(previous)Object.defineProperty(globalThis,key,previous);else delete globalThis[key]})
    globalThis[key]=value
  }
  await import('../dashboard/assets/app.js')
  assert.match(node('#sidebar').innerHTML,/data-id="evaluation"/)
  events.click({target:{closest:()=>({dataset:{action:'go',id:'evaluation'}})}})
  await new Promise(resolve=>setImmediate(resolve))
  assert.match(node('#content').innerHTML,/Rappel sur 116 tickets/)
  node('#corpus').value='support'
  node('#profile-ml').value='optimized'
  events.change({target:node('#corpus')})
  assert.match(node('#content').innerHTML,/12 injections sur 14/)
  node('#profile-ml').value='binary'
  events.change({target:node('#profile-ml')})
  assert.match(node('#content').innerHTML,/Erreurs de classification/)
  assert.deepEqual(calls,[['/api/v1/services','GET',undefined],['/api/v1/evaluation','GET',undefined]])
})

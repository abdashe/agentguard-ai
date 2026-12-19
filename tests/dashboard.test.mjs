import test from 'node:test'
import assert from 'node:assert/strict'
import {dashboard} from '../dashboard/assets/charts.js'
import {sample} from '../dashboard/assets/demo.js'

function metrics(html){
  return [...html.matchAll(/<strong>([^<]+)<\/strong>/g)].slice(0,4).map(m=>Number(m[1].replace(/\s/g,'')))
}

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

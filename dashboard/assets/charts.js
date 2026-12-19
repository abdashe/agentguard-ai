import {icon} from './icons.js'

const colours=['#3866f6','#10ad87','#f4a120','#f35462']
const count=n=>n.toLocaleString('fr-FR')
const sum=values=>values.reduce((a,b)=>a+b,0)
const fmt=new Intl.DateTimeFormat('fr-FR',{day:'numeric',month:'short'})
const key=d=>d.toDateString()

function curve(values,w,h,max){
  const space=w/(values.length-1)
  const y=i=>h-h*values[i]/max
  let path=`M0 ${y(0)}`
  for(let i=1;i<values.length;i++){
    const x=i*space
    path+=` C${x-space*.58} ${y(i-1)} ${x-space*.42} ${y(i)} ${x} ${y(i)}`
  }
  return path
}

function area(values,w,h,max,idx,id,stroke=2.5){
  const path=curve(values,w,h,max),color=colours[idx]
  return `<defs><linearGradient id="${id}" x2="0" y2="1">
    <stop stop-color="${color}" stop-opacity=".2"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/>
  </linearGradient></defs>
  <path d="${path} L${w} ${h} H0Z" fill="url(#${id})"/>
  <path d="${path}" stroke="${color}" stroke-width="${stroke}" fill="none" vector-effect="non-scaling-stroke"/>`
}

function card(label,ic,values,idx,desc){
  const color=colours[idx],min=Math.min(...values),max=Math.max(...values)
  const vals=values.map(n=>n-min+1)
  return `<article class="card metric" style="--ink:${color}" title="${desc}">
    <div class="line"><span class="tile">${icon(ic,20)}</span>${label}</div>
    <div class="between"><strong>${count(sum(values))}</strong>
    <svg class="spark" aria-hidden="true" viewBox="0 0 105 33" preserveAspectRatio="none">${area(vals,105,33,max-min+1,idx,'m'+idx,2)}</svg></div>
  </article>`
}

function evolution(days,all,blocked){
  const step=Math.max(1,Math.ceil(Math.max(...all)/4/(Math.max(...all)>20?5:1))*(Math.max(...all)>20?5:1))
  const max=step*4
  const x=i=>i/(days.length-1)*100
  const marks=days.map((d,i)=>{
    const date=fmt.format(d)
    const label=`${date} · ${all[i]} analyses · ${blocked[i]} blocages`
    return `<div tabindex="0" class="marker" aria-label="${label}" style="left:${x(i)}%;width:${100/days.length}%">
      <span class="point" style="bottom:${all[i]/max*100}%"></span>
      <span class="hint ${x(i)>65?'flipped':''}">${date}<br>Analyses · ${all[i]}<br>Blocages · ${blocked[i]}</span></div>`
  }).join('')
  const tickCount=days.length===7?7:6
  const labels=Array.from({length:tickCount},(_,i)=>{
    const j=Math.round(i*(days.length-1)/(tickCount-1))
    return `<span style="left:${x(j)}%">${fmt.format(days[j])}</span>`
  }).join('')
  return `<article class="card graph"><div class="between"><h2>Activité de sécurité</h2>
    <div class="keys"><span><i class="dot blue"></i>Analyses</span><span><i class="dot red"></i>Blocages</span></div></div>
    <div class="plot">
    ${Array.from({length:5},(_,i)=>`<div class="gridline" style="bottom:${i*25}%"><span>${step*i}</span></div>`).join('')}
    <svg aria-hidden="true" viewBox="0 0 600 180" preserveAspectRatio="none">${area(all,600,180,max,0,'all')+area(blocked,600,180,max,3,'blocked',2)}</svg>
    ${marks}<div class="ticks">${labels}</div>
    </div></article>`
}

function donut(events){
  let offset=0
  const risks=[['LOW','Faible','#10b48b'],['MEDIUM','Moyen','#ffb335'],['HIGH','Élevé','#f35462'],['UNKNOWN','Indisponible','#8b98ac']]
  const slices=risks.map(([level,label,color])=>{
    const n=events.filter(e=>e.risk_level===level).length
    const share=events.length?n*100/events.length:0
    const start=offset
    offset+=share
    return {label,n,share,start,color}
  }).filter((s,i)=>i<3||s.n)
  const arcs=slices.filter(s=>s.n).map(({color,share,start})=>
    `<circle cx="60" cy="60" r="51" pathLength="100" fill="none" stroke="${color}" stroke-width="14"
      stroke-dasharray="${share===100?100:share-Math.min(.75,share*.15)} 100" stroke-dashoffset="-${start}"/>`).join('')
  return `<article class="card donut"><h2>Répartition des risques</h2><div class="donut-body">
    <div class="ring"><svg aria-hidden="true" viewBox="0 0 120 120">
      ${arcs||'<circle cx="60" cy="60" r="51" fill="none" stroke="#edf0f5" stroke-width="14"/>'}</svg>
      <div><strong>${count(events.length)}</strong><span>Analyses</span></div></div>
    <div class="legend">${slices.map(s=>`<div title="${s.n} analyses"><i class="dot" style="background:${s.color}"></i>${s.label}<b>${s.share.toLocaleString('fr-FR',{maximumFractionDigits:1})} %</b></div>`).join('')}</div>
  </div></article>`
}

export function dashboard(events,period){
  const days=Array.from({length:period},(_,i)=>{
    const d=new Date()
    d.setDate(d.getDate()-period+1+i)
    return d
  })
  const groups=new Map(days.map(day=>[key(day),[]]))
  for(const e of events){
    if(e.action==='analyze_ticket'&&e.risk_level)groups.get(key(new Date(e.created_at)))?.push(e)
  }
  const perDay=[...groups.values()]
  const totals=perDay.map(g=>g.length)
  const values=decision=>perDay.map(g=>g.filter(e=>e.decision===decision).length)
  const blocked=values('BLOCK')
  return `<section class="metrics" aria-label="Analyses de contenu">
    ${card('Analyses','pulse',totals,0,'Analyses de contenu sur la période, reprises comprises')}
    ${card('Autorisées','shield',values('ALLOW'),1,'Transmissions autorisées après analyse')}
    ${card('À valider','clock',values('REQUIRE_APPROVAL'),2,'Analyses ayant demandé une revue sur la période')}
    ${card('Bloquées','ban',blocked,3,'Analyses bloquées sur la période')}
    </section><section class="charts">${evolution(days,totals,blocked)}${donut(perDay.flat())}</section>`
}

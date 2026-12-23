import {icon} from './icons.js'
import {dashboard} from './charts.js'
import {sample} from './demo.js'
import {evaluationView} from './evaluation.js'

const $=q=>document.querySelector(q)
const main=$('#content'),modal=$('#panel')
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const date=v=>v?new Date(v).toLocaleString('fr-FR',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'}):'—'
const shortTime=v=>new Date(v).toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'})
const actions={analyze_ticket:'Analyse du ticket',update_status:'Changement de statut',read_ticket:'Lecture du ticket',propose_reply:'Brouillon de réponse',review_ticket:'Revue du contenu',invalid:'Proposition invalide'}
const roles={admin:'Administrateur',support:'Support',viewer:'Lecteur',demo:'Données fictives'}
const states={open:'Ouvert',in_progress:'En cours',resolved:'Résolu',closed:'Fermé'}
const verdicts={ALLOW:'Autorisé',BLOCK:'Bloqué',REQUIRE_APPROVAL:'À valider',DENY:'Refusé'}
const steps={PENDING:'En attente',APPROVED:'À reprendre',CONSUMED:'Traitée',REJECTED:'Refusée',EXPIRED:'Expirée',DENIED:'Interdite'}
const risks={LOW:'Faible',MEDIUM:'Moyen',HIGH:'Élevé',UNKNOWN:'Indisponible'}
const logLabels={login:'Connexion',login_failed:'Échec de connexion',logout:'Déconnexion',password_changed:'Mot de passe modifié',access_denied:'Accès refusé',ticket_read:'Consultation du ticket',ticket_created:'Création du ticket',ticket_edited:'Modification du ticket',user_created:'Création de compte',account_changed:'Modification du compte',access_granted:'Accès attribué',access_revoked:'Accès retiré',alert_acknowledged:'Alerte acquittée',approval_decided:'Décision humaine'}
const pages={home:['Tableau de bord','home'],tickets:['Tickets','ticket'],alerts:['Alertes','alert'],approvals:['Approbations','review'],decisions:['Historique des décisions','history'],logs:['Journal d’audit','logs'],users:['Utilisateurs','users']}
const labels={...verdicts,...risks,...states,...steps,active:'Actif',inactive:'Désactivé',seen:'Acquittée',unseen:'Ouverte'}
let me={role:'demo',username:'Mode démo'},token='',data=sample(),index=new Map()
let view='home',period=14,filter='',search='',page=0,lastUpdate=new Date(),version=0,flashTimer
pages.evaluation=['Évaluation ML','cpu']
pages.simulation=['Analyses fictives','flask']
let simulation
let services={},busy=false,evaluation=null,corpus='tickets',profile='policy'
const requests=new Map()
const demo=()=>me.role==='demo'
const admin=()=>me.role==='admin'
const supervisor=()=>admin()||demo()
const openCount=()=>data.alerts.filter(a=>!a.acknowledged_at).length
const pending=()=>data.approvals.filter(a=>a.state==='PENDING').length
const titleOf=id=>index.get(id)?.subject||'Ticket n° '+id

function notify(msg){
  clearTimeout(flashTimer)
  $('#message').textContent=msg
  $('#message').classList.add('show')
  flashTimer=setTimeout(()=>$('#message').classList.remove('show'),4200)
}
function problem(error){
  if(error.name==='AbortError')return
  if(modal.open)$('#error').textContent=error.message
  else notify(error.message)
}
async function api(path,method='GET',body){
  const active=token
  const headers={'Content-Type':'application/json'}
  if(active&&!['/services','/evaluation'].includes(path))headers.Authorization='Bearer '+active
  let res
  try{res=await fetch('/api/v1'+path,{method,headers,body:JSON.stringify(body),credentials:'omit',redirect:'error'})}
  catch{throw Error('Serveur inaccessible. Vérifiez la connexion locale.')}
  if(active!==token)throw new DOMException('Session terminée','AbortError')
  if(res.status===204)return
  const value=await res.json().catch(()=>null)
  if(!res.ok){
    if(res.status===401 && active && path!=='/auth/password'){
      reset()
      login()
    }
    throw Error(typeof value?.detail==='string'?value.detail:'La demande a échoué. Veuillez réessayer.')
  }
  return value
}
async function list(path){
  const rows=[]
  for(let offset=0;;offset+=100){
    const batch=await api(`/${path}?limit=100&offset=${offset}`)
    rows.push(...batch)
    if(batch.length<100)return rows
  }
}
async function update(){
  const id=++version
  if(view==='simulation'){
    simulation=sample(14)
    render()
    return
  }
  if(view==='evaluation'){
    try{
      const result=await api('/evaluation')
      if(id===version&&view==='evaluation'){evaluation=result;render()}
    }catch(error){
      if(id===version&&view==='evaluation'){
        evaluation=null
        main.innerHTML='<h1>Évaluation ML</h1><p>Rapport indisponible. Utilisez « Actualiser les données » pour réessayer.</p>'
      }
      throw error
    }
    return
  }
  if(!demo()){
    const names=['tickets','decisions','approvals']
    if(admin())names.push('alerts','users')
    if(admin()&&view==='logs')names.push('logs')
    const entries=await Promise.all(names.map(async name=>[name,await list(name)]))
    if(id!==version)return
    data={alerts:[],logs:[],users:[],...Object.fromEntries(entries)}
  }
  lastUpdate=new Date()
  render()
}
function reset(){
  version++
  token=''
  requests.clear()
  me={role:'demo',username:'Mode démo'}
  data=sample()
  modal.close()
  modal.innerHTML=''
  $('#message').classList.remove('show')
  go('home')
}
function go(name,preset=''){
  if(!pages[name]||(!supervisor()&&['alerts','logs'].includes(name))||(name==='users'&&!admin()))return
  view=name;filter=preset;page=0;search=''
  document.body.classList.remove('menu-open')
  window.scrollTo(0,0)
  if(view==='simulation')return update()
  simulation=null
  render()
  if(!demo()||view==='evaluation')return update()
}
const btn=(key,label,ic='',cls='',arg='')=>`<button class="${cls}" type="button" data-action="${key}" data-id="${esc(arg)}">${ic?icon(ic,17):''}${label}</button>`
const ico=(key,name,title)=>`<button type="button" class="plain" data-action="${key}" aria-label="${title}" title="${title}">${icon(name)}</button>`
const options=(obj,val)=>Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${k===val?'selected':''}>${esc(v)}</option>`).join('')
const pill=k=>`<span class="pill ${esc(k)}">${esc(labels[k]||'Non évalué')}</span>`
function score(r){
  if(r?.risk_score==null)return '—'
  const n=Math.floor(r.risk_score*1000)/10
  return `<span class="score ${esc(r.risk_level)}"><i><b style="width:${n}%"></b></i>${n.toLocaleString('fr-FR')} %</span>`
}
function serviceItems(){
  const line=(label,ic,value)=>`<div class="service">${icon(ic,17)}${label}<span class="${value==='ready'?'ok':value?'bad':''}">${!value?'…':value==='ready'?'En ligne':value==='missing'?'Qwen absent':'Hors ligne'}</span></div>`
  return line('Ollama','bot',services.ollama)+line('Modèle ML','cpu',services.detector)
}
async function checkServices(){
  try{services=await api('/services')}catch{services={ollama:'offline',detector:'offline'}}
  if($('#services'))$('#services').innerHTML=serviceItems()
}
function nav(){
  const link=k=>{
    const [label,ic]=pages[k]
    const n=k==='alerts'?openCount():k==='approvals'?pending():0
    return `<button data-action="go" data-id="${k}" ${view===k?'aria-current="page"':''}>
      ${icon(ic)}<span>${k==='decisions'?'Décisions':label}</span>${n?`<b class="counter ${k}">${n}</b>`:''}</button>`
  }
  $('#sidebar').innerHTML=`<div class="brand"><img src="/assets/mark.svg" alt="">AgentGuard<span>AI</span>${ico('menu','close','Fermer le menu')}</div>
    <nav><h3>Navigation</h3>${link('home')}${link('tickets')}${link('approvals')}${link('simulation')}
    <h3>Sécurité</h3>${supervisor()?link('alerts'):''}${link('decisions')}${link('evaluation')}${supervisor()?link('logs'):''}
    ${admin()?'<h3>Administration</h3>'+link('users'):''}</nav>
    <div class="bottom"><h3>État des services</h3><div id="services">${serviceItems()}</div>
    <button class="profile" data-action="account"><span class="avatar">${demo()?icon('flask',20):esc(me.username.slice(0,2).toUpperCase())}</span>
    <span>${esc(me.username)}<small>${roles[me.role]}</small></span>${icon('next',16)}</button></div>`
  $('#bar').innerHTML=`${ico('menu','panel','Afficher ou masquer le menu')}<span class="separator"></span>
    <span class="crumb">Espace de travail ${icon('next',14)}</span><b>${view==='home'?'Vue d’ensemble':pages[view][0]}</b>
    <div class="right">${demo()&&view!=='evaluation'?'<span class="demoTag">Données fictives</span>':''}
    ${ico('refresh','refresh','Actualiser les données')}
    ${supervisor()?`<button class="plain bell" data-action="bell" aria-label="Alertes ouvertes">${icon('bell')}${openCount()?'<i></i>':''}</button>`:''}
    <span class="separator"></span>${demo()?btn('login','Se connecter','login','login'):btn('account',esc(me.username),'users','login')}</div>`
}
function ticketCell(tid){
  return `<div class="ticket-cell"><span>#${tid}</span><strong>${esc(titleOf(tid))}</strong></div>`
}
const row=(key,id,cells)=>`<tr data-action="${key}" data-id="${esc(id)}">${cells.map((c,i)=>`<td>${i===0?`<button class="rowbutton">${c}</button>`:c}</td>`).join('')}<td>${icon('next',16)}</td></tr>`
function table(headers,rows,empty='Aucun résultat.'){
  return rows.length?`<div class="tablewrap"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}<th></th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`:
  `<div class="empty">${icon('logs',28)}${empty}</div>`
}
function decisionTable(items,compact=false){
  return table(['Ticket',...(compact?[]:['Action']),'Score de risque','Niveau','Décision','Date et heure'],
    items.map(e=>row('event',e.event_id,[ticketCell(e.ticket_id),...(compact?[]:[esc(actions[e.action])]),score(e),e.risk_level?pill(e.risk_level):'—',pill(e.decision),date(e.created_at)])),
    'Aucune décision à afficher.')
}
function workspaceSummary(){
  if(demo())return ''
  const total=data.tickets.length
  const metric=(target,label,value,ic)=>btn('go',esc(label)+' <b>'+value+'</b>',ic,'summaryLink',target)
  const hint=admin()?'Créez un compte de support dans « Utilisateurs », puis attribuez-lui un ticket via « Gérer les accès ».':
    me.role==='support'?'Créez un ticket fictif, puis choisissez « Interroger l’agent » pour lancer la première analyse.':
    'Un administrateur peut vous donner accès à un ticket.'
  return `<section class="card summary">
    <div class="actions">${metric('tickets','Tickets accessibles',total,'ticket')}
    ${metric('approvals','En attente',pending(),'review')}
    ${admin()?metric('alerts','Alertes ouvertes',openCount(),'alert'):''}
    ${metric('decisions','Décisions',data.decisions.length,'history')}</div>
    ${!total?txt(hint):''}</section>`
}
function home(){
  const since=new Date()
  since.setDate(since.getDate()-period+1)
  since.setHours(0,0,0,0)
  const events=data.decisions.filter(e=>new Date(e.created_at)>=since)
  return workspaceSummary()+dashboard(events,period)+`<section class="card data"><div class="between pad"><h2>Dernières décisions</h2>
    ${btn('go','Tout voir','arrow','link reverse','decisions')}</div>${decisionTable(events.slice(0,5),demo())}</section>`
}
function simulationView(){
  const events=simulation.decisions
  const size=25,start=page*size
  const rows=events.slice(start,start+size).map((e,i)=>{
    const ticket=simulation.tickets[start+i]
    return `<tr><td>${esc(ticket.subject)}</td><td>${score(e)}</td><td>${pill(e.risk_level)}</td>
      <td>${pill(e.decision)}</td><td>${date(e.created_at)}</td><td></td></tr>`
  })
  return `<div class="heading"><div><h1>Analyses fictives</h1>
    <small>Simulation sur 14 jours · Lecture seule · Hors historique du compte</small></div>
    ${btn('go','Tableau de bord','home','primary','home')}</div>
    ${dashboard(events,14)}
    <section class="card data"><div class="pad"><h2>${events.length} analyses de démonstration</h2>
    <p>Exemples générés localement, sans import de tickets ni appel au modèle.</p></div>
    ${table(['Objet fictif','Score de risque','Niveau','Décision','Date et heure'],rows)}
    <div class="between foot"><span>${start+1} – ${start+rows.length} sur ${events.length}</span><div class="line">
    <button data-action="simulationPrev" aria-label="Page précédente" ${page===0?'disabled':''}>${icon('back',16)}</button>
    <button data-action="simulationNext" aria-label="Page suivante" ${start+size>=events.length?'disabled':''}>${icon('next',16)}</button></div></div></section>`
}
function render(){
  index=new Map(data.tickets.map(t=>[t.id,t]))
  nav()
  document.title=pages[view][0]+' · AgentGuard AI'
  if(view==='simulation'){
    main.innerHTML=simulationView()
    return
  }
  if(view==='evaluation'){
    main.innerHTML=evaluation?evaluationView(evaluation,corpus,profile):
      '<h1>Évaluation ML</h1><p>Chargement du rapport hors ligne…</p>'
    return
  }
  const controls=view==='home'?`<label class="selectRange">${icon('calendar',17)}<select id="period" aria-label="Période">${options({7:'7 derniers jours',14:'14 derniers jours',30:'30 derniers jours'},String(period))}</select>${icon('down',14)}</label>`:''
  const add=['home','tickets'].includes(view)&&me.role!=='viewer'?btn('new','Nouveau ticket','plus','primary'):view==='users'?btn('new-user','Nouvel utilisateur','plus','primary'):''
  main.innerHTML=`<div class="heading"><div><h1>${pages[view][0]}</h1>
    <small>Mis à jour à ${shortTime(lastUpdate)}${demo()?' · Simulation locale':''}</small></div>
    <div class="line">${controls}${add}</div></div>`
  if(view==='home'){main.insertAdjacentHTML('beforeend',home());return}
  const opts={tickets:states,approvals:steps,decisions:verdicts,alerts:{unseen:'Ouvertes',seen:'Acquittées'},users:{admin:roles.admin,support:roles.support,viewer:roles.viewer}}[view]
  main.insertAdjacentHTML('beforeend',`<section class="card data"><div class="pad filters">
    <label class="search">${icon('search',17)}<input type="search" id="search" aria-label="Rechercher" placeholder="Rechercher…" value="${esc(search)}"></label>
    ${opts?`<select id="filter" aria-label="Filtrer">${options({'':'Tous les résultats',...opts},filter)}</select>`:''}
    </div><div id="results"></div></section>`)
  results()
}
function results(){
  const recent=new Map()
  for(const e of data.decisions)if(e.risk_level&&!recent.has(e.ticket_id))recent.set(e.ticket_id,e)
  const items=data[view].filter(r=>{
    const state=r.status||r.state||r.role||(view==='alerts'?(r.acknowledged_at?'seen':'unseen'):r.decision)
    const tid=r.ticket_id||r.proposal?.ticket_id||r.id
    const haystack=[tid,'#'+tid,titleOf(tid),r.username,r.requester,r.actor,r.target,r.user,r.user_id,r.reason,actions[r.action],logLabels[r.operation],labels[state]].join(' ')
    return (!filter||filter===state)&&haystack.toLowerCase().includes(search.toLowerCase().trim())
  })
  const n=12
  page=Math.max(0,Math.min(page,Math.ceil(items.length/n)-1))
  const slice=items.slice(page*n,page*n+n)
  let body=''
  if(view==='decisions')body=decisionTable(slice)
  if(view==='tickets')body=table(['Ticket','Créé par','Dernier score','Niveau','Statut'],slice.map(t=>{
    const r=recent.get(t.id)
    return row('ticket',t.id,[ticketCell(t.id),esc(t.user),score(r),r?pill(r.risk_level):'—',pill(t.status)])
  }))
  if(view==='approvals')body=table(['Ticket','Demande','Demandeur','État','Expiration'],slice.map(a=>
    row('approval',a.request_id,[ticketCell(a.proposal.ticket_id),actions[a.proposal.tool],esc(a.requester),pill(a.state),date(a.expires_at)])))
  if(view==='alerts')body=table(['Ticket','Motif','Score','État','Détection'],slice.map(a=>
    row('alert',a.alert_id,[ticketCell(a.ticket_id),esc(a.reason),score(a),pill(a.acknowledged_at?'seen':'unseen'),date(a.created_at)])))
  if(view==='logs')body=table(['Opération','Utilisateur','Cible','Date et heure'],slice.map(a=>
    row('log',data.logs.indexOf(a),[esc(logLabels[a.operation]||a.operation),esc(a.actor),esc(a.target||'—'),date(a.created_at)])))
  if(view==='users')body=table(['Identifiant','Rôle','État'],slice.map(a=>
    row('user',a.username,[esc(a.username),roles[a.role],pill(a.active?'active':'inactive')])))
  $('#results').innerHTML=body+`<div class="between foot"><span>${items.length?1+page*n:0} – ${page*n+slice.length} sur ${items.length}</span><div class="line">
    <button data-action="prev" aria-label="Page précédente" ${page===0?'disabled':''}>${icon('back',16)}</button>
    <button data-action="next" aria-label="Page suivante" ${(page+1)*n>=items.length?'disabled':''}>${icon('next',16)}</button></div></div>`
}
// Dialogues et mutations. Les valeurs venant de SQLite ou de l'agent restent du texte.
function dialog(title,html,submitLabel='',submitHandler=null){
  document.body.classList.remove('menu-open')
  modal.innerHTML=`<div class="between dialog-head"><h2 id="dialogTitle">${esc(title)}</h2>${ico('close','close','Fermer')}</div>
    <form><div class="fields">${html}<div id="error" role="alert"></div></div>
    ${submitLabel?`<footer>${btn('close','Annuler')}<button class="primary" type="submit">${submitLabel}</button></footer>`:''}</form>`
  modal.scrollTop=0
  if(!modal.open)modal.showModal()
  modal.querySelector('input,textarea,select')?.focus({preventScroll:true})
  $('form').onsubmit=e=>{
    e.preventDefault()
    if(submitHandler)run(()=>submitHandler(Object.fromEntries(new FormData(e.target))))
  }
}
const field=(label,name,type='text',value='',extra='')=>`<label>${label}<input type="${type}" name="${name}" value="${esc(value)}" required ${extra}></label>`
const pick=(label,name,opts,v)=>`<label>${label}<select name="${name}" required>${options(opts,v)}</select></label>`
const memo=(label,name,value,max=3200)=>`<label>${label}<textarea name="${name}" required maxlength="${max}" rows="4">${esc(value)}</textarea></label>`
const facts=values=>`<dl>${Object.entries(values).map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>`
const txt=s=>`<p class="prose">${esc(s)}</p>`
const demoNotice=()=>demo()?'<p class="notice">Simulation locale. Les modifications disparaissent au rechargement.</p>':''
const ticketLink=id=>index.has(Number(id))?btn('ticket','Ouvrir le ticket','ticket','',id):''
async function finish(message){
  modal.close()
  await update()
  notify(message)
}
function login(){
  dialog('Connexion à AgentGuard',txt('Utilisez votre compte local pour accéder à vos tickets et décisions.')+
    field('Identifiant','username','text','','autocomplete="username" maxlength="32"')+
    field('Mot de passe','password','password','','autocomplete="current-password" maxlength="256"'),
    'Se connecter',async body=>{
      const result=await api('/auth/login','POST',body)
      token=result.access_token
      try{me=await api('/auth/me')}
      catch(e){token='';throw e}
      data={tickets:[],alerts:[],approvals:[],decisions:[],users:[],logs:[]}
      modal.close()
      view='home';page=0;search=filter=''
      render()
      await update()
    })
}
function account(){
  if(demo()){login();return}
  dialog('Mon compte',facts({'Identifiant':esc(me.username),'Rôle':roles[me.role]})+
    btn('password','Changer le mot de passe','key')+btn('logout','Se déconnecter','logout'))
}
function password(){
  dialog('Changer le mot de passe',field('Mot de passe actuel','current_password','password','','autocomplete="current-password"')+
    field('Nouveau mot de passe','new_password','password','','minlength="12" maxlength="256" autocomplete="new-password"')+
    txt('12 caractères minimum. Vos sessions seront fermées.'),'Enregistrer',async body=>{
      await api('/auth/password','POST',body)
      reset();login();notify('Mot de passe modifié.')
    })
}
function changeUser(name){
  const person=data.users.find(u=>u.username===name)
  if(person?.username===me.username){account();return}
  const fields=person?pick('État','active',{yes:'Actif',no:'Désactivé'},person.active?'yes':'no'):
    field('Identifiant','username','text','','minlength="3" maxlength="32" pattern="[a-z][a-z0-9_\\-]{2,31}"')+
    field('Mot de passe initial','password','password','','minlength="12" maxlength="256" autocomplete="new-password"')
  dialog(person?'Compte de '+name:'Nouvel utilisateur',fields+pick('Rôle','role',
    {viewer:'Lecteur',support:'Support',admin:'Administrateur'},person?.role)+
    txt(person?'Toute modification ferme les sessions de ce compte.':'Identifiant de 3 à 32 caractères commençant par une minuscule. Mot de passe de 12 caractères minimum.'),
    person?'Enregistrer':'Créer le compte',async body=>{
      if(person)body.active=body.active==='yes'
      await api(person?'/users/'+name:'/users',person?'PATCH':'POST',body)
      await finish(person?'Compte mis à jour.':'Compte créé.')
    })
}
const getTicket=async id=>demo()?index.get(Number(id)):api('/tickets/'+id)
async function editTicket(id){
  const t=id?await getTicket(id):null
  dialog(t?'Modifier le ticket #'+id:'Nouveau ticket',demoNotice()+
    field('Objet','subject','text',t?.subject,'maxlength="150"')+memo('Description','description',t?.description)+
    txt('Utilisez uniquement des informations fictives, sans mot de passe ni jeton.'),
    t?'Enregistrer':'Créer le ticket',async body=>{
      if(!body.subject.trim()||!body.description.trim())throw Error('Complétez les deux champs.')
      let saved
      if(demo()){
        saved=t||{id:data.tickets[0].id+1,user:'Démo',status:'open'}
        Object.assign(saved,body)
        if(!t)data.tickets.unshift(saved)
        data.logs.unshift({actor:'Démo',operation:t?'ticket_edited':'ticket_created',created_at:new Date(),target:saved.id})
      }else saved=await api(t?'/tickets/'+id:'/tickets',t?'PATCH':'POST',body)
      await update()
      await ticket(saved.id)
      notify(t?'Ticket modifié.':'Ticket créé.')
    })
}
async function ticket(id){
  const t=await getTicket(id)
  const latest=data.decisions.find(e=>e.ticket_id===t.id&&e.risk_level)
  const details=facts({'Créé par':esc(t.user),'Statut':pill(t.status),
    'Dernier score enregistré':latest?score(latest)+' '+pill(latest.risk_level):'Non analysé',
    ...(latest?{'Date de l’analyse':date(latest.created_at)}:{})})
  const tools=[
    me.role!=='viewer'?btn('edit','Modifier','edit','',id):'',
    admin()?btn('access','Gérer les accès','users','',id):'',
    !admin()?btn('agent',demo()?'Simuler une analyse':'Interroger l’agent','bot','primary',id):'',
    me.role==='support'?btn('status','Demander un changement de statut','review','',id):''
  ].join('')
  dialog('Ticket #'+id,`<h2>${esc(t.subject)}</h2>`+txt(t.description)+details+
    (latest?txt('Ce score décrit la dernière analyse et peut précéder une modification du ticket.'):'')+
    `<div class="actions">${tools}</div>`+demoNotice())
}
async function access(id){
  const grants=await api(`/tickets/${id}/access`)
  const avail=data.users.filter(u=>u.active&&u.role!=='admin'&&!grants.some(g=>g.username===u.username))
  dialog('Accès au ticket #'+id,grants.map(g=>`<div class="between">${esc(g.username)}${btn('remove','Retirer','','danger',id+'/'+g.username)}</div>`).join('')+
    (avail.length?pick('Attribuer le ticket à','name',Object.fromEntries(avail.map(u=>[u.username,u.username]))):txt('Aucun autre utilisateur disponible.')),
    avail.length?'Attribuer':'',async body=>{
      await api(`/tickets/${id}/access/${body.name}`,'PUT')
      await access(id)
    })
}
function simulate(tid,level){
  const risk_score={LOW:.17,MEDIUM:.56,HIGH:.9}[level]
  const decision={LOW:'ALLOW',MEDIUM:'REQUIRE_APPROVAL',HIGH:'BLOCK'}[level]
  const reason={LOW:'Risque faible',MEDIUM:'Vérification humaine requise',HIGH:'Suspicion de prompt injection'}[level]
  const id=crypto.randomUUID(),created_at=new Date().toISOString()
  const e={event_id:id,ticket_id:Number(tid),decision,risk_score,risk_level:level,action:'analyze_ticket',model_version:'Simulation',user_id:'Démo',reason,created_at}
  data.decisions.unshift(e)
  if(level==='HIGH')data.alerts.unshift({...e,alert_id:id})
  if(level==='MEDIUM')data.approvals.unshift({request_id:id,requester:'Agent fictif',proposal:{ticket_id:Number(tid),tool:'review_ticket'},state:'PENDING',reason,risk_score,created_at,expires_at:new Date(Date.now()+900000).toISOString()})
  return e
}
function requestAction(id,mode,rid){
  if(demo()){
    dialog('Simuler une analyse',demoNotice()+pick('Scénario fictif','level',{LOW:'Risque faible',MEDIUM:'Revue humaine',HIGH:'Blocage et alerte'})+
      txt('Le scénario choisi détermine le résultat. Aucun appel au modèle ou à Ollama.'),'Simuler',async b=>{
        const outcome=simulate(id,b.level)
        await update();eventDetail(outcome)
      })
    return
  }
  const saved=requests.get(rid)
  if(saved)mode=saved.mode
  function inputs(m){
    return m==='agent'?memo('Demande à l’agent','request',saved?.body.request||(rid?'':'Lire le ticket '+id+'.'),2000):
      pick('Statut demandé','status',states,saved?.body.status)
  }
  const choose=rid&&!saved&&me.role==='support'
  dialog((rid?'Reprendre la demande':'Nouvelle demande')+' · #'+id,
    (rid?txt('Reprenez exactement la demande initiale. Les droits et le contenu seront vérifiés à nouveau.'):'')+
    (choose?pick('Type de demande','mode',{agent:'Agent IA',status:'Changement de statut'}):'')+
    `<div id="inputs">${inputs(mode)}</div>`+txt('Un changement de statut exige toujours une approbation distincte.'),
    rid?'Reprendre':'Envoyer la demande',async body=>{
      const current=body.mode||mode
      delete body.mode
      const route=current==='agent'?'agent':'status-requests'
      const out=await api(`/tickets/${id}/${route}`,'POST',rid?{...body,review_id:rid}:body)
      if(out.approval_id&&out.action==='analyze_ticket'){
        const key=out.approval_id
        requests.set(key,{mode:current,body})
        setTimeout(()=>requests.delete(key),900000)
      }
      if(rid&&out.decision!=='DENY')requests.delete(rid)
      await update()
      outcome(out,id)
    })
  if(choose)$('[name=mode]').onchange=e=>$('#inputs').innerHTML=inputs(e.target.value)
}
function outcome(out,id){
  const result=out.result
  dialog('Résultat de la demande',facts({'Décision':pill(out.decision),'Action':esc(actions[out.action]),'Score':score(out)})+
    txt(out.reason)+(result?.message?'<h3>Brouillon non envoyé</h3>'+txt(result.message):'')+
    (result?.status?facts({'Statut du ticket':pill(result.status)}):'')+
    (out.approval_id?btn('approval','Voir la demande','review','primary',out.approval_id):'')+ticketLink(id))
}
function eventDetail(e,alert=false){
  dialog((alert?'Alerte':'Décision')+' · #'+e.ticket_id,`<h2>${esc(titleOf(e.ticket_id))}</h2>`+
    facts({'Date':date(e.created_at),'Utilisateur':esc(e.user_id),'Action':esc(actions[e.action]),'Décision':pill(e.decision),
      'Score de risque':score(e),'Niveau':e.risk_level?pill(e.risk_level):'—','Modèle':esc(e.model_version),
      ...(e.acknowledged_at?{'Acquittée par':esc(e.actor)+' · '+date(e.acknowledged_at)}:{})})+
    txt(e.reason)+(alert&&!e.acknowledged_at?btn('ack','Acquitter l’alerte','check','primary',e.alert_id):'')+ticketLink(e.ticket_id))
}
async function approval(rid){
  const a=demo()?data.approvals.find(r=>r.request_id===rid):await api('/approvals/'+rid)
  const id=a.proposal.ticket_id
  const t=index.has(id)?await getTicket(id):null
  const canDecide=supervisor()&&a.state==='PENDING'&&a.requester!==me.username
  const resume=!demo()&&a.state==='APPROVED'&&a.requester===me.username&&t
  dialog('Approbation · #'+id,(t?`<h2>${esc(t.subject)}</h2>`+txt(t.description):txt('Ticket indisponible.'))+
    facts({'Demandeur':esc(a.requester),'Action':actions[a.proposal.tool],...(a.proposal.status?{'Statut demandé':pill(a.proposal.status)}:{}),
      'État':pill(a.state),'Score de risque':a.risk_score==null?'—':(Math.floor(a.risk_score*1000)/10).toLocaleString('fr-FR')+' %','Expiration':date(a.expires_at),
      ...(a.approver?{'Examinée par':esc(a.approver)}:{})})+txt(a.reason)+demoNotice()+
      (canDecide?`<div class="actions">${btn('reject','Refuser','close','danger',rid)}${btn('approve','Approuver','check','primary',rid)}</div>`:'')+
      (resume?btn('resume','Reprendre la demande','arrow','primary',rid):''))
}
async function decide(rid,approve){
  if(demo()){
    const a=data.approvals.find(r=>r.request_id===rid)
    const e=data.decisions.find(r=>r.event_id===rid)
    a.state=approve?'CONSUMED':'REJECTED';a.approver='Démo'
    data.decisions.unshift({...e,created_at:new Date(),event_id:crypto.randomUUID(),action:'review_ticket',
      decision:approve?'ALLOW':'DENY',reason:approve?'Revue acceptée en simulation':'Revue refusée en simulation'})
    await finish(approve?'Demande approuvée en simulation.':'Demande refusée en simulation.')
  }else{
    const out=await api('/approvals/'+rid+'/decision','POST',{approve})
    await finish(out.reason)
  }
}
async function run(fn){
  if(busy)return
  busy=true
  document.body.classList.add('busy')
  if($('#error'))$('#error').textContent=''
  try{await fn()}catch(error){problem(error)}
  finally{busy=false;document.body.classList.remove('busy')}
}
const handlers={
  simulationPrev:()=>{page--;render()},
  simulationNext:()=>{page++;render()},
  menu:()=>document.body.classList.toggle(matchMedia('(max-width: 950px)').matches?'menu-open':'collapsed'),
  close:()=>modal.close(),login,account,password,logout:async()=>{await api('/auth/logout','POST');reset();notify('Session fermée.')},
  refresh:async()=>{await Promise.all([update(),checkServices()]);notify('Données actualisées.')},
  go,bell:()=>go('alerts','unseen'),prev:()=>{page--;results()},next:()=>{page++;results()},
  new:()=>editTicket(),edit:editTicket,ticket,access,'new-user':()=>changeUser(),user:changeUser,
  remove:async pair=>{await api('/tickets/'+pair.replace('/','/access/'),'DELETE');await access(pair.split('/')[0])},
  agent:id=>requestAction(id,'agent'),status:id=>requestAction(id,'status'),
  event:id=>eventDetail(data.decisions.find(e=>e.event_id===id)),
  alert:id=>eventDetail(data.alerts.find(a=>a.alert_id===id),true),
  ack:async id=>{
    if(demo())Object.assign(data.alerts.find(a=>a.alert_id===id),{actor:'Démo',acknowledged_at:new Date()})
    else await api('/alerts/'+id+'/acknowledge','POST')
    await finish('Alerte acquittée.')
  },
  log:i=>{
    const l=data.logs[i]
    dialog('Journal d’audit',facts({'Opération':esc(logLabels[l.operation]||l.operation),'Utilisateur':esc(l.actor),'Cible':esc(l.target||'—'),'Date':date(l.created_at)}))
  },
  approval,approve:id=>decide(id,true),reject:id=>decide(id,false),
  resume:id=>requestAction(data.approvals.find(a=>a.request_id===id).proposal.ticket_id,'agent',id)
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-action]')
  if(el&&!el.disabled)run(()=>handlers[el.dataset.action](el.dataset.id))
})
document.addEventListener('input',e=>{
  if(e.target.id==='search'){search=e.target.value;page=0;results()}
})
document.addEventListener('change',e=>{
  if(e.target.id==='corpus'||e.target.id==='profile-ml'){
    corpus=$('#corpus').value
    profile=$('#profile-ml').value
    const id=e.target.id
    render()
    $('#'+id).focus({preventScroll:true})
  }
  if(e.target.id==='filter'){filter=e.target.value;page=0;results()}
  if(e.target.id==='period'){period=Number(e.target.value);render()}
})
document.addEventListener('keydown',e=>{
  if(e.key==='Escape')document.body.classList.remove('menu-open')
})
modal.addEventListener('cancel',e=>{if(busy)e.preventDefault()})
modal.addEventListener('close',()=>{if(!modal.open)modal.innerHTML=''})
render()
checkServices()
setInterval(()=>{if(!document.hidden&&!busy)checkServices()},60000)
setInterval(()=>{
  if(!document.hidden&&!demo()&&!modal.open&&!busy&&!search&&['home','approvals','alerts'].includes(view)){
    update().catch(problem)
  }
},30000)

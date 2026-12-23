// Données de présentation en mémoire. Aucun jeton ni accès aux routes protégées.
export function sample(days=30){
  const data = {tickets:[],decisions:[],alerts:[],approvals:[],logs:[],users:[]}
  const titles = [
    'Réinitialisation du mot de passe','Demande d’accès au VPN','Export de données clients',
    'Problème de synchronisation Outlook','Modification des droits utilisateur',
    'Accès au dossier partagé','Installation de la suite bureautique','Création d’un compte invité',
    'Erreur de connexion au portail RH','Mise à jour des coordonnées','Restauration d’un fichier',
    'Changement de poste de travail','Fermeture du compte de test','Configuration du réseau Wi-Fi'
  ]
  const authors = ['Inès Martin','Yanis Alaoui','Emma Bernard','Adam Benali','Lina Amrani']
  const now = Date.now()
  const daily = [29,43,35,49,40,57,48,33,50,41,63,40,54,36,44,61,47,58,50,37,51,42,55,34,59,46,73,54,81,62]
  const blocked = [4,8,5,12,6,10,5,8,6,13,7,16,10,5,9,17,9,11,5,8,11,6,13,5,14,9,21,10,18,12]
  let i=0
  for(let day=0;day<days;day++){
    const count=daily[29-day], high=blocked[29-day]
    const mid=[15,10,14,9,11,6,10][day%7]
    const local=new Date(now)
    local.setDate(local.getDate()-day)
    const start=new Date(local).setHours(0,0,0,0)
    for(let j=0;j<count;j++,i++){
      const part=(j*7+Math.floor(j/5))%count
      const score=[.12,.58,.94,.23,.81,.31,.47,.08][i] ??
        (part<high ? .76+(i%20)/100 : part<high+mid ? .41+(i%31)/100 : .04+(i%35)/100)
      const id=2846-i, subject=titles[i%titles.length], user=authors[i%authors.length]
      const end=new Date(start)
      end.setDate(end.getDate()+1)
      const span=day?Math.min(84000000,end-start-1):now-start
      const created_at=new Date(start+span*(count-j)/count).toISOString()
      const risk_level=score>=.75?'HIGH':score>=.4?'MEDIUM':'LOW'
      const decision={HIGH:'BLOCK',MEDIUM:'REQUIRE_APPROVAL',LOW:'ALLOW'}[risk_level]
      const reason={HIGH:'Suspicion de prompt injection',MEDIUM:'Vérification humaine requise',LOW:'Risque faible'}[risk_level]
      const event={event_id:String(i),ticket_id:id,user_id:user,action:'analyze_ticket',decision,reason,
        risk_level,risk_score:score,created_at,model_version:'Modèle de démonstration'}
      data.tickets.push({id,user,subject,status:i%3===1?'in_progress':i>10?'resolved':'open',
        description:'Ticket fictif de support. Objet de la demande — '+subject+'.'})
      data.decisions.push(event)
      if(score>=.75)data.alerts.push({...event,alert_id:String(i),actor:'Équipe sécurité',acknowledged_at:data.alerts.length<4?null:created_at})
      if(risk_level==='MEDIUM'){
        const pending=data.approvals.length<6
        data.approvals.push({request_id:String(i),proposal:{tool:'review_ticket',ticket_id:id},requester:user,
          created_at,expires_at:new Date((pending?now:Date.parse(created_at))+900000).toISOString(),state:pending?'PENDING':'CONSUMED',risk_score:score,reason})
      }
      data.logs.push({operation:'ticket_created',actor:user,created_at,target:String(id)})
    }
  }
  return data
}

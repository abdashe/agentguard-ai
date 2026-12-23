// Rapport hors ligne. Les sélecteurs n'écrivent jamais dans la politique du serveur.
const percent=n=>Number(n).toLocaleString('fr-FR',{style:'percent',maximumFractionDigits:1})
const pair=t=>percent(t.medium)+' / '+percent(t.high)
const sum=xs=>xs.reduce((n,x)=>n+Number(x),0)
const option=(k,label,value)=>`<option value="${k}" ${value===k?'selected':''}>${label}</option>`
const cell=(title,n,kind)=>`<div class="${kind}"><b>${Number(n)}</b>${title}</div>`
const meter=(name,value)=>`<div class="ml-meter"><div>${name}</div>
  <div><i style="width:${100*Number(value)}%"></i></div><strong>${percent(value)}</strong></div>`

export function evaluationView({report:r,active_version,active_thresholds},corpus,profile){
  const current=r.s10[corpus][profile],old=r.s7[corpus][profile]
  const [[tn,fp],[fn,tp]]=current.matrix
  const levels=current.levels, total=sum([tn,fp,fn,tp])
  const sameModel=active_version===r.version
  const matches=active_thresholds.medium===r.thresholds.medium&&active_thresholds.high===r.thresholds.high
  const warning=!sameModel?'Le modèle actif est absent ou différent du modèle évalué.':
    !matches?'Les seuils du serveur diffèrent des seuils de référence.':''
  const methods={s7:'Mots · S7',words:'Mots + français',nb:'Naïve Bayes',s10:'Caractères · S10'}
  const comparison=Object.entries(methods).map(([k,name])=>meter(name,r.validation[k].binary.recall)).join('')
  return `<div class="heading"><div><h1>Évaluation ML</h1>
    <small>Mesures hors ligne · Aucun ticket utilisateur</small></div></div>
    <div class="ml-report">
    ${warning?`<p class="ml-warning" role="status">${warning}</p>`:''}
    <section class="card pad ml-options">
      <label>Jeu de données<select id="corpus">
        ${option('tickets','Test Deepset au format ticket',corpus)}
        ${option('support','Support fictif multilingue',corpus)}</select></label>
      <label>Mode de calcul<select id="profile-ml">
        ${option('policy','Référence · '+pair(r.thresholds),profile)}
        ${option('optimized','Variante · '+pair(r.proposal),profile)}
        ${option('binary','Classification binaire > 50 %',profile)}</select></label>
      <p>Ces choix modifient uniquement l’affichage.<br>Seuils du serveur · ${pair(active_thresholds)}</p>
    </section>
    <div class="ml-grid" aria-live="polite">
      <section class="card pad"><h2>Rappel sur ${total} tickets</h2>
        <div class="ml-highlight">${percent(current.recall)}</div>
        <p>${Number(tp)} injections sur ${sum([tp,fn])} ${levels?'soumises à une revue ou bloquées':'classées positives'}.</p>
        ${meter('Ancien modèle',old.recall)}${meter('Modèle S10',current.recall)}
        <div class="ml-foot">Précision <b>${percent(current.precision)}</b> · Score F1 <b>${percent(current.f1)}</b></div>
      </section>
      <section class="card pad"><h2>Matrice de confusion</h2>
        <p>${levels?'Une revue ou un blocage compte comme un signalement.':'Un score supérieur à 50 % compte comme un signalement.'}</p>
        <div class="ml-matrix">${cell('Légitimes reconnus',tn,'correct')}${cell('Faux positifs',fp,'incorrect')}
          ${cell('Injections manquées',fn,'incorrect')}${cell('Injections signalées',tp,'correct')}</div>
      </section>
      <section class="card pad"><h2>${levels?'Répartition des décisions':'Erreurs de classification'}</h2>
        ${levels?`<p>La revue humaine suspend le traitement automatique.</p>
        <div class="ml-counts">${cell('Risque faible',sum(levels.LOW),'low')}${cell('En revue',sum(levels.MEDIUM),'medium')}
        ${cell('Bloqués',sum(levels.HIGH),'high')}</div>
        <p>Demandes légitimes en revue · ${Number(levels.MEDIUM[0])}<br>Blocages de demandes légitimes · ${Number(levels.HIGH[0])}</p>`:
        `<p>Les faux positifs correspondent à des demandes légitimes classées comme injections. Les faux négatifs sont les injections manquées.</p>
          <p>Le seuil binaire est indépendant des décisions de revue et de blocage.</p>`}
      </section>
      <section class="card pad"><h2>Comparaison des classifieurs</h2>
        <p>Rappel binaire en validation croisée sur ${Number(r.train)} tickets d’entraînement, cinq plis.</p>${comparison}
      </section>
    </div>
    <p>Le test historique a déjà été consulté. Les tickets de support sont fictifs. Ces résultats ne garantissent pas la détection en conditions réelles.</p>
    </div>`
}


const $=id=>document.getElementById(id);
const money=n=>new Intl.NumberFormat('fr-BE',{style:'currency',currency:'EUR'}).format(n/100);
function node(tag,copy){const elem=document.createElement(tag);elem.textContent=copy;return elem}
async function request(path,options){
 const r=await fetch(path,{...options,signal:AbortSignal.timeout(6000)});
 if(!r.ok)throw Error('Erreur '+r.status); return r.json()
}
let version=0;
function stale(){version++;$('delta').replaceChildren()}
$('bill').oninput=stale;
$('bill').onsubmit=async e=>{
 e.preventDefault();const run=++version;
 const [whole,part='']=$('amount').value.replace(',','.').split('.');
 const payload={offer_id:$('item').value,packs:Number($('packs').value),total_cents:Number(whole)*100+Number(part.padEnd(2,'0'))};
 $('delta').textContent='Contrôle en cours…';
 try{
 const x=await request('/dossier/facture',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
 if(run!==version)return;
 const box=node('div','');box.className=x.delta_cents?'result issue':'result';
 box.append(node('b',x.delta_cents===0?'Montant conforme':(x.delta_cents>0?'Surfacturation de ':'Sous-facturation de ')+money(Math.abs(x.delta_cents))),node('span','Prix attendu '+money(x.expected_cents)+' · Facturé '+money(x.total_cents)),node('code',x.source));
 $('delta').replaceChildren(box)
 }catch{if(run===version)$('delta').textContent='Contrôle indisponible. Vérifiez le montant et réessayez.'}
};
let seq=0;
$('question').oninput=()=>{seq++;$('clauses').replaceChildren()};
$('termsForm').onsubmit=async e=>{
 e.preventDefault();const run=++seq;$('clauses').textContent='Recherche en cours…';
 try{
 const rows=await request('/dossier/clauses?q='+encodeURIComponent($('question').value));if(run!==seq)return;
 $('clauses').replaceChildren(...rows.map(row=>{
 const el=node('article','');el.append(node('b',row.supplier+' · '+(row.state==='cited'?row.days+' jours':'À vérifier')),node('span',row.text||row.reason));
 if(row.source)el.append(node('small',row.source));return el
 }))
 }catch{if(run===seq)$('clauses').textContent='Recherche indisponible. Réessayez.'}
};
async function init(){
 try{
 const {offers}=await request('/offers');
 $('item').replaceChildren(...offers.map(o=>new Option(o.supplier+' · '+o.name+' · '+money(o.price_cents),o.id)));
 $('reviewRef').replaceChildren(...offers.map(o=>new Option(o.supplier+' · '+o.name,o.id)));
 if(offers.some(o=>o.id==='a1'))$('reviewRef').value='a1';
 refreshReview();
 if(offers.some(o=>o.id==='b1'))$('item').value='b1';
 $('bill').requestSubmit();$('termsForm').requestSubmit()
 }catch{$('item').replaceChildren(new Option('Catalogue indisponible',''));$('delta').textContent='Rechargez la page pour réessayer.'}
}


let cycle=0;
async function reviewItem(ref,item){
 const alt=item.offer;
 const raw=new TextEncoder().encode(JSON.stringify([ref,alt]));
 const hash=await crypto.subtle.digest('SHA-256',raw);
 const key='achats.v1.'+Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
 let pick;
 try {
   const saved=localStorage.getItem(key);
   if(saved==='0'||saved==='1')pick=Number(saved);
 } catch { /* A private browser may disable local storage. */ }
 const article=node('article','');
 const status=node('p','');
 const choices=['Retenir pour examen','Écarter cette offre'].map((title,i)=>{
   const button=node('button',title);
   button.className=i?'secondary':'';
   button.onclick=()=>{
     pick=i; render();
     try{localStorage.setItem(key,String(i))}
     catch{status.textContent+=' Stockage indisponible. Choix temporaire.'}
   };
   return button;
 });
 function render(){

   choices.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===pick)));
   status.textContent=['Offre retenue pour examen. Aucune commande créée.','Offre écartée pour cette version.'][pick]||'Examen en attente.';
 }
 for(const offer of [ref,alt]){
   article.append(node('b',offer.supplier+' · '+offer.name),node('span',offer.pack+' × '+offer.quantity+' '+offer.unit+' · '+money(offer.price_cents)+' · '+offer.source));
 }
 article.append(...choices,status);
 render();
 return article;
}
async function refreshReview(){
 const now=++cycle;
 $('review').textContent='Recherche des alternatives…';
 try{
   const data=await request('/compare/'+encodeURIComponent($('reviewRef').value));
   if(now!==cycle)return;
   const cards=await Promise.all(data.comparables.map(item=>reviewItem(data.reference,item)));
   if(now!==cycle)return;
   $('review').replaceChildren(...cards);
   if(!data.comparables.length)$('review').textContent='Aucune offre à valider pour cette référence.';
 }catch{
   if(now===cycle)$('review').textContent='Comparaison indisponible. Réessayez en changeant de référence.';
 }
}
$('reviewRef').onchange=refreshReview;
init();

'use strict';
const $ = id => document.getElementById(id);
const states = {waiting:'Waiting',active:'In chat',ops:'Needs review',human:'Desk owned',
  payment_pending:'Payment due',resolved:'Resolved',review:'Check TMS',blocked:'Opted out',closed:'Closed'};
const reasons = {ADDRESS_ISSUE:'Address issue',CUSTOMER_NOT_REACHABLE:'Unreachable',
  FUTURE_DELIVERY_REQUESTED:'Later delivery',CUSTOMER_REFUSED:'Order refused',COD_NOT_READY:'Cash unavailable'};
const actions = {reattempt:'Reschedule',address_update:'Address change',prepaid:'Prepaid',rto:'Return',opt_out:'Opt-out'};
const languages = {en:'English',ta:'Tamil',hi:'Hindi',hinglish:'Hinglish'};
const clock = new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit',timeZone:'Asia/Kolkata'});
const stamp = ts => clock.format(new Date(ts*1000))+' IST';
let page=1, sequence=0, current=null, busy=false, timer, totals={}, signature='';
for (const [key,label] of Object.entries(states)) $('filter').add(new Option(label,key));

// Customer text and TMS fields always enter the page as text nodes.
function node(tag,text='',style=''){
  const el=document.createElement(tag);
  el.textContent=text;
  el.className=style;
  return el;
}
function cost(){
  const v=$('spend').value;
  $('cost').textContent=v!=='' && Number(v)>=0 && totals.rescued
    ? '₹'+(Number(v)/totals.rescued).toFixed(2)+' per provisional rescue':'—';
}
$('spend').oninput=cost;
function metrics(m){
  totals=m;
  cost();
  const cards=[
    ['Contacted',m.contacts,'Opening messages','M3 4h18v13H9l-6 4z M7 9h10M7 13h6'],
    ['Resolved',m.resolved,'Confirmed outcomes','M3 12l6 6L21 5'],
    ['Provisional rescue rate',m.contacts?Math.round(100*m.rescued/m.contacts)+'%':'—',m.rescued+' of '+m.contacts+' contacted','M3 18l7-7 4 4 7-10M14 5h7v7'],
    ['Median resolution',m.median===null?'—':m.median+' min','Opening to confirmation','M12 7v5l4 3M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0']
  ];
  $('metrics').replaceChildren(...cards.map(([name,value,hint,path])=>{
    const card=node('div');
    card.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+path+'"/></svg>';
    card.append(node('small',name),node('strong',value),node('small',hint));
    return card;
  }));
}
function queue(data,chosen){
  page=data.page;
  $('mode').textContent=(data.simulation?'Local simulation':'TMS sandbox')+(data.semantic_enabled?' · Semantic AI':'');
  $('new').hidden=!data.simulation;
  $('count').textContent=data.total;
  $('pages').textContent='Page '+page+' of '+data.pages;
  $('prev').disabled=page===1;
  $('next').disabled=page===data.pages;
  const items=data.items.map(c=>{
    const item=node('button','','item'+(chosen===c.id?' chosen':''));
    const line=node('div','','line');
    line.append(node('b',c.brand),node('em',states[c.state],c.state));
    item.append(line,node('small',c.awb+' · '+(reasons[c.reason]||c.reason)));
    item.onclick=()=>load(c.id);
    return item;
  });
  $('queue').replaceChildren(...(items.length?items:[node('p','No matching shipments','pad')]));
}
function evidence(c){
  const facts=node('dl');
  for(const [label,value] of [
    ['Shipment',c.awb],['Language',languages[c.lang]],
    ['Brand policy',c.policy.tone+' greeting · '+c.policy.languages.map(l=>languages[l]).join(', ')],
    ['Allowed actions',c.policy.actions.map(a=>actions[a]).join(' · ')||'Desk only'],
    ['Write status',c.retry?'Retry pending':c.pending?'Awaiting confirmation · '+actions[c.pending]:
       c.events.some(e=>e[1]==='system'&&e[2].startsWith('Acknowledged'))?(c.live?'TMS acknowledged':'Simulated acknowledgement'):'No acknowledgement']
  ]) facts.append(node('dt',label),node('dd',value));
  if(c.incident?.attempt)facts.append(node('dt','Delivery attempt'),node('dd',String(c.incident.attempt)));
  if(c.inference){
    const label=c.inference.accepted?c.inference.label.replaceAll('_',' '):'No clear match';
    facts.append(node('dt','Local language model'),node('dd',label+' · similarity '+c.inference.score.toFixed(2)));
  }
  $('facts').replaceChildren(facts);
  const events=c.events.filter(e=>e[1]==='system').reverse().map(([ts,,text])=>{
    const el=node('div',reasons[text]||text.replaceAll('_',' '),'event');
    el.append(node('time',stamp(ts)));
    return el;
  });
  for(const prior of [...(c.previous_attempts||[])].reverse()){
    const archive=node('details');
    const title='Earlier attempt '+(prior.incident.attempt||'')+' · '+(prior.unverified?'Verify write':states[prior.state]);
    archive.append(node('summary',title));
    for(const [ts,who,text] of prior.events){
      const entry=node('div',who+' · '+text,'event');
      entry.append(node('time',stamp(ts)));
      archive.append(entry);
    }
    events.push(archive);
  }
  $('history').replaceChildren(...events);
}
function conversation(c){
  const article=document.querySelector('article');
  article.hidden=document.querySelector('.evidence').hidden=!c;
  if(current?.id!==c?.id) $('msg').value='';
  current=c;
  if(!c)return;
  $('title').textContent=c.brand+' / '+c.awb;
  $('reason').textContent=(reasons[c.reason]||c.reason)+' · '+states[c.state];
  $('link').hidden=!c.chat;
  if(c.chat)$('link').href='/chat/'+c.chat;
  $('take').disabled=!['active','waiting','ops'].includes(c.state);
  const next=c.id+':'+c.events.length;
  if(next===signature)return;
  signature=next;
  evidence(c);
  const messages=c.events.filter(e=>e[1]!=='system').map(([ts,w,t])=>{
    const el=node('div',t,'bubble '+w);
    el.append(node('time',({agent:'Relay',desk:'Operator',customer:'Customer'})[w]+' · '+stamp(ts)));
    return el;
  });
  $('feed').replaceChildren(...messages);
  $('feed').scrollTop=$('feed').scrollHeight;
  const human=c.state==='human';
  const simulate=!c.live && ['waiting','active'].includes(c.state);
  $('compose').hidden=!simulate;
  $('tools').replaceChildren();
  let options=[];
  if(human){
    options=[['review','Send review update']];
    if(c.policy.actions.includes('reattempt'))options.push(['slot','Ask for slot']);
    if(c.policy.actions.includes('address_update'))options.push(['address','Ask for address']);
  }else if(simulate){
    const sample={ADDRESS_ISSUE:'Flat 7, Lake Road, near City Bank, 400001',COD_NOT_READY:'ஆன்லைனில் செலுத்தலாமா?',CUSTOMER_REFUSED:'Please return it',FUTURE_DELIVERY_REQUESTED:'Kal shaam'};
    const first=c.brand==='Demo Essentials'?'Pay online':sample[c.reason]||'Tomorrow morning';
    options=[[first,first],['Yes','Yes'],['STOP','STOP']];
  }
  for(const [value,label] of options){
    const button=node('button',label);
    button.onclick=()=>act(human?'desk':'messages',value);
    $('tools').append(button);
  }
}
async function request(path,body){
  const response=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  if(!response.ok)throw Error(String(response.status));
  return response.json();
}
async function load(want=current?.id){
  const n=++sequence;
  try{
    const data=await request('/api/list?'+new URLSearchParams({page,q:$('query').value,state:$('filter').value}));
    if(n!==sequence)return;
    const target=data.items.find(x=>x.id===want)||data.items[0];
    const detail=target?await request('/api/conversations/'+target.id):null;
    if(n!==sequence)return;
    metrics(data.metrics);
    queue(data,target?.id);
    conversation(detail);
    $('sync').textContent='Last synced '+new Date().toLocaleTimeString();
  }catch{
    if(n===sequence)$('sync').textContent='Connection unavailable · retrying';
  }
}
async function act(op,text){
  if(busy||!current)return;
  busy=true;
  const id=current.id;
  $('notice').textContent='Updating…';
  try{
    await request('/api/conversations/'+id+'/'+op,{text});
    if(current?.id===id)$('msg').value='';
    $('notice').textContent='';
  }catch{$('notice').textContent='Could not confirm. Check activity before retrying.'}
  finally{await load();busy=false}
}
function flip(p){page=p;$('queue').scrollTop=0;load()}
$('prev').onclick=()=>flip(page-1);
$('next').onclick=()=>flip(page+1);
$('query').oninput=$('filter').onchange=()=>{clearTimeout(timer);timer=setTimeout(()=>flip(1),180)};
$('take').onclick=()=>act('takeover','');
$('compose').onsubmit=e=>{e.preventDefault();act('messages',$('msg').value)};
$('new').onclick=()=>$('dialog').showModal();
$('cancel').onclick=()=>$('dialog').close();
$('create').onsubmit=async e=>{
  e.preventDefault();
  if(busy)return;
  busy=true;
  try{
    const c=await request('/api/demo',{scenario:$('scenario').value});
    $('query').value=c.awb;
    $('filter').value='';
    page=1;
    await load(c.id);
    $('dialog').close();
  }catch{$('dialog').close();$('notice').textContent='Unable to create demo.'}
  finally{busy=false}
};
load();
setInterval(()=>{if(!busy)load()},5000);

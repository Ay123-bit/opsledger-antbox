const $=id=>document.getElementById(id);
let session=null, pending=null, busy=false;
function message(who,text) {
  const row=document.createElement('div'); row.className='message '+who;
  const label=document.createElement('small'); label.textContent=who==='user'?'YOU':'OPS AGENT';
  const content=document.createElement('div'); content.textContent=text;
  row.append(label,content); $('messages').append(row); $('messages').scrollTop=$('messages').scrollHeight;
}
function start() { message('agent','Hello. Ask about a policy or share an order ID to review a refund.'); }
function trace(items,metrics) {
  const root=$('trace'); root.replaceChildren();
  if(metrics) {
    const summary=document.createElement('p');summary.className='hint';
    summary.textContent='Request '+metrics.duration_ms+' ms · Tokens '+(metrics.model_tokens??'unavailable')+' · USD '+(metrics.cost_usd??'unavailable');
    root.append(summary);
  }
  if(!items.length) { const p=document.createElement('p');p.className='empty';p.textContent='No backend tools needed.';root.append(p);return; }
  items.forEach((item,i)=>{
    const el=document.createElement('details');el.className='step';
    const title=document.createElement('summary');title.textContent=String(i+1).padStart(2,'0')+'  '+item.tool+(item.duration_ms==null?'':' · '+item.duration_ms+' ms');
    const body=document.createElement('pre');body.textContent=JSON.stringify(item,null,2);
    el.append(title,body);root.append(el);
  });
}
async function post(path,data) {
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,session,chaos:$('chaos').checked})});
  const result=await r.json(); if(!r.ok) throw new Error(result.error || 'Request failed');
  if(result.session) session=result.session;
  return result;
}
function showApproval(p) {
  pending=p;
  const btn=document.createElement('button');btn.className='review';btn.textContent='Review and approve ₹'+(p.cents/100).toFixed(2);
  btn.onclick=()=>{
    $('approvalText').textContent='Issue ₹'+(p.cents/100).toFixed(2)+' for order '+p.orderId+'?';
    $('approval').showModal();
  };
  $('messages').append(btn);$('messages').scrollTop=$('messages').scrollHeight;
}
async function send(text) {
  if(busy || !text.trim()) return;
  busy=true; pending=null;
  document.querySelectorAll('.review').forEach(b=>b.remove());
  message('user',text);$('input').value='';$('send').disabled=true;
  try {
    const r=await post('/api/chat',{message:text});message('agent',r.reply);trace(r.trace,r.metrics);
    if(r.approval) showApproval(r.approval);
  } catch(e) { message('agent',e.message); }
  finally { busy=false;$('send').disabled=false; }
}
async function ledger() {
  const rows=await (await fetch('/api/orders')).json();
  $('orders').replaceChildren();
  rows.forEach(o=>{
    const tr=document.createElement('tr');
    [o.id,o.item,o.tier,o.delivered,'₹'+(o.cents/100).toFixed(2),o.shipment,o.refunded_cents==null?'—':'₹'+(o.refunded_cents/100).toFixed(2)].forEach(v=>{
      const td=document.createElement('td');td.textContent=v;tr.append(td);
    });$('orders').append(tr);
  });
}
$('form').onsubmit=e=>{e.preventDefault();send($('input').value);};
document.querySelectorAll('[data-preset]').forEach(b=>b.onclick=()=>send(b.dataset.preset));
$('dismiss').onclick=()=>$('approval').close();
$('confirm').onclick=async()=>{
  if(!pending || busy) return;
  const p=pending;pending=null;busy=true;$('approval').close();
  document.querySelectorAll('.review').forEach(b=>b.remove());
  try {
    const r=await post('/api/approve',{orderId:p.orderId,token:p.token});
    message('agent',r.reply);trace(r.trace,r.metrics);await ledger();
  } catch(e) { message('agent',e.message); }
  finally {busy=false;}
};
$('reset').onclick=async()=>{
  if(busy) return;
  session=null;pending=null;$('messages').replaceChildren();$('trace').replaceChildren();start();
};
async function init() {
  start();await ledger();
  const docs=await (await fetch('/api/policies')).json();
  docs.forEach(p=>{
    const el=document.createElement('div');el.className='policy';
    const h=document.createElement('strong');h.textContent=p.id+' · '+p.title+' §'+p.section;
    const t=document.createElement('p');t.textContent=p.text+' Effective '+p.effective+'.';
    el.append(h,t);$('policies').append(el);
  });
}
init().catch(e=>message('agent','Could not load workspace: '+e.message));

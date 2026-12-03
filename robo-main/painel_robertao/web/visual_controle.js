"use strict";
const ve=id=>document.getElementById(id);
let zoomMember=null,zoomFrame=0,safetyTimer=null,safetyDeadline=null;
let limitsSnapshot=null;
let timingSnapshot=null;const timingObserved={};
function updateSafetyBanner(){const b=ve('safety-exception-banner'),changed=Object.entries(timingObserved).filter(([id,v])=>v&&(!v.contato||!v.wifi||!v.prazo)).map(([id])=>id);const desired=timingSnapshot&&(!timingSnapshot.connection_timeout||!timingSnapshot.pwm_timeout);b.hidden=!desired&&!changed.length;b.textContent='LIMITES DE TEMPO SUSPENSOS '+(desired?'na configuracao geral. ':'')+(changed.length?'Ultima confirmacao: '+changed.join(', ')+'. ':'')+'Consulte Seguranca para confirmar cada membro ou restaurar.';}
function observeTimingMember(id,s){if(s)timingObserved[id]=s;updateSafetyBanner();}
function observeSafety(h){observeTimingMember('cabeca',h?.seguranca);}
function visualTransform(id,value){const node=ve(id);if(node)node.setAttribute('transform',value);}
function animateRobot(pose){
 const value=(key,fallback=0)=>Number.isFinite(pose[key])?pose[key]:fallback;
 const relative=(key,fallback=0)=>value(key,fallback)-(state.joints.find(j=>j.id===key)?.rest??fallback);
 visualTransform('viz-trunk',`rotate(${(relative('estomago.tronco',129)*.35+relative('estomago.rotacao',95)*.18)} 230 285)`);
 visualTransform('viz-head',`rotate(${relative('cabeca.pescoco_h',90)*.3} 230 160) translate(0 ${relative('cabeca.pescoco_v',60)*.08})`);
 visualTransform('viz-jaw',`translate(0 ${(value('cabeca.mandibula',125)-115)*.28})`);
 visualTransform('viz-lip',`translate(0 ${relative('cabeca.labio',5)*-.3})`);
 for(const side of ['e','d']){
  const prefix='braco_'+side+'.',sign=side==='e'?1:-1;
  visualTransform('viz-arm-'+side,`rotate(${sign*(relative(prefix+'rotacao',90)*.5+(180-value('estomago.lateral_'+side,180))*.7+(180-value('estomago.frente_'+side,180))*.3)})`);
  visualTransform('viz-elbow-'+side,`rotate(${sign*relative(prefix+'biceps',side==='e'?170:105)*.6} 0 48)`);
  visualTransform('viz-wrist-'+side,`rotate(${sign*relative(prefix+'punho',180)*.4})`);
  for(const finger of ['mindinho','anelar','medio','indicador','polegar'])visualTransform('viz-'+side+'-'+finger,`rotate(${sign*(180-value(prefix+finger,180))*.7})`);
  visualTransform('viz-brow-'+side,`translate(0 ${relative('cabeca.sobrancelha_'+side,side==='e'?80:75)*.15*(side==='d'?-1:1)})`);
  visualTransform('viz-testa-'+side,`rotate(${relative('cabeca.testa_'+side,side==='e'?84:137)*.35} ${side==='e'?197:261} 73)`);
  visualTransform('viz-cheek-'+side,`translate(0 ${relative('cabeca.bochecha_'+side,90)*.12*(side==='d'?-1:1)})`);
  visualTransform('viz-upper-'+side,`translate(0 ${relative('cabeca.palpebra_sup_'+side,side==='e'?5:30)*(side==='e'?.22:-.33)})`);
  visualTransform('viz-lower-'+side,`translate(0 ${relative('cabeca.palpebra_inf_'+side,side==='e'?45:10)*(side==='e'?.2:-.25)})`);
  ve('eye-'+side).setAttribute('cy',112+relative('cabeca.olho_'+side+'_v',side==='e'?90:100)*.15*(side==='d'?-1:1));
 }
 const member=ve('device').value;
 if(member!==zoomMember){
  zoomMember=member;cancelAnimationFrame(zoomFrame);
  const svg=ve('robot-preview'),from=svg.getAttribute('viewBox').split(' ').map(Number);
  const to={cabeca:[145,42,170,155],braco_e:[82,170,140,175],braco_d:[238,170,140,175],estomago:[135,160,190,155]}[member]||[0,0,460,360];
  const begin=performance.now();
  function frame(now){const t=Math.min(1,(now-begin)/250),u=t*t*(3-2*t);svg.setAttribute('viewBox',from.map((x,i)=>x+(to[i]-x)*u).join(' '));if(t<1)zoomFrame=requestAnimationFrame(frame);}
  zoomFrame=requestAnimationFrame(frame);
 }
}
async function readSafety(refresh=false){
 try{
  if(refresh){paintUnified(await api('/hardware/connect',{method:'POST'}));if(typeof paintTrunk==='function')paintTrunk(await api('/trunk/connect',{method:'POST'}));}
  const result=await api('/safety/global');
  if(!timingSnapshot||timingSnapshot.revision!==result.revision){ve('safety-connection').checked=result.connection_timeout;ve('safety-pwm').checked=result.pwm_timeout;}
  timingSnapshot=result;
  ve('safety-login').hidden=true;ve('safety-controls').hidden=false;
  ve('safety-report').textContent='Configuracao geral R'+result.revision+'. Confira abaixo os membros que confirmaram; desconectados ficam pendentes ate liberar explicitamente.';
  const parent=ve('safety-members');parent.replaceChildren();
  for(const [id,m] of Object.entries(result.members)){const row=document.createElement('p');row.textContent=({cabeca:'Cabeca',tronco:'Tronco',braco_e:'Braco esquerdo',braco_d:'Braco direito'}[id]||id)+': '+(m.confirmed?'CONFIRMADO':m.state==='not_integrated'?'SEM CONTROLE FISICO INTEGRADO':'PENDENTE')+(m.firmware?' / '+m.firmware:'')+(m.reason?' / '+m.reason:'');parent.append(row);observeTimingMember(id,m.timers);}
  updateSafetyBanner();
  if(!limitsSnapshot)await loadSafetyLimits();
 }catch(e){ve('safety-login').hidden=false;ve('safety-controls').hidden=true;limitsSnapshot=null;ve('safety-limits-members').replaceChildren();ve('safety-report').textContent=e.message;}
}
async function applySafety(restore){
 if(!restore&&!ve('safety-confirm').checked)throw Error('Confirme supervisao presencial e corte fisico.');
 if(!restore&&!confirm('Aplicar a configuracao de tempos a todos os membros integrados? Desabilitar limites permite manter o controle/PWM sem contato. Nao habilita nem retoma movimentos.'))return;
 if(!timingSnapshot)throw Error('Consulte a configuracao geral.');
 const result=await api('/safety/global',{method:'POST',body:JSON.stringify({connection_timeout:restore||ve('safety-connection').checked,pwm_timeout:restore||ve('safety-pwm').checked,revision:timingSnapshot.revision,confirmed:true})});
 await readSafety();
 const pending=Object.entries(result.application||{}).filter(([id,v])=>v!=='confirmed').map(([id,v])=>id+': '+v);
 if(pending.length)toast('Configuracao salva; pendencias: '+pending.join('; '),true);
}

function renderSafetyLimits(member,existing=null){
 const section=existing||document.createElement('details');section.className='calibration-member';section.dataset.limitMember=member.id;
 if(!existing){const summary=document.createElement('summary');summary.textContent=member.name+' / '+member.joints.length+' servos';section.append(summary);}
 const body=document.createElement('div');body.className='limit-member-body';
 for(const j of member.joints){
  const row=document.createElement('div');row.className='panel';const title=document.createElement('strong');title.textContent=j.name+' / '+(j.channel||'canal pendente');row.append(title);
  for(const key of ['min','max']){const label=document.createElement('label');label.textContent=key==='min'?'Minimo':'Maximo';const input=document.createElement('input');input.type='number';input.min=0;input.max=180;input.step=1;input.value=j[key]??'';input.disabled=!j.configured;input.dataset.limitJoint=j.id;input.dataset.limitField=key;label.append(input);row.append(label);}
  const note=document.createElement('p');note.className='hint';note.textContent=j.configured?'Centro '+j.rest+' / inicial '+j.initial+' preservados. Referencia original '+j.original_min+'-'+j.original_max+' graus.':'Sem calibracao completa: defina os parametros na aba Calibracao. Nenhuma habilitacao automatica.';if(!j.physical_integrated)note.textContent+=' Controle fisico ainda nao integrado.';row.append(note);body.append(row);
 }
 const save=document.createElement('button');save.className='primary';save.textContent='Salvar limites de '+member.name;save.onclick=()=>saveSafetyLimits(member.id,section).catch(e=>toast(e.message,true));body.append(save);
 if(existing){const heading=section.children[0];section.replaceChildren(heading);}section.append(body);return section;
}
async function loadSafetyLimits(){
 limitsSnapshot=await api('/safety/limits');const parent=ve('safety-limits-members');parent.replaceChildren();
 for(const member of limitsSnapshot.members)parent.append(renderSafetyLimits(member));
 ve('safety-limits-status').textContent='Limites salvos R'+limitsSnapshot.revision+'. Sem expiracao; aplicacao na proxima habilitacao.';
}
async function saveSafetyLimits(id,section){
 if(!limitsSnapshot)return;
 const member=limitsSnapshot.members.find(m=>m.id===id),changes={};
 for(const input of section.querySelectorAll('[data-limit-joint]')){
  if(input.disabled)continue;const joint=member.joints.find(j=>j.id===input.dataset.limitJoint),key=input.dataset.limitField,value=Number(input.value);
  if(input.value===''||!Number.isInteger(value)||value<0||value>180)throw Error('Use angulos inteiros entre0 e180.');
  if(value!==joint[key]){changes[joint.id]??={};changes[joint.id][key]=value;}
 }
 if(!Object.keys(changes).length){toast('Nenhum limite alterado.');return;}
 limitsSnapshot=await api('/safety/limits',{method:'PUT',body:JSON.stringify({revision:limitsSnapshot.revision,joints:changes})});
 renderSafetyLimits(limitsSnapshot.members.find(m=>m.id===id),section);
 await reloadControlCatalog();ve('safety-limits-status').textContent='Limites salvos R'+limitsSnapshot.revision+'. Nenhum comando enviado; desligue os sinais e libere novamente para aplicar.';
 toast('Limites salvos permanentemente. Nenhum movimento enviado.');
}

document.addEventListener('DOMContentLoaded',()=>{
 setInterval(updateSafetyBanner,1000);
 const oldDraw=draw;draw=pose=>{oldDraw(pose);animateRobot(pose);};
 const oldDevice=ve('device').onchange;ve('device').onchange=e=>{oldDevice(e);draw(state.pose);};
 const oldHardware=paintUnified;paintUnified=result=>{const r=oldHardware(result);observeSafety(result.head);if(ve('unified-live').checked){const commanded=Object.fromEntries(Object.entries(result.head.unificado?.posicoes||{}).map(([id,v])=>['cabeca.'+id,v]));draw({...state.pose,...commanded});}return r;};hardwareResult=paintUnified;
 const oldTab=tab;tab=name=>{if(['sequences','safety'].includes(name))leaveEditorPhysical();oldTab(name);if(['connection','safety','sequences'].includes(name)){ve('page-title').textContent={connection:'Conexao e habilitacao',safety:'Seguranca restrita',sequences:'Programacao de sequencias'}[name];ve('page-description').textContent={connection:'Estado da cabeca e do tronco, sessoes e manutencao.',safety:'Limites de comunicacao e habilitacao para todos os membros.',sequences:'Keyframes e simulacao; sem execucao fisica automatica.'}[name];}clearInterval(safetyTimer);if(name==='safety'){readSafety();safetyTimer=setInterval(()=>readSafety(),2000);}};
 ve('sequence-save').onclick=()=>ve('save').click();
 ve('safety-login').onsubmit=async e=>{e.preventDefault();try{await api('/calibration/login',{method:'POST',body:JSON.stringify({password:ve('safety-password').value})});await readSafety();}catch(err){ve('safety-report').textContent=err.message;}finally{ve('safety-password').value='';}};
 ve('safety-apply').onclick=()=>applySafety(false).catch(e=>toast(e.message,true));ve('safety-restore').onclick=()=>applySafety(true).catch(e=>toast(e.message,true));
 ve('safety-limits-reload').onclick=()=>loadSafetyLimits().catch(e=>toast(e.message,true));
 ve('safety-read').onclick=()=>readSafety(true);ve('safety-lock').onclick=async()=>{await api('/calibration/logout',{method:'POST'});await readSafety();};
});

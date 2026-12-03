"use strict";
const te=id=>document.getElementById(id);
let trunkSnapshot=null,trunkAxes=[],trunkContact=false,trunkPending=null,trunkTimer=null,trunkBusy=false,trunkEpoch=0;
function trunkStandard(){return trunkSnapshot?.standard_mode===true;}
function trunkLive(){return trunkStandard()&&trunkContact&&trunkSnapshot?.trunk?.ativa===true;}
function cancelTrunk(){trunkEpoch++;trunkContact=false;trunkPending=null;clearTimeout(trunkTimer);trunkTimer=null;}
function trunkValues(action,extra={}){const t=trunkSnapshot?.trunk||{};return {action,speed:Number(te('trunk-speed').value),duration:Number(te('trunk-duration').value),boot:t.boot_id,session:t.sessao,...extra};}
function previewTrunkJoint(j){
 const a=trunkAxes.find(x=>x.joint===j.id);
 return trunkLive()&&a?{...j,min:a.test_min,max:a.test_max}:j;
}
function paintTrunk(result){
 const oldBoot=trunkSnapshot?.trunk?.boot_id;trunkSnapshot=result;trunkAxes=result.axes;
 const t=result.trunk,ready=trunkStandard()&&result.can_control;
 if(!ready||!t.ativa||(oldBoot&&oldBoot!==t.boot_id))cancelTrunk();
 te('trunk-enable').disabled=!ready||!!(t.armado&&!t.pausada);
 te('trunk-disable').disabled=!ready||!t.armado;
 te('trunk-pause').disabled=!trunkLive();
 te('trunk-status').textContent=result.hardware_block_reason||
  (t.state!=='connected'?'Tronco desconectado. Conectar apenas consulta a placa.':
  !trunkStandard()?'Firmware antigo de bancada: atualize para o modo padrao.':
  trunkLive()?'LIBERADO: seis servos, sliders nos limites calibrados.':
  t.pausada?'PAUSADO: '+t.motivo+'. Liberar retoma nas posicoes atuais.':
  'TRONCO CONECTADO. Clique Liberar os servos para controlar os seis canais.');
 te('trunk-speed-note').textContent=trunkStandard()&&result.speed_min>0?'Firmware atual aceita1-180. Velocidade0/direta exige V6.5.':'0 = direto, sem rampa;1-180 = graus/s de comando.';
 if(trunkLive())draw({...state.pose,...Object.fromEntries(trunkAxes.map(a=>[a.joint,t.eixos[a.id].atual_comandado]))});
 if(typeof observeTimingMember==='function')observeTimingMember('tronco',t.seguranca);
 syncEditorPhysical();return result;
}
function queueTrunk(id,value){
 const a=trunkAxes.find(x=>x.joint===id);
 if(!trunkLive()||!a||!Number.isInteger(value)||value<a.test_min||value>a.test_max)throw Error('Tronco: libere os servos e respeite os limites calibrados.');
 trunkPending={...(trunkPending||{}),[a.id]:value};
}
async function trunkPump(){
 trunkTimer=null;if(!trunkContact)return;if(trunkBusy){trunkTimer=setTimeout(trunkPump,200);return;}
 const epoch=trunkEpoch,targets=trunkPending;trunkBusy=true;
 try{
  const result=await api('/trunk/control',{method:'POST',body:JSON.stringify(trunkValues(targets===null?'contato':'alvos',targets===null?{}:{targets}))});
  if(epoch!==trunkEpoch)return;
  if(trunkPending===targets)trunkPending=null;
  paintTrunk(result);
 }catch(e){if(epoch===trunkEpoch){cancelTrunk();syncEditorPhysical();te('trunk-status').textContent='Controle interrompido sem repeticao: '+e.message;}}
 finally{trunkBusy=false;if(epoch===trunkEpoch&&trunkContact)trunkTimer=setTimeout(trunkPump,200);}
}
document.addEventListener('DOMContentLoaded',()=>{
 const oldRequest=requestEditorJoint;requestEditorJoint=(id,value)=>id.startsWith('estomago.')?queueTrunk(id,value):oldRequest(id,value);
 const oldSync=syncEditorPhysical;syncEditorPhysical=()=>{
  oldSync();const selected=te('device').value==='estomago';
  te('editor-head-controls').hidden=selected;te('editor-trunk-controls').hidden=!selected;
  if(selected)te('editor-mode-badge').textContent=trunkLive()?'TRONCO FISICO: SEIS SERVOS':'TRONCO: PREVIA SEM MOVIMENTO';
  for(const input of document.querySelectorAll('[data-physical-joint]'))if(input.dataset.physicalJoint.startsWith('estomago.'))input.disabled=false;
 };
 te('trunk-connect').onclick=async()=>{try{paintTrunk(await api('/trunk/connect',{method:'POST'}));}catch(e){toast(e.message,true);}};
 te('trunk-enable').onclick=async()=>{
  if(!trunkStandard()||!trunkSnapshot?.can_control)return;
  if(!confirm('Liberar os seis servos? Estrutura apoiada, mecanica livre e corte fisico acessivel. A primeira liberacao pode mover aos iniciais configurados; retomar conserva as posicoes.'))return;
  cancelTrunk();
  try{
   const result=await api('/trunk/control',{method:'POST',body:JSON.stringify(trunkValues('habilitar',{confirmed:true}))});
   paintTrunk(result);
   if(result.trunk.ativa){trunkContact=true;te('device').value='estomago';state.focus=trunkAxes[0].joint;for(const x of trunkAxes)state.pose[x.joint]=result.trunk.eixos[x.id].atual_comandado;renderJoints();draw(state.pose);syncEditorPhysical();trunkTimer=setTimeout(trunkPump,200);}
  }catch(e){try{paintTrunk(await api('/trunk/status'));}catch{}toast(e.message,true);}
 };
 te('trunk-disable').onclick=async()=>{
  if(!trunkSnapshot?.can_control||!confirm('Estrutura apoiada? Cancelar PWM pode soltar a carga. Os5V continuam ligados.'))return;
  cancelTrunk();syncEditorPhysical();
  try{paintTrunk(await api('/trunk/control',{method:'POST',body:JSON.stringify(trunkValues('desabilitar_pwm',{confirmed:true}))}));}catch(e){toast(e.message,true);}
 };
 te('trunk-pause').onclick=async()=>{cancelTrunk();syncEditorPhysical();try{paintTrunk(await api('/trunk/control',{method:'POST',body:JSON.stringify(trunkValues('parar'))}));}catch(e){toast(e.message,true);}};
 te('trunk-speed').oninput=()=>te('trunk-speed-value').textContent=Number(te('trunk-speed').value)===0?'Direta':te('trunk-speed').value+' graus/s';
 api('/trunk/status').then(paintTrunk).catch(e=>{te('trunk-status').textContent=e.message;});
 window.addEventListener('pagehide',cancelTrunk);document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelTrunk();syncEditorPhysical();}});
});

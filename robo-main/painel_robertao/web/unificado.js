"use strict";
let unifiedSnapshot=null,unifiedPending={},unifiedTimer=null,unifiedBusy=false,unifiedContact=false,unifiedPresets=[],calibrationState=null,unifiedPresetPending=null,unifiedEpoch=0;
const uel=id=>document.getElementById(id);
function unifiedValues(action,extra={}){const h=unifiedSnapshot?.head||{};return {action,targets:{},speed:Number(uel("unified-speed").value),duration:Number(uel("unified-duration").value),boot:h.boot_id,session:h.sessao_pwm,...extra};}
function cancelUnified(){unifiedEpoch++;unifiedContact=false;clearTimeout(unifiedTimer);unifiedTimer=null;unifiedPending={};unifiedPresetPending=null;}
function unifiedCompatible(h){const expected={'V5.23-MANUTENCAO25-2026-11-18':3,'V5.24-SEGURANCA-TEMP-2026-11-18':4,'V5.25-FLUXO-SIMPLES-2026-11-18':5,'V5.26-TEMPOS-GLOBAIS-2026-11-19':6,'V5.27-VERTICAL10-2026-11-23':7,'V5.28-INMP441-2026-11-23':7,'V5.29-MIC131427-2026-11-23':7,'V5.30-HORIZONTAL9-2026-11-24':7}[h.firmware];return Number.isInteger(expected)&&expected===h.unificado?.api;}
function paintUnified(result){
 const previousBoot=unifiedSnapshot?.head?.boot_id;unifiedSnapshot=result;const h=result.head||{},compatible=unifiedCompatible(h)&&h.state==='connected',active=compatible&&h.unificado?.ativo===true,protection=h.unificado?.pausado===true;
 if(!active||(previousBoot&&h.boot_id&&previousBoot!==h.boot_id)){cancelUnified();uel("unified-live").checked=false;}
 uel('unified-live').checked=active&&unifiedContact;
 uel("unified-enable").disabled=!compatible||!result.can_control_head_unified||(!protection&&h.atuadores_habilitados!==false)||!uel("unified-confirm").checked;
 uel("unified-enable").textContent=protection?"2. Liberar servos novamente":"2. Liberar servos e subprogramas";
 uel("unified-stop").disabled=!active&&!protection;
 uel("unified-live").disabled=!active;
 uel('unified-off').disabled=!result.can_disable_all_pwm;
 uel('unified-off-note').textContent=result.can_disable_all_pwm?'Cancela PWM da PCA e dos GPIOs; os 5 V continuam ligados.':'Cancelar os sinais exige V5.25. Na versao atual, Parar apenas mantem a posicao com PWM.';
 uel("unified-status").textContent=result.head_mapping_pending&&h.state==='connected'?'Pinagem CH10/GPIO33 alterada: instale e confira V5.27 antes de liberar os servos.':protection?`Controle pausado: ${h.mandibula_protecao?.motivo||'parada'}. Clique Liberar para retomar sliders e subprogramas juntos.`:active?(unifiedContact?'LIBERADO: sliders e subprogramas na mesma sessao.':'Sessao sem controle neste navegador. Aguarde a pausa local e conecte novamente para liberar.'):(h.state==='connected'?'CONECTADA. Clique Liberar para usar sliders e subprogramas.':'DESCONECTADA. Clique Conectar cabeca.');
 const u=h.unificado||{};
 uel('unified-diagnostics').textContent='Ultima resposta: boot '+(h.boot_id??'desconhecido')+(previousBoot&&h.boot_id&&previousBoot!==h.boot_id?' (ESP reiniciou desde a leitura anterior)':'')+'; Wi-Fi '+(u.rssi_dbm??'--')+' dBm; maior ciclo '+(u.ciclo_max_us===undefined?'--':(u.ciclo_max_us/1000).toFixed(1))+' ms; proxima pose '+(u.proxima_pose_pendente?'pendente':'sem pendencia')+'. Valores de software; nao medem tensao nem posicao fisica.';
 syncEditorPhysical();return h.state;
}
async function unifiedPump(){
 unifiedTimer=null;if(!unifiedContact)return;if(unifiedBusy){unifiedTimer=setTimeout(unifiedPump,200);return;}
 const epoch=unifiedEpoch;
 const sent={...unifiedPending},preset=unifiedPresetPending;unifiedPresetPending=null;unifiedBusy=true;
 try{
  const r=await api(preset?'/presets/'+preset+'/execute':'/hardware/head/unified',{method:'POST',body:JSON.stringify(unifiedValues(Object.keys(sent).length||preset?'alvos':'contato',{targets:sent}))});
  if(epoch!==unifiedEpoch)return;
  for(const [k,v] of Object.entries(sent))if(unifiedPending[k]===v)delete unifiedPending[k];
  paintUnified(r);
 }catch(e){if(epoch===unifiedEpoch){cancelUnified();uel('unified-live').checked=false;uel('unified-status').textContent='Controle interrompido sem repeticao: '+e.message;syncEditorPhysical();}}
 finally{unifiedBusy=false;if(epoch===unifiedEpoch&&unifiedContact)unifiedTimer=setTimeout(unifiedPump,200);}
}
function verticalControlReady(head){
 const unified=head?.unificado;
 const vertical=unified?.mapa?.pescoco_v;
 return unified?.api===7 && vertical?.canal_pca===10 && vertical.calibrado===true && vertical.habilitado===true;
}
function queueUnified(id,value){
 if(!unifiedContact||!uel('unified-live').checked||!unifiedSnapshot?.head?.unificado?.ativo)throw Error('Conecte a cabeca e clique Liberar servos e subprogramas.');
 const short=id.split('.')[1];if(short==='pescoco_v'&&!verticalControlReady(unifiedSnapshot.head))throw Error('Confirme o canal CH10 da cabeca antes de controlar o vertical.');if(![...state.joints.filter(j=>j.device==='cabeca'&&String(j.channel).startsWith('CH')).map(j=>j.id.split('.')[1]),'mandibula','pescoco_h','pescoco_v'].includes(short)||!Number.isInteger(value))throw Error('Canal fisico nao disponivel.');
 unifiedPresetPending=null;unifiedPending[short]=value;
}
async function reloadControlCatalog(){
 const cfg=await api('/control/catalog');
 for(const j of state.joints){const v=cfg.joints[j.id];if(v){j.min=v.min;j.max=v.max;j.rest=v.rest;if(j.id==='cabeca.mandibula')j.physical_channel='CH13';}}
 renderJoints();
}
// O rascunho inicial nasce do catalogo antigo; ao chegar a calibracao salva, ainda sem
// edicao, ele passa a usar os neutros salvos. Nada e enviado ao robo.
function alignDraftPoseToCalibration(){
 if(state.dirty||state.frames.length||state.expressionId)return false;
 state.pose=Object.fromEntries(state.joints.filter(j=>Number.isInteger(j.rest)).map(j=>[j.id,j.rest]));
 renderJoints();draw(state.pose);return true;
}
function clearExpressionEditing(){
 state.expressionId=null;state.expressionChecksum=null;uel('expression-live').checked=false;uel('expression-live-label').hidden=true;uel('expression-editor-note').hidden=true;
 uel('device').disabled=false;for(const id of ['name','description','profile'])uel(id).disabled=false;uel('save').textContent='Salvar sequencia';
 for(const id of ['add-frame','validate','play'])uel(id).disabled=false;
}
async function loadExpression(id){
 if(state.dirty&&!confirm('Descartar alteracoes ainda nao salvas?'))return;
 leaveEditorPhysical();
 await reloadControlCatalog();const rows=await api('/presets'),p=rows.find(x=>x.id===id);
 if(!p)throw Error('Expressao nao encontrada.');
 state.expressionId=p.id;state.expressionChecksum=p.checksum;state.id=null;state.revision=null;
 state.frames=[];state.selected=new Set(Object.keys(p.targets));state.editorGeneration++;
 Object.assign(state.pose,p.targets);state.focus=Object.keys(p.targets)[0];state.dirty=false;
 uel('device').value='cabeca';uel('device').disabled=true;for(const key of ['name','description','profile'])uel(key).disabled=true;uel('name').value=p.name;
 uel('save').textContent='Salvar expressao';uel('revision').textContent='EDITANDO EXPRESSAO';
 uel('expression-live-label').hidden=true;
 uel('expression-editor-note').hidden=false;
 uel('expression-editor-note').textContent='Editando '+p.name+': sliders usam a mesma liberacao dos subprogramas. Carregar e salvar nao movimentam; ajustes manuais movem quando o controle esta LIBERADO. Salvar substitui a expressao diretamente.';
 for(const id of ['add-frame','validate','play'])uel(id).disabled=true;
 renderFrames();renderJoints();draw(state.pose);tab('editor');
}
async function saveEditedExpression(){
 const id=state.expressionId,generation=state.editorGeneration;
 const targets=Object.fromEntries([...state.selected].map(k=>[k,state.pose[k]]));
 const result=await api('/presets/'+id,{method:'PUT',body:JSON.stringify({targets,checksum:state.expressionChecksum})});
 if(generation===state.editorGeneration&&state.expressionId===id){
  state.expressionChecksum=result.checksum;state.dirty=JSON.stringify(targets)!==JSON.stringify(Object.fromEntries([...state.selected].map(k=>[k,state.pose[k]])));
  uel('revision').textContent=state.dirty?'EXPRESSAO ALTERADA':'EXPRESSAO SALVA';
 }
 await reloadPresets();await loadLibrary();toast('Expressao atualizada diretamente. Nenhum movimento enviado.');
}
async function reloadPresets(){
 unifiedPresets=await api('/presets');const parent=uel('preset-buttons');parent.replaceChildren();
 for(const p of unifiedPresets){
  const card=document.createElement('div');card.className='preset-card';
  const play=document.createElement('button');play.className='secondary';play.dataset.presetName=p.name;play.textContent=(unifiedContact?'Executar: ':'Previa: ')+p.name;
  play.onclick=async()=>{try{
   if(uel('unified-live').checked){
    if(!unifiedContact)throw Error('Sessao interrompida; consulte e retome o controle explicitamente.');
    unifiedPending={};unifiedPresetPending=p.id;
   }else{
    // Buscar a pose atual novamente para refletir edicoes de outra aba.
    const latest=(await api('/presets')).find(x=>x.id===p.id);
    Object.assign(state.pose,latest.targets);state.focus=Object.keys(latest.targets)[0];renderJoints();draw(state.pose);toast('Previa virtual; nao enviada ao hardware.');
   }
  }catch(e){toast(e.message,true);}};
  const edit=document.createElement('button');edit.className='secondary';edit.textContent='Editar expressao';
  edit.onclick=()=>loadExpression(p.id).catch(e=>toast(e.message,true));
  card.append(play,edit);parent.append(card);
 }
}
function startConnectionIndicators(){
 let busy=false,lastResponse=0,rows=[];
 function paint(offline=false){
  const parent=uel('member-connections');parent.replaceChildren();
  const fallback=['Servidor','Cabeca','Camera E','Camera D','Braco E','Braco D','Tronco'].map(name=>({name,connected:false,reason:'Sem resposta recente'}));
  for(const device of rows.length?rows:fallback){
   const connected=!offline&&device.connected;const badge=document.createElement('span');badge.className='member-link '+(connected?'online':'offline');
   badge.textContent='● '+device.name;badge.title=device.name+': '+(connected?'conectado':'desconectado/sem confirmacao')+'. '+device.reason;
   badge.setAttribute('aria-label',badge.title);parent.append(badge);
  }
 }
 async function poll(){if(busy)return;busy=true;try{
  const response=await api('/connections');rows=response.devices;lastResponse=Date.now();paint();
 }catch{paint(true);}finally{busy=false;}}
 paint(true);poll();setInterval(poll,3000);setInterval(()=>{if(Date.now()-lastResponse>6000)paint(true);},1000);
}
async function loadCalibration(){
 try{
  calibrationState=await api('/calibration');uel('calibration-login').hidden=true;uel('calibration-content').hidden=false;
  const parent=uel('calibration-fields');parent.replaceChildren();
  const groups={};
  for(const [key,title] of [['cabeca','Cabeca'],['estomago','Tronco'],['braco_e','Braco esquerdo'],['braco_d','Braco direito']]){const section=document.createElement('details');section.open=key==='cabeca';section.className='calibration-member';const heading=document.createElement('summary');heading.textContent=title;section.append(heading);parent.append(section);groups[key]=section;}
  for(const [id,values] of Object.entries(calibrationState.joints)){
   const row=document.createElement('div');row.className='panel';const title=document.createElement('strong');title.textContent=state.joints.find(j=>j.id===id)?.name+' / '+id;row.append(title);
   for(const key of ['min','max','rest','initial']){const label=document.createElement('label');label.textContent={min:'Minimo',max:'Maximo',rest:'Centro',initial:'Inicial ao habilitar'}[key];const input=document.createElement('input');input.type='number';input.min=0;input.max=180;input.step=1;input.value=values[key]??'';input.dataset.calibrationJoint=id;input.dataset.calibrationField=key;label.append(input);row.append(label);}
   (groups[id.split('.')[0]]||parent).append(row);
  }
  uel('calibration-status').textContent=`Revisao${calibrationState.revision}. Pinagem fixa. Salvar nao move motores; parametros entram na proxima habilitacao. Cabeca, tronco e bracos integrados. Para ampliar a cerca, use Seguranca / Limites dos servos. Vertical CH10 usa0-120/centro60 e requer V5.27.`;
 }catch(e){uel('calibration-login').hidden=false;uel('calibration-content').hidden=true;uel('calibration-status').textContent=e.message;}
}
document.addEventListener('DOMContentLoaded',()=>{
 // Replace only the manual-control adapter. Existing library/simulator remains.
 hardwareResult=paintUnified;
 requestEditorJoint=queueUnified;
 // Carregar/editar nunca envia a pose inteira e nao divide a liberacao dos controles.
 leaveEditorPhysical=()=>{unifiedPending={};unifiedPresetPending=null;syncEditorPhysical();};
 syncEditorPhysical=()=>{
  const active=unifiedSnapshot?.head?.unificado?.ativo===true,live=active&&unifiedContact;
  uel('unified-live').checked=live;
  if(!live){unifiedPending={};unifiedPresetPending=null;}
  uel('expression-live').disabled=!active||!uel('unified-confirm').checked;
  uel('expression-live').checked=!!state.expressionId&&live&&active;
  uel('editor-mode-badge').textContent=live?'LIBERADO: SLIDERS E SUBPROGRAMAS':'PREVIA: SEM MOVIMENTO FISICO';
  for(const button of document.querySelectorAll('[data-preset-name]'))button.textContent=(live?'Executar: ':'Previa: ')+button.dataset.presetName;
  for(const input of document.querySelectorAll('[data-physical-joint]')){
   const j=state.joints.find(j=>j.id===input.dataset.physicalJoint);
   input.disabled=live&&(!active||j?.device!=='cabeca'||(j?.id==='cabeca.pescoco_v'&&!verticalControlReady(unifiedSnapshot.head)));
  }
 };
 const oldtab=tab;tab=name=>{oldtab(name);if(name==='calibration'){uel('page-title').textContent='Calibracao restrita';uel('page-description').textContent='Revisoes protegidas e aplicacao somente na proxima habilitacao.';loadCalibration();}};
 uel('unified-connect').onclick=async()=>{try{paintUnified(await api('/hardware/connect',{method:'POST'}));}catch(e){toast(e.message,true);}};
 uel('unified-confirm').onchange=()=>{if(unifiedSnapshot)paintUnified(unifiedSnapshot);};
 uel('unified-enable').onclick=async()=>{
  if(!uel('unified-confirm').checked)return;
  if(!confirm('Conferiu alimentacao, mecanica livre e corte fisico acessivel? Liberar habilita sliders e subprogramas juntos. Primeira habilitacao envia os iniciais configurados dos17 canais e pode movimentar; retomar mantem a ultima posicao.'))return;
  try{
   cancelUnified();const action=unifiedSnapshot?.head?.unificado?.pausado?'retomar':'habilitar';
   paintUnified(await api('/hardware/head/unified',{method:'POST',body:JSON.stringify(unifiedValues(action,{confirmed:true}))}));
   if(unifiedSnapshot.head.unificado?.ativo){
    for(const [k,v] of Object.entries(unifiedSnapshot.head.unificado.posicoes))state.pose['cabeca.'+k]=v;
    uel('unified-live').checked=true;renderJoints();draw(state.pose);unifiedContact=true;unifiedTimer=setTimeout(unifiedPump,200);syncEditorPhysical();
   }
  }catch(e){toast(e.message,true);}
 };
 uel('unified-stop').onclick=async()=>{cancelUnified();try{paintUnified(await api('/hardware/head/unified',{method:'POST',body:JSON.stringify(unifiedValues('parar'))}));}catch(e){toast(e.message,true);}};
 uel('unified-off').onclick=async()=>{
  if(!unifiedSnapshot?.can_disable_all_pwm)return;
  cancelUnified();syncEditorPhysical();
  try{paintUnified(await api('/hardware/head/unified',{method:'POST',body:JSON.stringify(unifiedValues('desabilitar_pwm',{confirmed:true}))}));}
  catch(e){uel('unified-status').textContent='Cancelamento dos sinais nao confirmado: '+e.message;toast(e.message,true);}
 };
 uel('unified-release').onclick=async()=>{
  if(!uel('unified-poweroff').checked||!confirm('Confirma PCA inteira e servos sem energia?'))return;
  cancelUnified();try{paintUnified(await api('/hardware/head/unified',{method:'POST',body:JSON.stringify(unifiedValues('manutencao',{power_off:true}))}));}catch(e){toast(e.message,true);}
 };
 uel('unified-live').onchange=syncEditorPhysical;
 uel('expression-live').onchange=()=>{
  const allowed=unifiedSnapshot?.can_control_head_unified&&unifiedSnapshot?.head?.unificado?.ativo&&uel('unified-confirm').checked;
  if(uel('expression-live').checked&&!allowed){uel('expression-live').checked=false;toast('Libere uma sessao fisica conferida antes de testar.',true);return;}
  unifiedPending={};unifiedPresetPending=null;
  uel('unified-live').checked=uel('expression-live').checked;
  syncEditorPhysical();
 };
 uel('unified-speed').oninput=()=>{uel('unified-speed-value').textContent=Number(uel('unified-speed').value)===0?'Direta':uel('unified-speed').value+' graus/s';};
 uel('calibration-login').onsubmit=async e=>{e.preventDefault();try{await api('/calibration/login',{method:'POST',body:JSON.stringify({password:uel('calibration-password').value})});await loadCalibration();}catch(error){uel('calibration-status').textContent=error.message;}finally{uel('calibration-password').value='';}};
 uel('calibration-logout').onclick=async()=>{await api('/calibration/logout',{method:'POST'});calibrationState=null;uel('calibration-fields').replaceChildren();await loadCalibration();};
 uel('calibration-save').onclick=async()=>{
  if(!calibrationState)return;
  const changes={};
  for(const input of document.querySelectorAll('[data-calibration-joint]')){
   const id=input.dataset.calibrationJoint,key=input.dataset.calibrationField,value=input.value===''?null:Number(input.value);
   if(value!==calibrationState.joints[id][key]){changes[id]??={};changes[id][key]=value;}
  }
  try{await api('/calibration',{method:'PUT',body:JSON.stringify({revision:calibrationState.revision,joints:changes})});await loadCalibration();await reloadControlCatalog();toast('Calibracao versionada. Nenhum movimento enviado.');}catch(e){toast(e.message,true);}
 };
 async function initExtras(){
  try{
   while(!state.joints.length)await new Promise(r=>setTimeout(r,100));
   await reloadControlCatalog();alignDraftPoseToCalibration();await reloadPresets();
   startConnectionIndicators();
  }catch(e){toast(e.message,true);}
 }
 initExtras();
 window.addEventListener('pagehide',cancelUnified);
 document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelUnified();uel('unified-live').checked=false;syncEditorPhysical();}});
});

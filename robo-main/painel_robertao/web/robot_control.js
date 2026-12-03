"use strict";

document.addEventListener('DOMContentLoaded', () => {
 const members = [
  {id:'cabeca', name:'Cabeça', connect:'/hardware/connect', control:'/hardware/head/unified', key:'head'},
  {id:'braco_e', name:'Braço esquerdo', connect:'/arms/e/connect', control:'/arms/e/control', key:'arm'},
  {id:'braco_d', name:'Braço direito', connect:'/arms/d/connect', control:'/arms/d/control', key:'arm'},
  {id:'estomago', name:'Tronco', connect:'/trunk/connect', control:'/trunk/control', key:'trunk'},
 ];
 const node = key => $('robot-'+key);
 const post = (path,body={},headers={}) => api(path,{method:'POST',body:JSON.stringify(body),headers});
 const active = new Map();
 const views = new Map();
 let programs = [], steps = [], pending = {}, requested = {}, lastSent = {};
 let running = null, timer, inflight, managing = false, closing = false, group = false;
 let editPose = null, editSequence = null;
 let camera = null, groupCalibrationRevision = null, cameraStopReason = null;
 let recovery = null, groupDeadline = Infinity;
 const sameSession = (member,s,saved) => identity(member,s).every((v,i)=>v===saved[i]);
 const recoveryReason = error => error.status===503 || error instanceof TypeError ||
  (error.status===409 && /perda_(contato|wifi)/.test(error.message));
 const resumable = (member,s) => ready(member) && !isActive(member,s) && !s.falha_pca_travada &&
  (head(member) ? s.atuadores_habilitados===true && s.pca_inicializada===true && s.unificado?.pausado===true :
   s.armado===true && s.pausada===true && s.pca_online===true);
 const status = message => {
  for(const id of ['status','connection-status','program-status','main-status','sequence-status']) node(id).textContent=message;
 };
 const device = member => member.result?.[member.key];
 const head = member => member.key==='head';
 const isActive = (member,s) => head(member) ? s?.unificado?.ativo===true : s?.ativa===true;
 const identity = (member,s) => [s?.boot_id,head(member)?s?.sessao_pwm:s?.sessao];
 const command = (member,action,extra={},speed=generalSpeed(),revision=action==='alvos'?camera?.revision:null) => {
  const [boot,session]=identity(member,device(member));
  return post(member.control,{action,boot,session,speed,
    duration:Number(node('duration').value),...extra},
    revision==null?{}:{'X-Robertao-Camera-Revision':String(revision)});
 };
 const generalSpeed = () => Number(node('speed').value);
 function updateSpeed(){
  const selected=members.filter(m=>active.size ? active.has(m.id) : m.check.checked);
  const minimum=Math.max(0,...selected.map(m=>m.result?.speed_min??0));
  const slider=node('speed');
  slider.min=String(minimum);
  if(generalSpeed()<minimum)slider.value=String(minimum);
  node('speed-value').textContent=generalSpeed()===0?'Direta':generalSpeed()+'°/s';
  node('speed-note').textContent=minimum>0
   ? 'O firmware de um membro requer pelo menos '+minimum+'°/s.'
   : '0 = direta, sem rampa. A velocidade vale para os sliders, poses e sequências do grupo.';
 }
 const safeContact = s => s?.seguranca?.contato===true && s?.seguranca?.wifi===true;
 function ready(member) {
  const r=member.result,s=device(member);
  return s?.state==='connected' && safeContact(s) &&
   (head(member) ? r.can_enable_all && unifiedCompatible(s) && verticalControlReady(s) :
    r.can_control && r.standard_mode);
 }
 function reason(member) {
  const r=member.result,s=device(member);
  if(member.error)return member.error;
  if(r?.hardware_block_reason)return r.hardware_block_reason;
  if(!s)return 'Aguardando consulta';
  if(s.state!=='connected')return ({
   identity_mismatch:'Firmware, identidade ou mapa divergente',
   invalid_response:'Resposta inválida da placa',
   not_configured:'Placa sem configuração local',
   unavailable:'Placa sem resposta'
  })[s.state]||'Sem conexão confirmada';
  if(active.has(member.id))return 'Liberado · '+s.firmware;
  if(s.falha_pca_travada)return 'Falha da PCA registrada pelo firmware';
  if(!safeContact(s))return 'Ative as proteções de contato e Wi-Fi na aba Segurança';
  return ready(member) ? 'Pronto · '+s.firmware : 'Controle conjunto indisponível · '+s.firmware;
 }
 function values(member,id) {
  const d=device(member);
  if(head(member)) {
   const key=id.split('.')[1];
   return {key,current:d?.unificado?.posicoes?.[key],target:d?.unificado?.alvos?.[key]};
  }
  const axis=member.result?.axes?.find(a=>a.joint===id);
  const row=axis&&d?.eixos?.[axis.id];
  return {key:axis&&String(axis.id),current:row?.atual_comandado,target:row?.destino,
   min:row?.limite_min??row?.teste_min,max:row?.limite_max??row?.teste_max};
 }
 function update() {
  const occupied=group||managing||closing||!!recovery;
  node('connect').disabled=occupied;
  node('enable').disabled=occupied;
  node('duration').disabled=occupied;
  node('pause').disabled=!group||closing;
  node('main-pause').disabled=!group||closing;
  for(const id of ['general-pause','pose-pause','sequence-pause'])node(id).disabled=!group||closing;
  node('capture-step').disabled=!group||closing||!!running||!!camera;
  node('save-pose').disabled=!group||closing||!!running||!!camera;
  for(const member of members){
   member.check.disabled=occupied;
   member.label.textContent=reason(member);
  }
  updateSpeed();
  for(const [id,controls] of views){
   const member=members.find(m=>id.startsWith(m.id+'.'));
   const measured=values(member,id);
   for(const {slider,output} of controls){
    slider.disabled=!group||closing||!active.has(member.id)||!!running||!!camera;
    slider.value=String(requested[id]??(measured.current>=0?measured.current:slider.value));
    output.textContent=slider.value+'°';
   }
  }
  for(const id of ['preset-buttons','editor-head-controls','editor-trunk-controls',
    'editor-arm-e-controls','editor-arm-d-controls','robot-individual-connection','tab-safety','tab-calibration']){
   const panel=$(id);if(panel)panel.inert=occupied;
  }
 }
 function renderSliders(calibration) {
  views.clear();
  for(const tabId of ['sliders','pose-sliders','sequence-sliders']){
   const panel=node(tabId);panel.replaceChildren();
   for(const member of members){
    const box=el('fieldset','panel robot-member');
    box.append(el('legend','',member.name));
    for(const joint of state.joints.filter(j=>j.device===member.id && j.simulation_enabled)){
     const bounds=calibration.joints[joint.id]||joint;
     const actual=values(member,joint.id);
     const live=active.has(member.id);
     const label=el('label','robot-slider',joint.name);
     const input=el('input');input.type='range';input.step='1';
     input.min=String(live&&Number.isInteger(actual.min)?actual.min:bounds.min);
     input.max=String(live&&Number.isInteger(actual.max)?actual.max:bounds.max);
     input.value=String(live&&actual.current>=0?actual.current:bounds.rest);
     const output=el('output');
     input.oninput=()=>{
      if(input.disabled)return;
      requested[joint.id]=pending[joint.id]=Number(input.value);
      update();
     };
     label.append(input,output);
     box.append(label);
     if(!views.has(joint.id))views.set(joint.id,[]);
     views.get(joint.id).push({slider:input,output});
    }
    panel.append(box);
   }
  }
  update();
 }
 async function connect() {
  await Promise.all(members.map(async member=>{
   member.error=null;
   try{member.result=await post(member.connect);}
   catch(error){member.result=null;member.error=error.message;}
  }));
  update();
 }
 async function begin(){
  if(group||managing||closing||recovery)return;
  if(unifiedContact||trunkContact||Object.values(armPanels).some(p=>p.contact))
   throw Error('Pause a sessão individual antes de liberar o controle geral.');
  const selected=members.filter(m=>m.check.checked);
  if(!selected.length)throw Error('Selecione ao menos um membro.');
  if(!confirm('Liberar '+selected.map(m=>m.name).join(', ')+'? Os servos podem ir às posições iniciais. Confira o espaço e o corte físico de energia.'))return;
  managing=true;update();
  try{
   await connect();
   const blocked=selected.filter(m=>!ready(m)||isActive(m,device(m)));
   if(blocked.length)throw Error(blocked.map(m=>m.name+': '+(isActive(m,device(m))?'sessão já ativa':reason(m))).join(' · '));
   const calibration=await api('/control/catalog');
   if(document.hidden)throw Error('Volte para esta página antes de liberar o grupo.');
   const speed=generalSpeed();
   const releasedAt=performance.now();
   const results=await Promise.allSettled(selected.map(async member=>{
    const action=head(member)&&device(member).unificado.pausado?'retomar':'habilitar';
    member.result=await command(member,action,{confirmed:true},speed);
    const s=device(member);
    if(!isActive(member,s))throw Error(member.name+': liberação não confirmada');
    active.set(member.id,identity(member,s));
    if(!safeContact(s))throw Error(member.name+': proteções de contato ou Wi-Fi inativas');
   }));
   const failures=results.flatMap((r,i)=>r.status==='rejected'?[selected[i].name+': '+r.reason.message]:[]);
   if(document.hidden||failures.length){
    managing=false;
    await stop(failures.join(' · ')||'Página fora de foco');
    return;
   }
   pending={};requested={};lastSent={};group=true;groupCalibrationRevision=calibration.revision;
   groupDeadline=selected.some(m=>device(m)?.seguranca?.prazo===true)
    ? releasedAt+Number(node('duration').value)*1000 : Infinity;
   renderSliders(calibration);
   status('Controle geral liberado. Selecione uma aba para mover ou salvar poses.');
   timer=setTimeout(pump,0);
  }catch(error){
   if(active.size)await stop(error.message);
   throw error;
  }finally{managing=false;update();}
 }
 async function stop(message='Controle geral pausado', reconnect=false){
  if(!reconnect)recovery=null;
  if(closing)return;
  if(camera){
   cameraStopReason=message;
   if(reconnect&&camera.canRecover?.()&&active.size===members.length){
    recovery={camera,sessions:new Map(active),paused:new Map(),
     expires:Math.min(performance.now()+8000,groupDeadline),next:0};
   }
  }
  const attempt=recovery;
  closing=true;group=false;clearTimeout(timer);pending={};running=null;camera=null;
  update();
  if(inflight)await inflight;
  const results=await Promise.allSettled(members.filter(m=>active.has(m.id)).map(async member=>{
   const saved=active.get(member.id);
   if(identity(member,device(member)).some((v,i)=>v!==saved[i]))return;
   member.result=await command(member,'parar');
   const s=device(member);
   if(attempt&&sameSession(member,s,saved)&&resumable(member,s))
    attempt.paused.set(member.id,s.ultimo_comando);
  }));
  const unconfirmed=results.filter(r=>r.status==='rejected').length;
  active.clear();requested={};closing=false;
  status(message+(unconfirmed?' · Pausa sem confirmação em '+unconfirmed+' membro(s). Confira o robô.':''));
  update();
 }
 function validateTargets(targets) {
  for(const [id,value] of Object.entries(targets)){
   const member=members.find(m=>id.startsWith(m.id+'.'));
   const slider=views.get(id)?.[0]?.slider;
   if(!member||!active.has(member.id)||!slider||!Number.isInteger(value)||
      value<Number(slider.min)||value>Number(slider.max))
    throw Error('Membro indisponível ou posição fora do limite da sessão: '+id);
  }
 }
 async function sendRound(batch) {
  const selected=members.filter(m=>active.has(m.id));
  const speed=camera?.speed??generalSpeed();
  const results=await Promise.allSettled(selected.map(async member=>{
   const targets={};
   for(const [id,value] of Object.entries(batch)){
    if(!id.startsWith(member.id+'.'))continue;
    targets[values(member,id).key]=value;
   }
   const result=await command(member,Object.keys(targets).length?'alvos':'contato',{targets},speed);
   const s=result[member.key],saved=active.get(member.id);
   if(identity(member,s).some((v,i)=>v!==saved[i]))throw Error('a placa reiniciou ou mudou de sessão');
   member.result=result;
   if(!isActive(member,s)||!safeContact(s))throw Error(s?.motivo||'controle interrompido');
  }));
  return results.flatMap((r,i)=>r.status==='rejected'
   ? [{message:selected[i].name+': '+r.reason.message,connection:recoveryReason(r.reason)}] : []);
 }
 function matches(targets){
  return Object.entries(targets).every(([id,value])=>{
   const member=members.find(m=>id.startsWith(m.id+'.'));
   const read=values(member,id);
   return read.current===value&&read.target===value;
  });
 }
 async function pump(){
  if(!group||closing)return;
  if(camera?.recovered&&performance.now()>=groupDeadline){
   await stop('Prazo da liberação do grupo encerrado.');return;
  }
  if(camera&&performance.now()-camera.lastFrame>400){
   await stop('Controle por camera pausado por perda de rastreamento.');return;
  }
  const batch=pending;pending={};
  try{
   validateTargets(batch);
   Object.assign(lastSent,batch);
   inflight=sendRound(batch);
   const faults=await inflight;
   inflight=null;
   if(!group||closing)return;
   if(faults.length){
    await stop(faults.map(f=>f.message).join(' · '),faults.every(f=>f.connection));return;
   }
   if(running){
    if(performance.now()>running.deadline){await stop('Tempo esgotado na pose '+(running.index+1));return;}
    if(matches(running.poses[running.index].targets)){
     running.arrived??=performance.now();
     if(performance.now()-running.arrived>=running.settle){
      running.index++;
      if(running.index===running.poses.length){status('Posições comandadas confirmadas.');running=null;}
      else nextPose();
     }
    }else running.arrived=null;
   }
   update();timer=setTimeout(pump,180);
  }catch(error){inflight=null;await stop(error.message);}
 }
 function nextPose(){
  const entry=running.poses[running.index];
  validateTargets(entry.targets);
  Object.assign(requested,entry.targets);
  pending={...entry.targets};
  running.arrived=null;
  running.deadline=performance.now()+185000;
  status('Executando '+(running.index+1)+'/'+running.poses.length+' · '+entry.name);
 }
 function play(program){
  if(!group||closing||running||camera)throw Error('Libere o controle geral e aguarde a execução atual.');
  if(Object.keys(pending).length||!matches(lastSent))throw Error('Aguarde a confirmação dos ajustes pendentes.');
  const poses=program.kind==='pose'?[program]:program.steps.map(id=>programs.find(p=>p.id===id&&p.kind==='pose'));
  if(poses.some(p=>!p))throw Error('Uma pose da sequência está indisponível.');
  for(const pose of poses)validateTargets(pose.targets);
  running={index:0,poses:poses.map(p=>({name:p.name,targets:{...p.targets}})),settle:program.settle_ms??0};
  nextPose();update();
 }
 function bindAction(id,fn){
  node(id).onclick=async()=>{try{await fn();}catch(error){status(error.message);}};
 }
 async function loadPrograms(){
  programs=await api('/robot-programs');
  renderPrograms();
 }
 function renderPrograms(){
  const poses=programs.filter(p=>p.kind==='pose');
  for(const id of ['programs','main-programs','sequence-programs']){
   const container=node(id);container.replaceChildren();
   for(const program of programs.filter(p=>id==='programs'?p.kind==='pose':id==='sequence-programs'?p.kind==='sequence':true)){
    const row=el('div','actions');
    const run=el('button','secondary',program.name);run.onclick=()=>{try{play(program);}catch(error){status(error.message);}};
    row.append(run);
    if(id!=='main-programs'){
     const edit=el('button','secondary','Editar');
     edit.onclick=()=>{
      if(program.kind==='pose'){
       editPose=program.id;node('pose-name').value=program.name;
       status('Ajuste os sliders e salve a posição atual para substituir '+program.name+'.');
      }else{
       editSequence=program.id;steps=[...program.steps];node('sequence-name').value=program.name;
       node('settle').value=String(program.settle_ms);renderSteps();
      }
     };
     row.append(edit);
    }
    container.append(row);
   }
  }
  node('step-choice').replaceChildren();
  for(const pose of poses){const option=el('option','',pose.name);option.value=pose.id;node('step-choice').append(option);}
  renderSteps();
 }
 function renderSteps(){
  const list=node('steps');list.replaceChildren();
  for(const [index,id] of steps.entries()){
   const row=el('li','actions',programs.find(p=>p.id===id)?.name||'Pose indisponível');
   for(const [label,delta] of [['↑',-1],['↓',1],['Remover',0]]){
    const button=el('button','secondary',label);button.setAttribute('aria-label',delta<0?'Mover para cima':delta>0?'Mover para baixo':'Remover passo');button.disabled=delta!==0&&(index+delta<0||index+delta>=steps.length);
    button.onclick=()=>{if(!delta)steps.splice(index,1);else [steps[index],steps[index+delta]]=[steps[index+delta],steps[index]];renderSteps();};
    row.append(button);
   }
   list.append(row);
  }
 }
 async function saveProgram(kind,id,body){
  const result=await api('/robot-programs/'+kind+(id?'/'+id:''),{method:id?'PUT':'POST',body:JSON.stringify(body)});
  await loadPrograms();
  return result;
 }
 for(const member of members){
  const row=el('label','robot-member-status');
  member.check=el('input');member.check.type='checkbox';member.check.checked=true;
  member.label=el('span');
  member.check.onchange=updateSpeed;
  row.append(member.check,el('strong','',member.name),member.label);
  node('members').append(row);
 }
 node('speed').oninput=updateSpeed;
 bindAction('connect',async()=>{
  if(managing||group||closing)return;
  managing=true;update();
  try{await connect();status('Confira o resultado por membro.');}
  finally{managing=false;update();}
 });
 bindAction('enable',begin);
 for(const id of ['pause','general-pause','main-pause','pose-pause','sequence-pause'])bindAction(id,()=>stop());
 function capturePose(){
  if(!group||closing||running||camera||inflight||Object.keys(pending).length||!matches(lastSent))
   throw Error('Aguarde a confirmação da posição atual antes de salvar.');
  const targets={};
  for(const id of views.keys()){
   const member=members.find(m=>id.startsWith(m.id+'.'));
   if(active.has(member.id))targets[id]=values(member,id).current;
  }
  validateTargets(targets);
  return targets;
 }
 bindAction('save-pose',async()=>{
  await saveProgram('poses',editPose,{name:node('pose-name').value,targets:capturePose()});
  editPose=null;node('pose-name').value='';status('Pose salva.');
 });
 bindAction('new-pose',()=>{editPose=null;node('pose-name').value='';});
 bindAction('add-step',()=>{const id=node('step-choice').value;if(id&&steps.length<100){steps.push(id);renderSteps();}});
 bindAction('capture-step',async()=>{
  if(steps.length>=100)throw Error('A sequência já tem 100 passos.');
  const pose=await saveProgram('poses',null,{name:node('step-name').value,targets:capturePose()});
  steps.push(pose.id);node('step-name').value='';renderSteps();
 });
 bindAction('new-sequence',()=>{editSequence=null;steps=[];node('sequence-name').value='';renderSteps();});
 bindAction('save-sequence',async()=>{
  await saveProgram('sequences',editSequence,{name:node('sequence-name').value,steps:[...steps],settle_ms:Number(node('settle').value)});
  status('Sequência salva.');
 });
 function individualCameraSessions(){
  const sessions=[];
  if(unifiedContact&&unifiedSnapshot?.head?.unificado?.ativo)
   sessions.push({id:'cabeca',result:unifiedSnapshot,busy:unifiedBusy,
    pending:Object.keys(unifiedPending).length||unifiedPresetPending,stop:cancelUnified});
  if(trunkLive())
   sessions.push({id:'estomago',result:trunkSnapshot,busy:trunkBusy,pending:trunkPending,stop:cancelTrunk});
  for(const side of ['e','d']){
   const arm=armPanels[side];
   if(arm?.live())sessions.push({id:'braco_'+side,result:arm.snapshot,busy:arm.busy,pending:arm.pending,stop:()=>arm.cancel()});
  }
  return sessions;
 }
 window.robotCamera={
  status:()=>({
   active:!!camera,group,reconnecting:!!recovery,lastReason:cameraStopReason,
   available:group?[...active.keys()]:individualCameraSessions().map(x=>x.id)
  }),
  async connect(){
   if(group||managing||closing||recovery)throw Error('Pause o grupo antes de consultar novamente.');
   managing=true;update();
   try{await connect();return members.map(m=>m.name+': '+reason(m));}
   finally{managing=false;update();}
  },
  async releaseAll(){
   if(group||managing||closing||recovery)throw Error('Pause o grupo antes de liberar novamente.');
   for(const member of members)member.check.checked=true;
   await begin();
   return group;
  },
  start(limits,revision,speed,canRecover){
   if(managing||closing||running||camera||recovery||!limits||!Number.isInteger(speed)||speed<0||speed>180)
    throw Error('Velocidade ou sessão indisponível para o controle por câmera.');
   let transfer=null;
   if(group){
    if(Object.keys(pending).length||!matches(lastSent))
     throw Error('Aguarde a confirmação dos alvos atuais.');
    if(revision!==groupCalibrationRevision)
     throw Error('A calibração mudou. Reconecte os membros.');
   }else{
    const sessions=individualCameraSessions();
    transfer=sessions.length===1?sessions[0]:null;
    if(!transfer)throw Error('Libere os membros pelo controle geral ou libere um membro individual.');
    if(transfer.busy||transfer.pending)
     throw Error('Aguarde a confirmação do último comando do painel e tente iniciar novamente.');
    members.find(m=>m.id===transfer.id).result=transfer.result;
   }
   const selected=members.filter(m=>group?active.has(m.id):transfer.id===m.id);
   if(selected.some(m=>!isActive(m,device(m))||!safeContact(device(m))))
    throw Error('Sessão pausada ou proteções de conexão inativas. Confira os membros.');
   const minimum=Math.max(0,...selected.map(m=>m.result?.speed_min??0));
   if(speed<minimum)throw Error('Um membro requer velocidade mínima de '+minimum+'°/s.');
   const axes={};
   for(const [id,bounds] of Object.entries(limits)){
    const member=selected.find(m=>id.startsWith(m.id+'.'));
    if(!member)continue;
    const current=values(member,id);
    if(!Number.isInteger(current.current)||current.current!==current.target)continue;
    const slider=group?views.get(id)?.[0]?.slider:null;
    const min=Math.max(bounds.min,current.min??Number(slider?.min??bounds.min));
    const max=Math.min(bounds.max,current.max??Number(slider?.max??bounds.max));
    if(min>current.current||current.current>max||min===max)continue;
    axes[id]={member,min,max,anchor:current.current,filtered:current.current,holding:true};
   }
   if(!Object.keys(axes).length)throw Error('Nenhum eixo elegível. Confira a calibração e aguarde os alvos atuais.');
   cameraStopReason=null;
   camera={revision,speed,minimum,axes,canRecover,lastFrame:performance.now()};
   if(transfer){
    transfer.stop();
    pending={};requested={};lastSent={};
    const member=selected[0];
    active.set(member.id,identity(member,device(member)));group=true;groupCalibrationRevision=revision;
    renderSliders({joints:limits});
    syncEditorPhysical();
    timer=setTimeout(pump,0);
   }
   update();
   return Object.keys(axes);
  },
  async recover(freshFrame){
   const attempt=recovery;
   const now=performance.now();
   if(!attempt||managing||closing||now<attempt.next)return;
   const previous=attempt.camera;
   const allowed=()=>recovery===attempt&&previous.canRecover()&&performance.now()<attempt.expires;
   const fail=message=>{
    if(recovery!==attempt)return;
    recovery=null;cameraStopReason=message;status(message);update();
   };
   if(!allowed()){fail('Reconexão automática encerrada. Conecte e libere o grupo manualmente.');return;}
   if(!freshFrame())return;
   attempt.next=now+1000;
   managing=true;update();
   try{
    await connect();
    if(!allowed())return;
    const connected=members.filter(m=>device(m)?.state==='connected');
    const blocked=members.find(m=>{
     const s=device(m);
     if(!connected.includes(m))return !!s&&s.state!=='unavailable';
     const pausedCommand=attempt.paused.get(m.id);
     const reason=head(m)?s.mandibula_protecao?.motivo:s.motivo;
     return !sameSession(m,s,attempt.sessions.get(m.id)) || !resumable(m,s) ||
      !Number.isInteger(s.ultimo_comando) || (pausedCommand===undefined
       ? !/^perda_(contato(_unificado)?|wifi)$/.test(reason)
       : pausedCommand!==s.ultimo_comando);
    });
    if(blocked){fail(blocked.name+': pausa da mesma sessão não confirmada. Libere manualmente.');return;}
    if(connected.length!==members.length)return;
    const profile=await api('/camera-control/limits');
    if(!allowed()||!freshFrame())return;
    if(profile.revision!==previous.revision){fail('A calibração mudou. Consulte e libere manualmente.');return;}
    const axes={};
    for(const [id,axis] of Object.entries(previous.axes)){
     const current=values(axis.member,id);
     if(!profile.axes[id]||!Number.isInteger(current.current)||current.current!==current.target||
        current.current<axis.min||current.current>axis.max){
      fail('Posição de pausa não confirmada. Consulte e libere manualmente.');return;
     }
     axes[id]={...axis,anchor:current.current,filtered:current.current,holding:true};
    }
    const results=await Promise.allSettled(members.map(async member=>{
     const [boot,session]=attempt.sessions.get(member.id);
     const action=head(member)?'retomar':'habilitar';
     member.result=await command(member,action,{confirmed:true,resume_command:device(member).ultimo_comando},
       previous.speed,previous.revision);
     const s=device(member);
     if(!sameSession(member,s,[boot,session+1])||!isActive(member,s))
      throw Error('retomada não confirmada');
     active.set(member.id,identity(member,s));
     if(!safeContact(s))throw Error('proteções de contato ou Wi-Fi inativas');
    }));
    if(results.some(r=>r.status==='rejected')||!allowed()||!freshFrame()){
     const message='Retomada automática interrompida. Consulte e libere manualmente.';
     fail(message);
     if(active.size)await stop(message);
     return;
    }
    recovery=null;cameraStopReason=null;
    pending={};requested={};lastSent={};
    camera={...previous,axes,canRecover:null,recovered:true,lastFrame:performance.now()};
    group=true;
    status('Grupo reconectado. Controle por câmera retomado.');
    timer=setTimeout(pump,0);
    return Object.keys(axes);
   }catch(error){
    const message='Reconexão automática interrompida. '+error.message;
    fail(message);
    if(active.size)await stop(message);
   }finally{managing=false;update();}
  },
  speed(speed){
   const session=camera??recovery?.camera;
   if(session&&Number.isInteger(speed)&&speed>=session.minimum&&speed<=180)session.speed=speed;
  },
  frame(deltas){
   if(!camera)return;
   const now=performance.now();
   if(now-camera.lastFrame>400){void stop('Controle pausado por perda de vídeo.');return;}
   const dt=Math.max(0,Math.min(.12,(now-camera.lastFrame)/1000));
   camera.lastFrame=now;
   for(const [id,axis] of Object.entries(camera.axes)){
    const delta=deltas?.[id];
    if(!Number.isFinite(delta)){
     delete pending[id];
     axis.holding=true;
     continue;
    }
    if(axis.holding){
     const target=values(axis.member,id).target;
     axis.filtered=Number.isInteger(target)?target:axis.anchor;
     requested[id]=axis.filtered;
     axis.holding=false;
    }
    const signal=Math.max(-1,Math.min(1,delta));
    const span=signal>=0?axis.max-axis.anchor:axis.anchor-axis.min;
    const desired=axis.anchor+signal*span;
    const step=Math.min(6,Math.max(1,Math.min(60,Math.max(1,camera.speed*2))*dt));
    axis.filtered+=Math.max(-step,Math.min(step,desired-axis.filtered));
    const target=Math.round(axis.filtered);
    if(target!==(requested[id]??axis.anchor))requested[id]=pending[id]=target;
   }
  },
  stop(message){if(camera||recovery)void stop(message);}
 };
 const previousTab=tab;
 tab=name=>{
  if((camera||recovery)&&name!=='camera-control')void stop('Teste pausado ao sair da camera.');
  previousTab(name);
  const titles={'robot-general':'Controle geral','robot-poses':'Subprogramas','robot-sequences':'Sequências de poses'};
  if(titles[name]){
   $('page-title').textContent=titles[name];$('page-description').textContent='';
   if(!views.size&&state.joints.length)api('/control/catalog').then(c=>{if(!group&&!views.size)renderSliders(c);}).catch(e=>status(e.message));
   if(name!=='robot-general')loadPrograms().catch(e=>status(e.message));
  }
 };
 window.addEventListener('pagehide',()=>{if(group||recovery)void stop('Página fechada');});
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&(group||recovery))void stop('Página fora de foco');});
 node('load-main').onclick=()=>loadPrograms().catch(e=>status(e.message));
 const loadWhenReady=setInterval(()=>{
  if(!state.csrf||!state.joints.length)return;
  clearInterval(loadWhenReady);
  loadPrograms().catch(e=>status(e.message));
  api('/control/catalog').then(c=>{if(!group&&!views.size)renderSliders(c);}).catch(e=>status(e.message));
 },200);
 update();
});

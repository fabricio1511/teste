"use strict";

document.addEventListener('DOMContentLoaded',()=>{
 const node=id=>document.getElementById('camera-'+id);
 const video=node('video');
 const overlay=node('overlay');
 const rows=new Map();
 const assets='/painel/vision/';
 let detectors=null,stream=null,animation=null,epoch=0,starting=false,profile=null;
 let lastVideo=-1,lastRun=0,observation=null,filtered={},test=null;
 let profilePromise=null,previousMember=null;
 const inversions={'cabeca.pescoco_v':true};
 try{Object.assign(inversions,JSON.parse(localStorage.getItem('robertao-camera-inversoes')||'{}'));}
 catch{}
 function showInversion(){node('invert').checked=inversions[node('axis').value]===true;}

 function message(text){node('status').textContent=text;}
 function canRecover(){
  return !document.hidden&&!!stream&&node('mode').value==='camera'&&
   node('confirm').checked&&node('auto-reconnect').checked;
 }
 function freshFrame(){
  return !!observation?.center&&!observation.ambiguous&&
   performance.now()-observation.stamp<=300&&
   (!test?.center||cameraGeometry.distance(observation.center,test.center,video.videoWidth/video.videoHeight)<=.15)&&
   test?.axes.some(id=>Number.isFinite(observation.values[id]));
 }
 async function recoverTest(session){
  const axes=await window.robotCamera.recover(freshFrame);
  if(!axes||test!==session)return;
  test.axes=axes;test.neutral={};test.center=observation.center;
  node('connection-status').textContent='Grupo reconectado. Controle por câmera retomado.';
 }
 function clearTest(text){
  window.robotCamera?.stop(text);
  test=null;node('confirm').checked=false;
  node('test-state').textContent=text;
 }
 function stopCamera(text='Câmera desligada.'){
  ++epoch;cancelAnimationFrame(animation);animation=null;starting=false;
  stream?.getTracks().forEach(track=>track.stop());stream=null;
  video.srcObject=null;video.hidden=true;node('preview-area').hidden=true;
  observation=null;filtered={};lastVideo=-1;lastRun=0;
  clearTest(text);message(text);paint({});
 }
 async function buildDetectors(){
  const {FilesetResolver,PoseLandmarker,HandLandmarker,FaceLandmarker}=await import(assets+'vision_bundle.mjs');
  const wasm=await FilesetResolver.forVisionTasks(assets.slice(0,-1));
  const options=name=>({baseOptions:{modelAssetPath:assets+name,delegate:'CPU'},runningMode:'VIDEO'});
  const created=[];
  try{
   const pose=await PoseLandmarker.createFromOptions(wasm,{...options('pose_landmarker_lite.task'),
    numPoses:2,minPoseDetectionConfidence:.65,minPosePresenceConfidence:.65,minTrackingConfidence:.65});
   created.push(pose);
   const hands=await HandLandmarker.createFromOptions(wasm,{...options('hand_landmarker.task'),
    numHands:2,minHandDetectionConfidence:.65,minHandPresenceConfidence:.65,minTrackingConfidence:.65});
   created.push(hands);
   const face=await FaceLandmarker.createFromOptions(wasm,{...options('face_landmarker.task'),
    numFaces:2,minFaceDetectionConfidence:.65,minFacePresenceConfidence:.65,minTrackingConfidence:.65,
    outputFaceBlendshapes:true,outputFacialTransformationMatrixes:true});
   return {pose,hands,face};
  }catch(error){
   created.forEach(d=>d.close());
   throw error;
  }
 }
 async function loadProfile(){
  if(profilePromise)return profilePromise;
  profilePromise=api('/camera-control/limits').then(result=>{
   if(test&&result.revision!==profile?.revision)clearTest('Calibração alterada. Sessão de câmera pausada.');
   profile=result;
   const selected=node('axis').value;
   node('axis').replaceChildren();node('targets').replaceChildren();rows.clear();
   for(const [key,name] of [['cabeca','Cabeça'],['braco_e','Braço esquerdo'],['braco_d','Braço direito'],['estomago','Tronco e elevação dos braços']]){
    const box=document.createElement('fieldset');box.className='panel robot-member';
    const legend=document.createElement('legend');legend.textContent=name;box.append(legend);
    for(const [id,bounds] of Object.entries(profile.axes).filter(([id])=>id.startsWith(key+'.'))){
     const option=document.createElement('option');option.value=id;option.textContent=name+' · '+bounds.name;
     node('axis').append(option);
     const row=document.createElement('p'),output=document.createElement('output');
     row.append(document.createTextNode(bounds.name+' '),output);
     box.append(row);rows.set(id,output);
    }
    for(const [id,bounds] of Object.entries(profile.blocked||{}).filter(([id])=>id.startsWith(key+'.'))){
     const row=document.createElement('p');
     row.textContent=bounds.name+' · bloqueado: '+bounds.reason+
      (bounds.saved_rest===undefined?'':' ('+bounds.saved_rest+'° fora de '+bounds.min+'–'+bounds.max+'°).');
     box.append(row);
    }
    node('targets').append(box);
   }
   if(profile.axes[selected])node('axis').value=selected;
   showInversion();
   paint(observation?.values||{});
  }).finally(()=>{profilePromise=null;});
  return profilePromise;
 }
 function markGroup(id){
  if(id.startsWith('cabeca.'))return 'face';
  if(id.startsWith('braco_')&&!id.endsWith('.biceps'))return 'hands';
  return 'body';
 }
 function markColor(id){
  if(id.startsWith('braco_e.')||/_e(?:_[hv])?$/.test(id))return '#55d6ff';
  if(id.startsWith('braco_d.')||/_d(?:_[hv])?$/.test(id))return '#ff9b57';
  return '#88f7a2';
 }
 function drawOverlay(values){
  const context=overlay.getContext('2d');
  if(!context)return;
  if(video.videoWidth&&video.videoHeight&&(overlay.width!==video.videoWidth||overlay.height!==video.videoHeight)){
   overlay.width=video.videoWidth;overlay.height=video.videoHeight;
  }
  const {width,height}=overlay;
  context.clearRect(0,0,width,height);
  if(!stream||!observation||observation.ambiguous)return;
  const focus=node('axis').value,filter=node('overlay-filter').value;
  const marks=Object.entries(observation.marks).filter(([id])=>
   filter==='all'||(filter==='selected'?id===focus:markGroup(id)===filter));
  // Renderize o selecionado por último para sobressair em referências compartilhadas.
  marks.sort(([a],[b])=>Number(a===focus)-Number(b===focus));
  context.lineCap='round';context.lineJoin='round';
  function label(text,x,y,color){
   context.font='bold 13px system-ui';
   const w=context.measureText(text).width+10;
   x=Math.max(0,Math.min(width-w,x));y=Math.max(18,Math.min(height-2,y));
   context.fillStyle='#101510ee';context.fillRect(x,y-16,w,18);
   context.fillStyle=color;context.fillText(text,x+5,y-3);
  }
  for(const [id,points] of marks){
   const selected=id===focus,color=selected?'#ffe365':markColor(id);
   const frontal=id.includes('.frente_'),neck=id.startsWith('cabeca.pescoco_');
   context.beginPath();
   points.forEach(({x,y},i)=>i?context.lineTo(x*width,y*height):context.moveTo(x*width,y*height));
   context.setLineDash(frontal||neck?[5,4]:[]);
   context.lineWidth=selected?6:3.5;context.strokeStyle='#0d1411dd';context.stroke();
   context.lineWidth=selected?3.5:1.8;context.strokeStyle=color;context.stroke();
   context.setLineDash([]);
   for(const {x,y} of points){
    context.beginPath();context.arc(x*width,y*height,selected?3.7:2.5,0,Math.PI*2);
    context.fillStyle=color;context.fill();
   }
   if(selected){
    const p=points[Math.floor(points.length/2)];
    const title=profile.axes[id]?.name||profile.blocked?.[id]?.name||id;
    label(title+' · sinal '+Math.round(values[id]*100)+'%',p.x*width+9,p.y*height-8,color);
   }
  }
  if(filter==='all'||filter==='body'){
   for(const side of ['e','d']){
    const point=observation.marks['estomago.lateral_'+side]?.[0];
    const lat=values['estomago.lateral_'+side],front=values['estomago.frente_'+side];
    if(point&&Number.isFinite(lat)&&Number.isFinite(front)){
     label((side==='e'?'E':'D')+'  Lateral '+Math.round(lat*100)+'% · Frontal '+Math.round(front*100)+'%',
      point.x*width-50,point.y*height+20,markColor('estomago.frente_'+side));
    }
   }
  }
 }
 function paint(values){
  const robot=window.robotCamera?.status();
  const member=robot?.available.length===1?robot.available[0]:null;
  if(!test&&member&&member!==previousMember&&profile){
   const prefix=member+'.';
   if(!node('axis').value.startsWith(prefix)){
    const first=Object.keys(profile?.axes||{}).find(id=>id.startsWith(prefix));
    if(first){node('axis').value=first;showInversion();}
   }
   previousMember=member;
  }else if(!member)previousMember=null;
  const selected=node('axis').value;
  for(const [id,output] of rows){
   const bounds=profile.axes[id];
   const angle=cameraGeometry.mapAngle(id,values[id],bounds,inversions[id]===true);
   output.textContent=(angle===null?'—':angle+'°')+' ['+bounds.min+'–'+bounds.max+'°]';
  }
  drawOverlay(values);
  node('test').disabled=!stream||!profile||!node('confirm').checked||!!test;
  for(const id of ['axis','invert'])node(id).disabled=!!test;
 }
 function processVideo(){
  if(!stream)return;
  animation=requestAnimationFrame(processVideo);
  const now=performance.now();
  if(now-lastRun<125||video.readyState<2||video.currentTime===lastVideo)return;
  lastVideo=video.currentTime;lastRun=now;
  try{
   const aspect=video.videoWidth/video.videoHeight;
   const pose=detectors.pose.detectForVideo(video,now);
   const hands=detectors.hands.detectForVideo(video,now);
   const face=detectors.face.detectForVideo(video,now);
   const detected=cameraGeometry.features(pose,hands,face,aspect);
   const stamp=performance.now();
   const values={};
   for(const [id,value] of Object.entries(detected.values)){
    values[id]=filtered[id]===undefined?value:filtered[id]+.4*(value-filtered[id]);
   }
   filtered=values;
   observation={...detected,values,stamp};
   if(test){
    const robot=window.robotCamera.status();
    if(robot.reconnecting){
     node('test-state').textContent='Controle pausado. Verificando a reconexão dos quatro membros…';
     void recoverTest(test);
    }else if(!robot.active){
     test=null;node('confirm').checked=false;
     const reason=robot.lastReason;
     node('test-state').textContent=reason?'Controle encerrado. '+reason:'Controle encerrado. Confira a aba Conexão.';
     if(reason)window.dispatchEvent(new CustomEvent('robertao-camera-stop',{detail:reason}));
    }else{
     const validFrame=!detected.ambiguous&&detected.center&&stamp-now<=300&&
      (!test.center||cameraGeometry.distance(detected.center,test.center,aspect)<=.15);
     const deltas={};
     if(validFrame){
      test.center=detected.center;
      for(const id of test.axes){
       if(!Number.isFinite(values[id]))continue;
       if(!(id in test.neutral))test.neutral[id]=values[id];
       deltas[id]=(values[id]-test.neutral[id])*2*test.directions[id];
      }
     }
     window.robotCamera.frame(deltas);
     const count=Object.keys(deltas).length;
     node('test-state').textContent=count+' de '+test.axes.length+' eixos acompanhados. Os demais mantêm o último alvo.';
    }
   }
   paint(values);
   message(window.robotCamera.status().reconnecting?'Reconectando o grupo…':test?'Controle por câmera ativo.':detected.ambiguous?'Várias pessoas detectadas. Enquadre só o operador.':
    detected.center?'Prévia · '+Object.keys(values).length+' eixos · '+Object.keys(values).filter(id=>id.startsWith('cabeca.')).length+' do rosto e pescoço.':
    'Operador não identificado. Ajuste enquadramento e iluminação.');
  }catch(error){clearTest('Controle pausado: falha no rastreamento.');filtered={};observation=null;message('Prévia mantida: '+error.message);console.error(error);}
 }
 node('preview').onclick=async()=>{
  if(stream||starting)return;
  if(node('mode').value!=='camera'){message('Selecione o modo 2 primeiro.');return;}
  if(!navigator.mediaDevices?.getUserMedia){message('Abra o painel por http://127.0.0.1:3000/painel para liberar a câmera.');return;}
  const token=++epoch;starting=true;
  let opened=null;
  try{
   message('Carregando modelos locais de pose, mãos e rosto…');
   await loadProfile();
   detectors??=await buildDetectors();
   if(token!==epoch)return;
   opened=await navigator.mediaDevices.getUserMedia({audio:false,video:{width:{ideal:640},height:{ideal:480},frameRate:{ideal:30,max:30}}}).catch(error=>{if(!["OverconstrainedError","NotFoundError","TypeError"].includes(error?.name))throw error;return navigator.mediaDevices.getUserMedia({audio:false,video:true});});
   if(token!==epoch){opened.getTracks().forEach(track=>track.stop());return;}
   stream=opened;
   stream.getVideoTracks().forEach(track=>track.addEventListener('ended',()=>{
    if(stream===opened)stopCamera('Câmera desconectada. Sessão pausada.');
   }));
   video.srcObject=stream;video.hidden=false;node('preview-area').hidden=false;await video.play();
   if(token===epoch)animation=requestAnimationFrame(processVideo);
  }catch(error){if(token===epoch)stopCamera('Não foi possível abrir a câmera: '+error.message);}
  finally{if(token===epoch)starting=false;}
 };
 node('test').onclick=async()=>{
  try{
   if(node('mode').value!=='camera'||!stream||!profile)throw Error('Abra a prévia antes de iniciar.');
   if(!node('confirm').checked)throw Error('Confirme o espaço e o corte de energia antes de iniciar.');
   await loadProfile();
   if(!stream||!node('confirm').checked||node('mode').value!=='camera')return;
   const speed=Number(node('speed').value);
   const axes=window.robotCamera.start(profile.axes,profile.revision,speed,canRecover);
   const directions=Object.fromEntries(axes.map(id=>[id,cameraGeometry.testDirection(id,inversions[id]===true)]));
   test={axes,neutral:{},center:null,directions};
   node('test-state').textContent='Controle ativo em '+axes.length+' eixos. Aguardando as primeiras leituras.';
   paint(observation?.values||{});
  }catch(error){node('test-state').textContent=error.message;}
 };
 async function connectionAction(action){
  const status=node('connection-status');
  node('connect-robot').disabled=node('release-robot').disabled=true;
  status.textContent='Consultando os membros…';
  try{
   if(action==='connect')status.textContent=(await window.robotCamera.connect()).join(' · ');
   else if(await window.robotCamera.releaseAll())status.textContent='Grupo liberado. Confirme e inicie o controle pela câmera.';
   else status.textContent=document.getElementById('robot-connection-status').textContent;
  }catch(error){status.textContent=error.message;}
  finally{
   node('connect-robot').disabled=node('release-robot').disabled=false;
   paint(observation?.values||{});
  }
 }
 node('connect-robot').onclick=()=>connectionAction('connect');
 node('release-robot').onclick=()=>connectionAction('release');
 node('stop').onclick=()=>stopCamera();
 node('mode').onchange=()=>{if(node('mode').value!=='camera')stopCamera();};
 node('axis').onchange=()=>{showInversion();paint(observation?.values||{});};
 node('invert').onchange=()=>{
  inversions[node('axis').value]=node('invert').checked;
  try{localStorage.setItem('robertao-camera-inversoes',JSON.stringify(inversions));}catch{}
  paint(observation?.values||{});
 };
 node('confirm').onchange=node('overlay-filter').onchange=()=>paint(observation?.values||{});
 node('speed').oninput=()=>{
  node('speed-value').textContent=Number(node('speed').value)===0?'Direta':node('speed').value+'°/s';
  window.robotCamera?.speed(Number(node('speed').value));
 };
 const oldTab=tab;
 tab=name=>{
  oldTab(name);
  if(name==='camera-control'){
   document.getElementById('page-title').textContent='Controle por câmera';
   document.getElementById('page-description').textContent='Prévia de pose, mãos e rosto pela webcam do computador.';
   if(!test)loadProfile().catch(error=>message(error.message));
  }else if(stream||starting)stopCamera();
 };
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&(stream||starting))stopCamera();});
 window.addEventListener('pagehide',()=>stopCamera());
});

"use strict";
const armPanels={};
function armLive(device){return armPanels[device.slice(-1)]?.live()===true;}
function previewArmJoint(j){const p=armPanels[j.device.slice(-1)],h=p?.snapshot?.arm,a=p?.snapshot?.axes.find(a=>a.joint===j.id);return p?.live()&&a?{...j,min:h.eixos[a.id].limite_min,max:h.eixos[a.id].limite_max}:j;}
class ArmPanel{
 constructor(side){this.side=side;this.snapshot=null;this.contact=false;this.pending=null;this.timer=null;this.busy=false;this.epoch=0;}
 node(key){return document.getElementById('arm-'+this.side+'-'+key);}
 live(){return this.contact&&this.snapshot?.arm?.ativa===true;}
 cancel(){this.epoch++;this.contact=false;this.pending=null;clearTimeout(this.timer);this.timer=null;}
 values(action,extra={}){const h=this.snapshot?.arm||{};return {action,speed:Number(this.node('speed').value),duration:Number(this.node('duration').value),boot:h.boot_id,session:h.sessao,...extra};}
 async call(path,body){return api('/arms/'+this.side+'/'+path,body===undefined?{}:{method:'POST',body:JSON.stringify(body)});}
 paint(result){
  const previous=this.snapshot?.arm?.boot_id;this.snapshot=result;const h=result.arm;
  if(h.state!=='connected'||!h.ativa||(previous&&previous!==h.boot_id))this.cancel();
  this.node('enable').disabled=!result.standard_mode||!result.can_control||!!(h.armado&&!h.pausada);
  this.node('disable').disabled=!result.can_control||!h.armado;
  this.node('pause').disabled=!this.live();
  this.node('status').textContent=h.falha_pca_travada?'Falha da PCA travada. Nao repita a liberacao; corte a potencia e confira o hardware.':h.state!=='connected'?'Sem identificacao confirmada; conecte a placa.':!result.standard_mode?'Identificado com firmware de teste. Controle conjunto aguarda instalacao do firmware padrao.':this.live()?'LIBERADO: oito servos pelos sliders deste braco.':h.pausada?'PAUSADO: '+h.motivo+'. Clique em Liberar para retomar.':'Identificado. Clique em Liberar para controlar o braco inteiro.';
  if(this.live()){const pose={...state.pose};for(const a of result.axes)pose[a.joint]=h.eixos[a.id].atual_comandado;draw(pose);}
  if(typeof observeTimingMember==='function')observeTimingMember('braco_'+this.side,h.seguranca);
  syncEditorPhysical();return result;
 }
 queue(id,value){
  const h=this.snapshot?.arm,a=this.snapshot?.axes.find(a=>a.joint===id),r=a&&h.eixos?.[a.id];
  if(!this.live()||!a||!Number.isInteger(value)||value<r.limite_min||value>r.limite_max)throw Error('Libere o braco e respeite os limites de cada servo.');
  this.pending={...(this.pending||{}),[a.id]:value};
 }
 async pump(){
  this.timer=null;if(!this.contact)return;if(this.busy){this.timer=setTimeout(()=>this.pump(),200);return;}
  const epoch=this.epoch,targets=this.pending;this.pending=null;this.busy=true;
  try{
   const result=await this.call('control',this.values(targets===null?'contato':'alvos',targets===null?{}:{targets}));
   if(epoch!==this.epoch)return;this.paint(result);
  }catch(e){if(epoch===this.epoch){this.cancel();syncEditorPhysical();this.node('status').textContent='Interrompido sem repeticao: '+e.message;}}
  finally{this.busy=false;if(epoch===this.epoch&&this.contact)this.timer=setTimeout(()=>this.pump(),200);}
 }
 bind(){
  this.node('connect').onclick=async()=>{try{this.paint(await this.call('connect',{}));}catch(e){toast(e.message,true);}};
  this.node('enable').onclick=async()=>{
   if(!this.snapshot?.can_control||!this.snapshot.standard_mode)return;
   if(!confirm('Liberar os oito servos do braco '+(this.side==='e'?'esquerdo':'direito')+'? Braco apoiado, mecanica livre e corte fisico acessivel. A primeira liberacao pode mover todos aos iniciais salvos; retomar conserva a posicao.'))return;
   this.cancel();
   try{const r=await this.call('control',this.values('habilitar',{confirmed:true}));this.paint(r);
    if(r.arm.ativa){this.contact=true;document.getElementById('device').value='braco_'+this.side;state.focus=r.axes[0].joint;for(const a of r.axes)state.pose[a.joint]=r.arm.eixos[a.id].atual_comandado;renderJoints();draw(state.pose);syncEditorPhysical();this.timer=setTimeout(()=>this.pump(),200);}
   }catch(e){try{this.paint(await this.call('status'));}catch{}toast(e.message,true);}
  };
  this.node('disable').onclick=async()=>{
   if(!this.snapshot?.can_control||!confirm('Braco apoiado? Cancelar PWM pode soltar a carga. Os5V continuam ligados.'))return;
   this.cancel();syncEditorPhysical();try{this.paint(await this.call('control',this.values('desabilitar_pwm',{confirmed:true})));}catch(e){toast(e.message,true);}
  };
  this.node('pause').onclick=async()=>{this.cancel();syncEditorPhysical();try{this.paint(await this.call('control',this.values('parar')));}catch(e){toast(e.message,true);}};
  this.node('speed').oninput=()=>this.node('speed-value').textContent=Number(this.node('speed').value)===0?'Direta':this.node('speed').value+' graus/s';
  this.call('status').then(r=>this.paint(r)).catch(e=>{this.node('status').textContent=e.message;});
 }
}
document.addEventListener('DOMContentLoaded',()=>{
 for(const side of ['e','d']){armPanels[side]=new ArmPanel(side);armPanels[side].bind();}
 const oldRequest=requestEditorJoint;requestEditorJoint=(id,value)=>id.startsWith('braco_')?armPanels[id.split('.')[0].slice(-1)].queue(id,value):oldRequest(id,value);
 const oldSync=syncEditorPhysical;syncEditorPhysical=()=>{
  oldSync();const device=document.getElementById('device').value,isArm=device.startsWith('braco_');
  if(isArm){document.getElementById('editor-head-controls').hidden=true;document.getElementById('editor-trunk-controls').hidden=true;document.getElementById('editor-mode-badge').textContent=armLive(device)?'BRACO FISICO: CONTROLE COMPLETO':'BRACO: PREVIA SEM MOVIMENTO';}
  for(const side of ['e','d'])document.getElementById('editor-arm-'+side+'-controls').hidden=device!=='braco_'+side;
  for(const input of document.querySelectorAll('[data-physical-joint]'))if(input.dataset.physicalJoint.startsWith('braco_'))input.disabled=false;
 };
 window.addEventListener('pagehide',()=>Object.values(armPanels).forEach(p=>p.cancel()));
 document.addEventListener('visibilitychange',()=>{if(document.hidden){Object.values(armPanels).forEach(p=>p.cancel());syncEditorPhysical();}});
});

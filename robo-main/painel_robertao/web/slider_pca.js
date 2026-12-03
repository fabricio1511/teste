"use strict";
let sliderIntent=null,sliderTimer=null,sliderSending=false,sliderState=null;
function stopPhysicalSlider(message){
 sliderIntent=null;clearTimeout(sliderTimer);sliderTimer=null;
 document.getElementById("physical-slider-stop").disabled=true;
 if(message)document.getElementById("physical-slider-status").textContent=message;
}
function leaveEditorPhysical(){
 document.getElementById("editor-live").checked=false;
 if(sliderIntent?.source==="editor")stopPhysicalSlider();
 syncEditorPhysical();
}
function syncEditorPhysical(){
 const live=document.getElementById("editor-live").checked,h=sliderState?.head||{};
 document.getElementById("editor-mode-badge").textContent=live?"EDITOR MANUAL FISICO":"EDITOR VIRTUAL";
 document.getElementById("editor-live-status").textContent=live?`Controle fisico manual - eixo reservado: ${h.manual_eixo||"nenhum"}. Ajuste um slider; poses e sequencias nao executam. Prazo ${Math.round((h.sessao_max_ms||60000)/1000)}s.`:"Editor virtual. Habilite PCA e marque controle fisico manual para comandar a cabeca na V5.15.";
 for(const input of document.querySelectorAll("[data-physical-joint]")){
  const joint=state.joints.find(j=>j.id===input.dataset.physicalJoint),id=joint?.id.split(".")[1];
  input.disabled=live&&(!editorManualReady(sliderState)||!joint||joint.device!=="cabeca"||(h.externo_manual&&h.externo_manual!=="nenhum"?h.externo_manual!==id:(!String(joint.channel).startsWith("CH")||(h.manual_eixo&&h.manual_eixo!=="nenhum"&&h.manual_eixo!==id))));
 }
}
function updatePhysicalSlider(result){
 sliderState=result;
 const input=document.getElementById("physical-slider"),id=document.getElementById("manual-h-axis").value;
 const joint=state.joints.find(j=>j.id==="cabeca."+id),h=result?.head||{};
 if(!joint)return;
 input.min=joint.min;input.max=joint.max;input.step=1;
 document.getElementById("physical-slider-limits").textContent=`${joint.name}: minimo ${joint.min}, neutro ${joint.rest}, maximo ${joint.max} graus (codigo).`;
 const ready=result?.can_control_head_slider===true&&document.getElementById("head-power-confirm").checked;
 input.disabled=!ready;
 const adjustable=(h.firmware==="V5.15-EDITOR-60S-2026-11-16"&&h.slider_api===2)||(["V5.16-MANUAL-TEMPO-2026-11-16","V5.17-PROTECAO-2026-11-16","V5.18-PCA13-2026-11-17"].includes(h.firmware)&&h.slider_api===3);
 for(const name of ["physical-speed","editor-speed"]){const field=document.getElementById(name);field.disabled=!adjustable;field.min=h.firmware==="V5.18-PCA13-2026-11-17"?0:1;field.max=h.firmware==="V5.18-PCA13-2026-11-17"?180:10;}
 if(sliderIntent&&(!ready||sliderIntent.boot!==h.boot_id||sliderIntent.session!==h.sessao_pwm))stopPhysicalSlider("Sessao encerrada. Slider nao retoma automaticamente.");
 if(document.getElementById("editor-live").checked&&!editorManualReady(result))leaveEditorPhysical();
 if(!sliderIntent)input.value=Number.isInteger(h.posicoes_comandadas?.[id])?h.posicoes_comandadas[id]:joint.rest;
 document.getElementById("physical-slider-value").textContent=input.value+" graus";
 if(!sliderIntent)document.getElementById("physical-slider-status").textContent=ready?`Arraste para comandar este eixo. Prazo ${Math.round((h.sessao_max_ms||20000)/1000)}s, sem renovacao.`:"PCA desabilitada ou slider sem liberacao. Nenhum alvo enviado.";
 syncEditorPhysical();
}
function requestPhysicalTarget(jointId,angle,source){
 const h=sliderState?.head||{},joint=state.joints.find(j=>j.id==="cabeca."+jointId);
 if(!sliderState?.can_control_head_slider||!document.getElementById("head-power-confirm").checked)throw Error("PCA/slider sem liberacao.");
 if(source==="editor"&&!editorManualReady(sliderState))throw Error("Editor fisico exige V5.15 e liberacao.");
 if(!joint||joint.device!=="cabeca"||!String(joint.channel).startsWith("CH")||!Number.isInteger(angle)||angle<joint.min||angle>joint.max)throw Error("Canal ou angulo fisico invalido.");
 if(h.manual_eixo&&h.manual_eixo!=="nenhum"&&h.manual_eixo!==jointId)throw Error("Outro eixo reservado; encerre a sessao antes de trocar.");
 if(sliderIntent&&sliderIntent.joint!==jointId)throw Error("Outro eixo em controle; consulte o estado antes de trocar.");
 const speed=Number(document.getElementById("physical-speed").value);
 if(sliderIntent){sliderIntent.angle=angle;sliderIntent.speed=speed;sliderIntent.source=source;}
 else sliderIntent={joint:jointId,angle,speed,source,boot:h.boot_id,session:h.sessao_pwm};
 document.getElementById("physical-slider-stop").disabled=false;
 if(!sliderSending&&!sliderTimer)pumpPhysicalSlider();
}
function requestEditorJoint(id,value){
 if(!document.getElementById("editor-live").checked)throw Error("Editor virtual.");
 if(["cabeca.mandibula","cabeca.pescoco_h"].includes(id)){requestMainJoint(id,value);return;}
 requestPhysicalTarget(id.replace(/^cabeca\./,""),value,"editor");
 document.getElementById("manual-h-axis").value=id.split(".")[1];
}
async function pumpPhysicalSlider(){
 sliderTimer=null;if(!sliderIntent||sliderSending)return;
 const intent=sliderIntent,angle=intent.angle,speed=intent.speed;sliderSending=true;
 try{
  const result=await api(sliderState?.head?.firmware==="V5.18-PCA13-2026-11-17"?"/hardware/head/manual-pca":"/hardware/head/pca/slider",{method:"POST",body:JSON.stringify({joint:intent.joint,angle,speed,source:intent.source,boot_id:intent.boot,session:intent.session,confirmation:"SLIDER_PCA_LIMITES_CODIGO"})});
  hardwareResult(result);
  if(sliderIntent===intent){
   const h=result.head;
   document.getElementById("physical-slider-status").textContent=`Comandado ${h.posicoes_comandadas?.[intent.joint]} graus; alvo ${intent.angle}; velocidade ${intent.speed} graus/s. Sem sensor fisico. Watchdog de contato1s.`;
   sliderTimer=setTimeout(pumpPhysicalSlider,250);
  }
 }catch(error){stopPhysicalSlider("Slider interrompido: "+error.message+" Sem repeticao; consulte a cabeca.");leaveEditorPhysical();}
 finally{sliderSending=false;}
}
document.addEventListener("DOMContentLoaded",()=>{
 document.getElementById("physical-slider").addEventListener("input",()=>{
  try{const input=document.getElementById("physical-slider");requestPhysicalTarget(document.getElementById("manual-h-axis").value,Number(input.value),"bancada");document.getElementById("physical-slider-value").textContent=input.value+" graus";}
  catch(error){toast(error.message,true);}
 });
 for(const name of ["physical-speed","editor-speed"]){
  document.getElementById(name).addEventListener("input",()=>{
   const value=Number(document.getElementById(name).value);
   for(const target of ["physical-speed","editor-speed"]){document.getElementById(target).value=value;document.getElementById(target+"-value").textContent=(value===0?"Direta - sem rampa":value+" graus/s");}
   if(sliderState?.head?.externo_manual&&sliderState.head.externo_manual!=="nenhum")document.getElementById("external-speed").value=value;
   if(sliderIntent)sliderIntent.speed=value;
  });
 }
 document.getElementById("editor-connect").onclick=()=>document.getElementById("hardware-connect").click();
 for(const action of ["enable","disable"])document.getElementById("editor-pwm-"+action).onclick=()=>document.getElementById("head-pwm-"+action).click();
 for(const name of ["head-power-confirm","editor-power-confirm"])document.getElementById(name).addEventListener("change",()=>{
  const checked=document.getElementById(name).checked;
  for(const target of ["head-power-confirm","editor-power-confirm"])document.getElementById(target).checked=checked;
  if(!checked){stopPhysicalSlider();leaveEditorPhysical();}
  headButtons();if(sliderState)updatePhysicalSlider(sliderState);
 });
 document.getElementById("editor-live").addEventListener("change",()=>{
  if(document.getElementById("editor-live").checked&&(!editorManualReady(sliderState)||!document.getElementById("head-power-confirm").checked)){
   document.getElementById("editor-live").checked=false;toast("Conecte, confira a alimentacao e habilite a PCA V5.15 antes do editor fisico.",true);
  }
  if(document.getElementById("editor-live").checked){
   for(const [id,value] of Object.entries(sliderState.head.posicoes_comandadas||{}))if(Number.isInteger(value))state.pose["cabeca."+id]=value;
   const h=sliderState.head;
   if(h.externo_manual&&h.externo_manual!=="nenhum"){
    state.pose["cabeca."+h.externo_manual]=h.externos[h.externo_manual].atual_comandado;
    for(const name of ["physical-speed","editor-speed"])document.getElementById(name).value=document.getElementById("external-speed").value;
   }
   renderJoints();draw(state.pose);
  }
  if(!document.getElementById("editor-live").checked&&sliderIntent?.source==="editor")stopPhysicalSlider();
  syncEditorPhysical();
 });
 document.getElementById("physical-slider-stop").onclick=()=>{stopPhysicalSlider("Contato encerrado; watchdog configurado em1s para tentar desligar PWM.");leaveEditorPhysical();};
 document.getElementById("manual-h-axis").addEventListener("change",()=>{stopPhysicalSlider();if(sliderState)updatePhysicalSlider(sliderState);});
 window.addEventListener("blur",()=>{stopPhysicalSlider("Janela sem foco; watchdog configurado em1s.");leaveEditorPhysical();});
 window.addEventListener("pagehide",()=>stopPhysicalSlider());
 document.addEventListener("visibilitychange",()=>{if(document.hidden){stopPhysicalSlider();leaveEditorPhysical();}});
});

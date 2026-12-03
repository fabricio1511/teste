"use strict";
let externalState=null,externalIntent=null,externalTimer=null,externalSending=false;
const durationInputs=["head-duration","editor-duration","external-duration"];
function selectedEnableSeconds(){
 const h=manualHResult?.head||{};
 if(h.atuadores_habilitados&&!h.mandibula_protecao?.ativa)return Math.round((h.sessao_max_ms||60000)/1000);
 return ["V5.16-MANUAL-TEMPO-2026-11-16","V5.17-PROTECAO-2026-11-16","V5.18-PCA13-2026-11-17"].includes(h.firmware)?Number(document.getElementById("head-duration").value):Math.round((h.sessao_max_ms||60000)/1000);
}
function stopExternalContacts(){externalIntent=null;clearTimeout(externalTimer);externalTimer=null;}
function renderExternals(result){
 externalState=result;
 const h=result.head,select=document.getElementById("external-axis"),id=select.value,s=h.externos?.[id];
 const protection=h.mandibula_protecao||{},holding=protection.ativa===true;
 const active=h.externo_manual&&h.externo_manual!=="nenhum";
 if(active)select.value=h.externo_manual;
 const spec=h.externos?.[select.value],ready=result.can_control_head_externals===true;
 for(const name of durationInputs)document.getElementById(name).disabled=!["V5.16-MANUAL-TEMPO-2026-11-16","V5.17-PROTECAO-2026-11-16","V5.18-PCA13-2026-11-17"].includes(h.firmware)||(!!h.atuadores_habilitados&&!holding);
 if(holding)stopExternalContacts();
 const resumed=holding&&spec?.atual_comandado===160&&spec?.alvo===160;
 select.disabled=!!active||externalSending;
 document.getElementById("external-enable").disabled=!ready||(!resumed&&h.atuadores_habilitados!==false)||!document.getElementById("external-confirm").checked||externalSending;
 document.getElementById("external-disable").disabled=!ready||!active||externalSending;
 document.getElementById("external-target").disabled=!ready||!active||holding;
 document.getElementById("external-enable").textContent=holding?"Retomar controle em160 graus":"Ativar articulacao";
 document.getElementById("external-disable").textContent=select.value==="mandibula"?"Parar e manter160 graus":"Desativar PWM";
 document.getElementById("external-confirm-label").textContent=holding?"Conferi a mandibula na posicao intermediaria160 e o corte acessivel.":"Conferi alimentacao, mecanica e corte; mandibula aberta180 ou rotacao livre para90.";
 document.getElementById("external-release").disabled=!ready||!active||select.value!=="mandibula"||!document.getElementById("external-power-off").checked;
 if(externalIntent&&(!active||h.externo_manual!==externalIntent.axis||h.boot_id!==externalIntent.boot||h.sessao_pwm!==externalIntent.session))stopExternalContacts();
 if(spec){
  const target=document.getElementById("external-target");target.min=spec.min;target.max=spec.max;
  if(!externalIntent)target.value=spec.ativo?spec.atual_comandado:spec.inicial;
  document.getElementById("external-target-value").textContent=target.value+" graus";
  document.getElementById("external-limits").textContent=`${spec.canal_pca===13?"PCA CH13":"GPIO"+spec.gpio}: ${spec.min} a ${spec.max} graus; primeiro comando ${spec.inicial}. ${select.value==="mandibula"?"Confirme mandibula aberta antes de ativar.":"Rotacao20 a90 conforme codigo."} Ativar pode mover no primeiro pulso.`;
 }
 document.getElementById("external-status").textContent=active?`Externo ${h.externo_manual}: comandado ${spec?.atual_comandado}, alvo ${spec?.alvo}; sessao ${Math.round(h.sessao_max_ms/1000)}s. Sem sensor fisico. Watchdog1s.`:"Sessao externa desativada. Exige V5.16/liberacao; mandibula no CH13 e rotacao no GPIO32.";
}
async function externalCall(action,axis,angle,boot,session){
 return api("/hardware/head/external",{method:"POST",body:JSON.stringify({axis,action,angle,boot_id:boot,session,
  speed:Number(document.getElementById("external-speed").value),power_off:action==="liberar_pwm",duration_s:Number(document.getElementById("head-duration").value),
  confirmation:action==="liberar_pwm"?"POTENCIA_EXTERNA_DESLIGADA":["habilitar","retomar"].includes(action)?"EXTERNO_INICIAL_CONFERIDO":"EXTERNO_MANUAL_UM_EIXO"})});
}
async function pumpExternal(){
 externalTimer=null;if(!externalIntent||externalSending)return;
 const intent=externalIntent;externalSending=true;
 try{
  hardwareResult(await externalCall("alvo",intent.axis,intent.angle,intent.boot,intent.session));
  if(externalIntent===intent)externalTimer=setTimeout(pumpExternal,250);
 }catch(error){stopExternalContacts();document.getElementById("external-status").textContent="Sem confirmacao; contato interrompido, sem repetir. "+error.message;}
 finally{externalSending=false;if(externalState)renderExternals(externalState);}
}
document.addEventListener("DOMContentLoaded",()=>{
 for(const name of durationInputs)document.getElementById(name).addEventListener("change",()=>{
  const value=document.getElementById(name).value;
  for(const target of durationInputs)document.getElementById(target).value=value;
  headButtons();
 });
 document.getElementById("external-connect").onclick=()=>document.getElementById("hardware-connect").click();
 document.getElementById("external-axis").addEventListener("change",()=>{document.getElementById("external-confirm").checked=false;stopExternalContacts();if(externalState)renderExternals(externalState);});
 document.getElementById("external-confirm").addEventListener("change",()=>{if(!document.getElementById("external-confirm").checked)stopExternalContacts();if(externalState)renderExternals(externalState);});
 document.getElementById("external-speed").addEventListener("input",()=>document.getElementById("external-speed-value").textContent=(Number(document.getElementById("external-speed").value)===0?"Direta - sem rampa":document.getElementById("external-speed").value+" graus/s"));
 document.getElementById("external-target").addEventListener("input",()=>{if(externalIntent){externalIntent.angle=Number(document.getElementById("external-target").value);document.getElementById("external-target-value").textContent=externalIntent.angle+" graus";}});
 document.getElementById("external-enable").onclick=async()=>{
  if(externalSending||!externalState?.can_control_head_externals||!document.getElementById("external-confirm").checked)return;
  const h=externalState.head,axis=document.getElementById("external-axis").value,spec=h.externos?.[axis];if(!spec)return;
  const resume=h.mandibula_protecao?.ativa===true,startAngle=resume?160:spec.inicial;
  if(!confirm(`Ativar somente ${axis} em ${startAngle} graus por ${selectedEnableSeconds()}s? Primeiro pulso pode mover. Mandibula usa CH13 da PCA; rotacao usa GPIO32. Corte fisico acessivel.`))return;
  externalSending=true;stopExternalContacts();
  try{
   const result=await externalCall(resume?"retomar":"habilitar",axis,startAngle,h.boot_id,h.sessao_pwm);hardwareResult(result);
   if(result.head.externo_manual===axis&&result.head.externos?.[axis]?.ativo){
    externalIntent={axis,angle:startAngle,boot:result.head.boot_id,session:result.head.sessao_pwm};
    externalTimer=setTimeout(pumpExternal,250);
   }
  }catch(error){stopExternalContacts();toast(error.message,true);}
  finally{externalSending=false;if(externalState)renderExternals(externalState);}
 };
 document.getElementById("external-disable").onclick=async()=>{
  const h=externalState?.head,axis=h?.externo_manual;if(!axis||axis==="nenhum")return;
  stopExternalContacts();externalSending=true;
  try{hardwareResult(await externalCall("desabilitar",axis,h.externos[axis].alvo,h.boot_id,h.sessao_pwm));}
  catch(error){toast(error.message,true);}
  finally{externalSending=false;if(externalState)renderExternals(externalState);}
 };
 document.getElementById("external-power-off").onchange=()=>{if(externalState)renderExternals(externalState);};
 document.getElementById("external-release").onclick=async()=>{
  const h=externalState?.head;if(!h||!document.getElementById("external-power-off").checked)return;
  if(!confirm("Confirma PCA inteira e servos SEM energia? Liberar sinal somente para manutencao."))return;
  stopExternalContacts();try{hardwareResult(await externalCall("liberar_pwm","mandibula",160,h.boot_id,h.sessao_pwm));}catch(error){toast(error.message,true);}
 };
 window.addEventListener("blur",stopExternalContacts);
 window.addEventListener("pagehide",stopExternalContacts);
 document.addEventListener("visibilitychange",()=>{if(document.hidden)stopExternalContacts();});
});

function editorManualReady(result){return result?.can_control_head_editor===true||(result?.can_control_head_externals===true&&result.head.externo_manual&&result.head.externo_manual!=="nenhum"&&!result.head.mandibula_protecao?.ativa);}
function requestMainJoint(id,value){
 const h=externalState?.head,axis=id.split(".")[1],spec=h?.externos?.[axis];
 if(!externalIntent||externalIntent.axis!==axis||h?.mandibula_protecao?.ativa||!Number.isInteger(value)||value<spec.min||value>spec.max)throw Error("Ative esta articulacao no controle principal antes do editor.");
 externalIntent.angle=value;
}

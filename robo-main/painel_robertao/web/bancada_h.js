"use strict";
let manualHResult=null,manualHBusy=false;
function renderManualH(result){manualHResult=result;updateManualH();if(typeof updatePhysicalSlider==="function")updatePhysicalSlider(result);}
function updateManualH(){
 const select=document.getElementById("manual-h-axis"),text=document.getElementById("manual-h-status");if(!select)return;
 const joints=state.joints.filter(j=>j.device==="cabeca"&&String(j.channel).startsWith("CH"));
 if(joints.length&&select.dataset.scope!=="pca"){
  const chosen=select.value;select.replaceChildren();
  for(const j of joints){const option=document.createElement("option");option.value=j.id.split(".")[1];option.textContent=j.name+" - "+j.channel;select.append(option);}
  for(const label of ["Mandibula - use ativacao separada","Rotacao - use ativacao separada; vertical pendente"]){const option=document.createElement("option");option.textContent=label;option.disabled=true;select.append(option);}
  select.value=joints.some(j=>j.id==="cabeca."+chosen)?chosen:"olho_d_h";select.dataset.scope="pca";
 }
 const h=manualHResult?.head||{},reserved=h.manual_eixo&&h.manual_eixo!=="nenhum";
 if(reserved)select.value=h.manual_eixo;
 select.disabled=!!reserved||manualHBusy;
 const id=select.value,joint=state.joints.find(j=>j.id==="cabeca."+id),current=h.posicoes_comandadas?.[id],target=h.alvos?.[id];
 const low=joint?Math.max(joint.min,joint.rest-2):0,high=joint?Math.min(joint.max,joint.rest+2):0;
 const ready=manualHResult?.can_control_head_manual_pca&&!h.slider_ativo&&h.mandibula_bloqueada===true&&document.getElementById("head-power-confirm").checked&&!manualHBusy&&Number.isInteger(current)&&current===target;
 document.getElementById("manual-h-minus").disabled=!ready||current<=low;
 document.getElementById("manual-h-plus").disabled=!ready||current>=high;
 text.textContent=Number.isInteger(current)?`Atual comandado: ${current} graus; alvo: ${target}; envelope inicial ${low} a ${high}. ${h.atuadores_habilitados?"PCA habilitada":"PCA desabilitada"}. Mandibula ${h.mandibula_bloqueada===true?"bloqueada no firmware":"SEM BLOQUEIO CONFIRMADO"}. Sem sensor de posicao.`:"Exige V5.13 com mandibula bloqueada e liberacao especifica dos15 canais PCA. Nenhum alvo enviado.";
}
async function sendManualH(step){
 if(manualHBusy)return;
 const id=document.getElementById("manual-h-axis").value;
 if(!manualHResult?.can_control_head_manual_pca||!document.getElementById("head-power-confirm").checked)throw Error("Bancada PCA nao liberada.");
 manualHBusy=true;updateManualH();
 try{
  hardwareResult(await api("/hardware/head/pca/step",{method:"POST",body:JSON.stringify({joint:id,step,confirmation:"BANCADA_PCA_UM_EIXO"})}));
  await new Promise(resolve=>setTimeout(resolve,250));
  hardwareResult(await api("/hardware/connect",{method:"POST"}));
 }catch(error){manualHResult=null;document.getElementById("manual-h-status").textContent="Sem confirmacao do alvo. Nao repetir automaticamente; consulte a cabeca.";throw error;}
 finally{manualHBusy=false;if(manualHResult)updateManualH();else{document.getElementById("manual-h-minus").disabled=true;document.getElementById("manual-h-plus").disabled=true;}}
}
document.addEventListener("DOMContentLoaded",()=>{
 document.getElementById("manual-h-axis").addEventListener("change",updateManualH);
 document.getElementById("head-power-confirm").addEventListener("change",updateManualH);
 for(const [id,step] of [["manual-h-minus",-1],["manual-h-plus",1]])document.getElementById(id).onclick=()=>sendManualH(step).catch(error=>toast(error.message,true));
 document.getElementById("head-events").onclick=async()=>{try{const log=await api("/hardware/head/events");document.getElementById("head-event-log").textContent=JSON.stringify(log,null,2);}catch(error){document.getElementById("head-event-log").textContent=error.message;}};
});

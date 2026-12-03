"use strict";
let microphoneSnapshot=null,microphoneBusy=false;
const me=id=>document.getElementById('mic-'+id);
function paintMicrophone(r){
 microphoneSnapshot=r;const m=r.microphone||{},d=r.diagnostic||{},ready=m.state==='connected';
 me('test').disabled=!ready;me('conversation').disabled=!ready;me('stop').disabled=!ready||!m.ativo;me('sample').disabled=!d.buffer_bytes;
 me('status').textContent=!ready?'Microfone nao confirmado. Requer firmware de audio, modulo conectado e consulta.':!m.ativo?'Microfone parado. SCK '+m.bclk_gpio+', WS '+m.ws_gpio+', SD '+m.sd_gpio+'. Testar nao habilita servos.':'CAPTANDO: '+(m.modo==='diagnostico'?'teste local sem conversa.':'conversa com Whisper e Qwen.');
 me('level').value=!m.ativo?0:m.modo==='diagnostico'&&d.posts?d.rms:(m.rms||0);
 me('metrics').textContent='RMS ESP '+(m.rms??'--')+' / pico '+(m.pico??'--')+' / saturadas '+(m.saturadas_bloco??'--')+' / capturados '+(m.blocos_capturados??0)+' / POSTs OK '+(m.posts_ok??0)+' / falhas '+(m.posts_erro??0)+' / fila perdida '+(m.blocos_perdidos??0)+'. Recebidos no teste '+(d.posts||0)+'; amostra '+((d.buffer_bytes||0)/32000).toFixed(1)+'s. Fala no servidor existente inicia em RMS3500.';
}
async function readMicrophone(refresh=false){if(microphoneBusy)return;microphoneBusy=true;try{paintMicrophone(await api('/microphone/status'+(refresh?'?refresh=true':'')));}catch(e){me('status').textContent=e.message;}finally{microphoneBusy=false;}}
async function commandMicrophone(action){
 if(microphoneBusy||!Number.isInteger(microphoneSnapshot?.microphone?.boot_id))return;
 if(!confirm(action==='diagnostico'?'Iniciar teste de captacao local? Ultimos10s apenas na memoria; sem Qwen/voz ou comandos de servos.':action==='conversa'?'Enviar o microfone ao fluxo de conversa existente (Whisper/Qwen/voz no PC)?':'Parar a captacao? Uma resposta de conversa ja iniciada pode terminar.'))return;
 if(action==='conversa')me('player').pause?.();
 microphoneBusy=true;
 try{paintMicrophone(await api('/microphone/control',{method:'POST',body:JSON.stringify({action,boot:microphoneSnapshot.microphone.boot_id,confirmed:true})}));}
 catch(e){me('status').textContent='Sem repeticao automatica: '+e.message;}
 finally{microphoneBusy=false;}
}
document.addEventListener('DOMContentLoaded',()=>{
 me('connect').onclick=()=>readMicrophone(true);
 me('test').onclick=()=>commandMicrophone('diagnostico');me('conversation').onclick=()=>commandMicrophone('conversa');me('stop').onclick=()=>commandMicrophone('parar');
 me('sample').onclick=()=>{me('player').src='/painel/api/v1/microphone/sample.wav?t='+Date.now();me('player').hidden=false;};
 readMicrophone();setInterval(()=>readMicrophone(microphoneSnapshot?.microphone?.state==='connected'),1000);
});

"use strict";

document.addEventListener('DOMContentLoaded',()=>{
 const by=id=>document.getElementById('device-'+id);
 const names={cabeca:'Cabeça',tronco:'Tronco',braco_e:'Braço esquerdo',braco_d:'Braço direito'};
 const reset={1:'energização',2:'reset externo',3:'reset por software',4:'panic',
  5:'watchdog de interrupção',6:'watchdog de tarefa',7:'watchdog',8:'deep sleep',9:'brownout (queda de tensão)'};
 const reasons={perda_contato:'watchdog de comandos do painel',perda_contato_unificado:'watchdog de comandos do painel',
  perda_wifi:'perda de Wi-Fi informada pelo firmware',prazo_sessao:'prazo da sessão',
  falha_pca:'falha PCA/I²C',parada_manual:'pausa solicitada',manutencao:'manutenção',nenhum:'sem pausa informada',
  boot:'início do firmware',wifi_conectado:'Wi-Fi conectado',wifi_desconectado:'Wi-Fi desconectado',
  wifi_desassociado:'desassociação Wi-Fi',controle_liberado:'controle liberado',cancelamento_manual:'PWM cancelado'};
 const states={connected:'respondeu',unavailable:'sem resposta HTTP',identity_mismatch:'identidade ou firmware divergente',
  invalid_response:'resposta inválida',not_configured:'configuração ausente',not_checked:'aguardando consulta'};
 const explain=value=>reasons[value]||value||'motivo não informado';
 const resetText=value=>value==null?'não informado pelo firmware':reset[value]||'código '+value;
 const volts=mv=>(mv/1000).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:3})+' V';
 let waiting=false,port=null,reader=null,opening=false,serialText='';
 async function refresh(){
  if(waiting||document.hidden||document.getElementById('tab-dashboard').hidden||!state.csrf)return;
  waiting=true;
  try{
   const response=await api('/device-monitor'),cards=[];
   for(const [id,name] of Object.entries(names)){
    const data=response.devices[id]||{};
    const card=el('article','panel status-card');
    card.append(el('h3','',name),el('strong','',states[data.state]||'aguardando consulta'));
    if(data.firmware){
     const age=Math.max(0,Math.round(response.now-data.observed_at));
     card.append(el('p','',data.firmware+' · leitura há '+age+' s'),
       el('p','','Boot '+(data.boot_id??'—')+' · sessão '+(data.session??'—')+' · comando '+(data.command??'—')),
       el('p','','Reset: '+resetText(data.reset_reason)+' · RSSI: '+(data.rssi==null?'—':data.rssi+' dBm')),
       el('p','',(data.active?'Controle ativo':data.paused?'Controle pausado':'Controle inativo')+' · '+explain(data.reason)),
       el('p','','PCA: '+(data.pca_fault?'falha travada':data.pca_online?'respondendo':'não inicializada ou sem confirmação')));
    }
    const power=data.supply?.boot_id===data.boot_id?data.supply:null;
    const previous=data.last_supply;
    if(power){
     card.append(el('p','','Alimentação '+power.rail+' · '+volts(power.current_mv)+
      ' · mínimo neste boot '+volts(power.boot_min_mv)));
    }else{
     card.append(el('p','','Tensão sem leitura disponível'));
     if(previous)card.append(el('p','','Última amostra · '+volts(previous.current_mv)+
      ' · mínimo '+volts(previous.boot_min_mv)+' · boot '+previous.boot_id));
    }
    const prior=data.previous_boot_supply;
    if(prior&&prior.boot_id!==previous?.boot_id)card.append(el('p','',
     'Boot anterior '+prior.boot_id+' · mínimo registrado '+volts(prior.boot_min_mv)));
    cards.push(card);
   }
   by('monitor-cards').replaceChildren(...cards);
   for(const [member,logId] of Object.entries({tronco:'trunk',braco_e:'arm-e',braco_d:'arm-d'})){
    const data=response.devices[member];
    const entries=data?.events_in_device||[];
    by(logId+'-events-log').textContent=entries.length?
     ['Boot '+data.events_boot+(data.state==='connected'?'':' · última leitura disponível'),
      ...entries.slice().reverse().map(event=>
      (event.ms/1000).toFixed(2)+' s após o boot · '+explain(event.motivo)+
      ' · Wi-Fi '+(event.wifi?'conectado':'desconectado')+' · '+event.sem_contato_ms+' ms sem contato'+
      (event.wifi_reason>0?' · código Wi-Fi '+event.wifi_reason:'')+(event.falha_pca?' · falha PCA':''))].join('\n'):
     'Aguardando eventos do firmware de diagnóstico.';
   }

   by('monitor-events').textContent=response.events.slice().reverse().map(event=>{
    let text;
    if(event.kind==='connection')text=states[event.value]||event.value;
    if(event.kind==='reboot'){
     text='Novo boot '+event.old+' → '+event.new+' · reset: '+resetText(event.reset_reason);
     if(event.previous_supply)text+=' · mínimo do boot anterior '+volts(event.previous_supply.boot_min_mv);
    }
    if(event.kind==='supply_drop')text='Novo mínimo de alimentação '+event.rail+
     ' · '+volts(event.boot_min_mv)+' · queda registrada de '+volts(event.millivolts)+' · boot '+event.boot_id;
    if(event.kind==='control')text=(event.active?'Controle ativo':event.paused?'Controle pausado':'Controle inativo')+
      ' · '+explain(event.reason)+(event.pca_fault?' · falha PCA travada':'');
    return new Date(event.at*1000).toLocaleTimeString('pt-BR')+' · '+names[event.member]+' · '+text;
   }).join('\n')||'Aguardando leituras.';
  }catch(error){by('monitor-events').textContent='Diagnóstico indisponível: '+error.message;}
  finally{waiting=false;}
 }
 setInterval(refresh,1200);
 by('monitor-refresh').onclick=async()=>{
  const button=by('monitor-refresh');
  button.disabled=true;
  try{
   await api('/connections');
   await refresh();
  }catch(error){by('monitor-events').textContent=error.message;}
  finally{button.disabled=false;}
 };
 by('head-events').onclick=async()=>{
  const button=by('head-events'),log=by('head-events-log');
  button.disabled=true;log.hidden=false;log.textContent='Consultando a cabeça pela rede…';
  try{
   const report=await api('/hardware/head/events');
   const header='Cabeça · '+report.firmware+' · reset: '+resetText(report.reset_reason);
   const lines=(report.eventos||[]).map(e=>{
    const t=(e.ms/1000).toFixed(2)+' s após o boot';
    const axis=e.eixo&&e.eixo!=='nenhum'? ' · '+e.eixo : '';
    const target=Number.isInteger(e.alvo)&&e.alvo>=0?' · alvo '+e.alvo+'°':'';
    return t+' · '+explain(e.evento)+axis+target;
   });
   log.textContent=[header,...(lines.length?lines:['Nenhum evento disponível neste boot.'])].join('\n');
  }catch(error){log.textContent='Eventos internos da cabeça indisponíveis: '+error.message;}
  finally{button.disabled=false;}
 };
 window.addEventListener('robertao-camera-stop',event=>{
  by('monitor-camera').textContent='Última parada da câmera · '+new Date().toLocaleTimeString('pt-BR')+' · '+event.detail;
 });
 function buttons(){
  by('serial-open').disabled=opening||!!port||!navigator.serial||!by('serial-confirm').checked;
  by('serial-close').disabled=!reader;
 }
 by('serial-confirm').onchange=buttons;
 if(!navigator.serial)by('serial-status').textContent='Use Chrome ou Edge no endereço local para abrir USB serial.';
 by('serial-open').onclick=async()=>{
  if(opening||port||!by('serial-confirm').checked)return;
  opening=true;buttons();
  try{
   const selected=await navigator.serial.requestPort();
   await selected.open({baudRate:115200});
   port=selected;reader=port.readable.getReader();buttons();
   serialText='';by('serial-log').textContent='';
   by('serial-status').textContent='Lendo USB. Nenhum comando será enviado.';
   const decoder=new TextDecoder();
   while(reader){
    const {value,done}=await reader.read();
    if(done)break;
    serialText=(serialText+decoder.decode(value,{stream:true})).slice(-32000);
    by('serial-log').textContent=serialText;
    by('serial-log').scrollTop=by('serial-log').scrollHeight;
    if(/brownout detector|rst:0x[0-9a-f]+\s*\(RTCWDT_BROWN_OUT_RESET\)/i.test(serialText))
     by('serial-status').textContent='O log serial contém indicação de brownout.';
   }
  }catch(error){by('serial-status').textContent='Serial: '+error.message;}
  finally{
   if(reader){reader.releaseLock();reader=null;}
   if(port){try{await port.close();}catch{}port=null;}
   opening=false;by('serial-confirm').checked=false;buttons();
  }
 };
 by('serial-close').onclick=async()=>{if(reader)await reader.cancel();};
 buttons();
});

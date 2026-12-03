#pragma once
// INMP441:3V3/GND,L-R=GND,BCLK13,WS14,SD27. Sem relacao com PCA/servos.
constexpr int MIC_BCLK=13,MIC_WS=14,MIC_SD=27,MIC_RATE=16000,MIC_SAMPLES=1024;
static_assert(MIC_BCLK!=21&&MIC_BCLK!=22&&MIC_WS!=25&&MIC_WS!=33&&MIC_SD==27,"Pinos independentes dos atuadores");
struct MicBlock{uint32_t generation;int count;int16_t samples[MIC_SAMPLES];};
i2s_chan_handle_t micRx=nullptr;
QueueHandle_t micQueue=nullptr;
TaskHandle_t micCaptureTask=nullptr,micNetworkTask=nullptr;
volatile bool micRunning=false,micEnabled=false,micOtaPause=false,micPosting=false;
volatile uint32_t micGeneration=0,micCommand=0,micCaptured=0,micSent=0,micDropped=0,micErrors=0,micReadErrors=0,micLastOk=0;
volatile int micRms=0,micPeak=0,micClipped=0,micHttp=0;
const char*micMode="off";const char*micFault="nenhum";
int32_t micRaw[MIC_SAMPLES*2];uint8_t micPayload[MIC_SAMPLES*2*4];

void tarefaMicrofoneCaptura(void*){
 float previousX=0,previousY=0;uint32_t filterGeneration=UINT32_MAX;
 MicBlock block;
 for(;;){
  if(!micRunning||micOtaPause){vTaskDelay(pdMS_TO_TICKS(20));continue;}
  const uint32_t generation=micGeneration;size_t received=0;
  esp_err_t err=i2s_channel_read(micRx,micRaw,sizeof(micRaw),&received,100);
  if(!micRunning||generation!=micGeneration||micOtaPause)continue;
  if(err!=ESP_OK||received<8){++micReadErrors;vTaskDelay(pdMS_TO_TICKS(5));continue;}
  int count=min(MIC_SAMPLES,int(received/8));block.count=count;block.generation=generation;
  if(filterGeneration!=generation){previousX=float(micRaw[0]>>16);previousY=0;filterGeneration=generation;}
  int peak=0,clipped=0;uint64_t squares=0;
  for(int i=0;i<count;++i){
   // Captura dois slots32bit para garantir64 BCLK/frame; usa somente LEFT.
   float x=float(micRaw[i*2]>>16),y=x-previousX+0.995f*previousY;
   previousX=x;previousY=y;int value=int(y*2.0f);
   if(value<-32768||value>32767)++clipped;
   value=constrain(value,-32768,32767);block.samples[i]=int16_t(value);
   peak=max(peak,abs(value));squares+=int64_t(value)*value;
  }
  micRms=int(sqrt(double(squares)/count));micPeak=peak;micClipped=clipped;++micCaptured;
  if(micRunning&&generation==micGeneration&&xQueueSend(micQueue,&block,0)!=pdTRUE)++micDropped;
 }
}
void tarefaMicrofoneRede(void*){
 MicBlock block;size_t used=0;uint32_t generation=0;
 for(;;){
  if(!micRunning||micOtaPause||WiFi.status()!=WL_CONNECTED){used=0;while(xQueueReceive(micQueue,&block,0)==pdTRUE){}vTaskDelay(pdMS_TO_TICKS(20));continue;}
  if(xQueueReceive(micQueue,&block,pdMS_TO_TICKS(50))!=pdTRUE)continue;
  if(block.generation!=micGeneration||!micRunning)continue;
  if(generation!=block.generation){used=0;generation=block.generation;}
  const size_t bytes=block.count*sizeof(int16_t);
  if(used+bytes>sizeof(micPayload))used=0;
  memcpy(micPayload+used,block.samples,bytes);used+=bytes;
  if(used<sizeof(micPayload))continue;
  if(!micRunning||micOtaPause||generation!=micGeneration){used=0;continue;}
  const bool diagnostic=strcmp(micMode,"diagnostico")==0;
  WiFiClient client;HTTPClient http;http.setConnectTimeout(300);http.setTimeout(600);http.setReuse(false);
  const char*url=diagnostic?"http://192.168.3.10:3000/audio_diagnostico":"http://192.168.3.10:3000/audio_chunk";
  micPosting=true;int result=-1;
  if(http.begin(client,url)){
   http.addHeader("Content-Type","application/octet-stream");
   if(diagnostic){http.addHeader("X-Robertao-Token",ROBERTAO_TRACKING_TOKEN);http.addHeader("X-Robertao-Audio-Run",String(pwmBootId)+":"+String(generation));}
   result=http.POST(micPayload,used);http.end();
  }
  micPosting=false;micHttp=result;
  if(result>=200&&result<300){++micSent;micLastOk=millis();}else ++micErrors;
  used=0; // Bloco de audio perdido nunca e repetido automaticamente.
 }
}
bool inicializarMicrofone(){
 if(micRx)return true;
 micQueue=xQueueCreate(16,sizeof(MicBlock));if(!micQueue){micFault="sem_memoria_fila";return false;}
 i2s_chan_config_t channel=I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0,I2S_ROLE_MASTER);
 channel.dma_desc_num=8;channel.dma_frame_num=256;
 esp_err_t err=i2s_new_channel(&channel,nullptr,&micRx);
 if(err!=ESP_OK){vQueueDelete(micQueue);micQueue=nullptr;micRx=nullptr;micFault="i2s_canal";return false;}
 i2s_std_config_t standard={};standard.clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(MIC_RATE);
 standard.slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_STEREO);
 standard.gpio_cfg.mclk=I2S_GPIO_UNUSED;standard.gpio_cfg.bclk=gpio_num_t(MIC_BCLK);standard.gpio_cfg.ws=gpio_num_t(MIC_WS);
 standard.gpio_cfg.dout=I2S_GPIO_UNUSED;standard.gpio_cfg.din=gpio_num_t(MIC_SD);
 err=i2s_channel_init_std_mode(micRx,&standard);
 if(err!=ESP_OK){i2s_del_channel(micRx);micRx=nullptr;vQueueDelete(micQueue);micQueue=nullptr;micFault="i2s_config";return false;}
 if(xTaskCreate(tarefaMicrofoneCaptura,"mic_capture",6144,nullptr,2,&micCaptureTask)!=pdPASS){i2s_del_channel(micRx);micRx=nullptr;vQueueDelete(micQueue);micQueue=nullptr;micFault="sem_task_captura";return false;}
 if(xTaskCreate(tarefaMicrofoneRede,"mic_post",8192,nullptr,1,&micNetworkTask)!=pdPASS){vTaskDelete(micCaptureTask);micCaptureTask=nullptr;i2s_del_channel(micRx);micRx=nullptr;vQueueDelete(micQueue);micQueue=nullptr;micFault="sem_task_rede";return false;}
 return true;
}
void pararMicrofone(){
 micRunning=false;++micGeneration;micMode="off";
 if(micRx&&micEnabled){i2s_channel_disable(micRx);micEnabled=false;}
 if(micQueue)xQueueReset(micQueue);
}
void microfonePararOta(){micOtaPause=true;pararMicrofone();}
void microfoneAposFalhaOta(){micOtaPause=false;}
String jsonMicrofone(){
 String s=String("{\"firmware\":\"")+TRACKING_FIRMWARE+"\",\"mac\":\""+WiFi.macAddress()+"\",\"mic_api\":1,\"boot_id\":"+pwmBootId+",\"ultimo_comando\":"+micCommand+",\"sessao\":"+micGeneration;
 s+=String(",\"ativo\":")+(micRunning?"true":"false")+",\"inicializado\":"+(micRx?"true":"false")+",\"modo\":\""+micMode+"\",\"frequencia_hz\":16000,\"canais\":1,\"bits_pcm\":16,\"bclk_gpio\":13,\"ws_gpio\":14,\"sd_gpio\":27,\"canal_i2s\":\"left\",\"rms\":"+micRms+",\"pico\":"+micPeak+",\"saturadas_bloco\":"+micClipped;
 s+=String(",\"blocos_capturados\":")+micCaptured+",\"posts_ok\":"+micSent+",\"posts_erro\":"+micErrors+",\"blocos_perdidos\":"+micDropped+",\"erros_leitura\":"+micReadErrors+",\"ultimo_http\":"+micHttp+",\"ultimo_ok_ms\":"+micLastOk+",\"post_em_andamento\":"+(micPosting?"true":"false")+",\"heap_livre\":"+ESP.getFreeHeap()+",\"falha\":\""+micFault+"\"}";return s;
}
void receberMicrofone(){
 if(!autorizarTrackingHttp())return;
 uint32_t boot,command;
 if(otaEmAndamento||micOtaPause||!trackingInteiro(servidorControle.arg("boot_id"),boot)||boot!=pwmBootId||!trackingInteiro(servidorControle.arg("comando_id"),command)||command<=micCommand){servidorControle.send(409,"application/json","{\"erro\":\"boot_sequencia_ou_ota\"}");return;}
 String action=servidorControle.arg("acao");
 if(action!="diagnostico"&&action!="conversa"&&action!="parar"){servidorControle.send(422,"application/json","{\"erro\":\"acao_invalida\"}");return;}
 pararMicrofone();micCommand=command;
 if(action!="parar"){
  if(!inicializarMicrofone()||i2s_channel_enable(micRx)!=ESP_OK){micFault="inicializacao_i2s";servidorControle.send(503,"application/json","{\"erro\":\"microfone_indisponivel\"}");return;}
  micEnabled=true;micMode=action=="diagnostico"?"diagnostico":"conversa";micRunning=true;micFault="nenhum";
 }
 servidorControle.sendHeader("Cache-Control","no-store");servidorControle.send(200,"application/json",jsonMicrofone());
}
void configurarMicrofoneHttp(){
 servidorControle.on("/api/audio/status",HTTP_GET,[]{if(autorizarTrackingHttp()){servidorControle.sendHeader("Cache-Control","no-store");servidorControle.send(200,"application/json",jsonMicrofone());}});
 servidorControle.on("/api/audio/controle",HTTP_POST,receberMicrofone);
 // Nenhum I2S, task, PCA, servo ou envio de audio no boot.
}

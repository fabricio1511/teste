#pragma once
#include <atomic>
#include <esp_system.h>
// Referencias: Markdown ESP-03 direito V5. Sinais proprios, sem reutilizar pulsos da esquerda.
// Sem ESP32Servo, attach, LEDC, bibliotecas de movimentos ou sequencias salvas.
// OE nao ligado: cancelamento por registradores, sem corte de potencia.
constexpr char ARM_FIRMWARE[]="V6.3-DIAGNOSTICO-DIREITO-2026-11-26";
constexpr uint32_t ARM_OSC=27000000,ARM_FREQ=50;
constexpr uint8_t ARM_COUNT=8;
struct ArmAxis{const char*name;uint8_t ch;int lo,hi,rest;};
constexpr ArmAxis armAxes[ARM_COUNT]={
 {"mindinho",6,5,180,180},{"anelar",9,20,180,180},
 {"medio",14,10,180,180},{"indicador",10,10,180,180},
 {"polegar",7,50,180,180},{"punho",15,0,180,180},
 {"biceps",5,20,120,105},{"rotacao",4,90,180,90}
};
constexpr int armPulseLo[8]={195,205,205,205,205,150,1000,544};
constexpr int armPulseHi[8]={440,410,410,410,410,600,2000,2400};
constexpr bool armRawTicks[8]={true,true,true,true,true,true,false,false};
constexpr bool armInverted[8]={false,false,false,false,false,true,false,false};
constexpr int armSignal(int id,int angle){return armInverted[id]?armPulseHi[id]+angle*(armPulseLo[id]-armPulseHi[id])/180:armPulseLo[id]+angle*(armPulseHi[id]-armPulseLo[id])/180;}
static_assert(armSignal(5,0)==600&&armSignal(5,180)==150,"Punho direito invertido preservado");
static_assert(armSignal(6,25)==1138&&armSignal(6,105)==1583,"Biceps direito1000-2000us preservado");
static_assert(armAxes[6].ch==5&&armAxes[7].ch==4,"Migracao PCA solicitada");
Adafruit_PWMServoDriver armPca(0x40);
WebServer armHttp(80);
uint32_t armBoot=esp_random(),armSession=0,armCommand=0,armStarted=0,armContact=0,armLast=0,armFraction=0,armDuration=60000,armSpeed=10,armProbe=0,armWifiTry=0;
int armCurrent[8]={-1,-1,-1,-1,-1,-1,-1,-1},armTarget[8]={-1,-1,-1,-1,-1,-1,-1,-1},armUs[8]={0},armAxis=-1,armLow[8]={0},armHigh[8]={180,180,180,180,180,180,180,180};
bool armInitialized=false,armOnline=false,armFault=false,armArmed=false,armActive=false,armPaused=false,armOta=false,armOtaReady=false,armHttpReady=false;
bool armSegContact=true,armSegWifi=true,armSegDeadline=true;
uint8_t armPrescale=0,armOffCount=0,armCursor=0;
uint32_t armAxisLast[8]={0},armAxisFraction[8]={0};
const char*armReason="manutencao";

struct ArmEvent {
 uint32_t ms, semContato;
 const char* motivo;
 bool wifi, falhaPca;
 int wifiReason;
};
constexpr size_t ARM_EVENTS=12;
ArmEvent armEvents[ARM_EVENTS]{};
size_t armEventNext=0,armEventCount=0;
std::atomic<unsigned> armDisconnectReason{0};
bool armWifiSeen=false;

void armTrace(const char* motivo,int wifiReason=0){
 const uint32_t now=millis();
 armEvents[armEventNext]={now,armArmed?now-armContact:0,motivo,
  WiFi.status()==WL_CONNECTED,armFault,wifiReason};
 armEventNext=(armEventNext+1)%ARM_EVENTS;
 if(armEventCount<ARM_EVENTS)++armEventCount;
}

bool armRead(uint8_t reg,uint8_t&value){
 Wire.beginTransmission(0x40);Wire.write(reg);
 if(Wire.endTransmission(false)!=0||Wire.requestFrom(uint8_t(0x40),uint8_t(1))!=1)return false;
 value=Wire.read();return true;
}
uint8_t armFullOff(){
 if(!armInitialized)return 0;
 Wire.beginTransmission(0x40);Wire.write(uint8_t(0xFD));Wire.write(uint8_t(0x10));
 if(Wire.endTransmission()!=0)return 0;
 uint8_t n=0,value;
 for(uint8_t ch=0;ch<16;++ch)if(armRead(0x09+4*ch,value)&&(value&0x10))++n;
 return n;
}
void armPause(const char*reason){if(!armArmed)return;if(armActive||strcmp(armReason,reason)!=0)armTrace(reason);armActive=false;armPaused=true;armReason=reason;for(int i=0;i<8;++i)armTarget[i]=armCurrent[i];armFraction=0;}
void armLatch(){armFault=true;armOnline=false;armOffCount=armFullOff();armPause("falha_pca");if(!armArmed){armTrace("falha_pca");armReason="falha_pca";for(int i=0;i<8;++i){armCurrent[i]=armTarget[i]=-1;armUs[i]=0;}}}
bool armCheck(){
 if(!armInitialized||armFault)return false;
 uint8_t prescale,mode;
 bool ok=armRead(0xFE,prescale)&&prescale==armPrescale&&armRead(0x00,mode)&&!(mode&0x10);
 if(ok&&armArmed){uint8_t value;for(int ch=0;ch<16;++ch) {bool used=false;for(int i=0;i<8;++i)if(ch==armAxes[i].ch)used=true;if(!used&&(!armRead(0x09+4*ch,value)||!(value&0x10))){ok=false;break;}}}
 if(!ok){armLatch();return false;}armOnline=true;return true;
}
bool armInitialize(){
 if(armFault)return false;
 if(armInitialized)return armCheck();
 if(!Wire.begin(21,22))return false;
 Wire.setClock(100000);Wire.setTimeOut(15);armInitialized=true;
 if(armFullOff()!=16||!armPca.begin()){armLatch();return false;}
 armPca.setOscillatorFrequency(ARM_OSC);armPca.setPWMFreq(ARM_FREQ);
 armPrescale=armPca.readPrescale();armOffCount=armFullOff();
 if(armOffCount!=16){armLatch();return false;}
 return armCheck();
}
bool armWrite(int id,int angle){
 if(id<0||id>=8||angle<armAxes[id].lo||angle>armAxes[id].hi||angle<armLow[id]||angle>armHigh[id]||!armOnline||armFault)return false;
 const int signal=armSignal(id,angle);
 const int us=armRawTicks[id]?uint64_t(signal)*(armPrescale+1)*1000000/ARM_OSC:signal;
 // Mesma conversao writeMicroseconds da biblioteca Adafruit, usando o prescale real.
 uint16_t ticks=armRawTicks[id]?signal:uint64_t(us)*ARM_OSC/(uint64_t(armPrescale+1)*1000000);
 if(armPca.setPWM(armAxes[id].ch,0,ticks)!=0)return false;
 uint8_t lo,hi;
 if(!armRead(0x08+4*armAxes[id].ch,lo)||!armRead(0x09+4*armAxes[id].ch,hi)||((uint16_t(hi)<<8)|lo)!=ticks)return false;
 armUs[id]=us;armOffCount=8;return true;
}
bool armDisable(){
 armActive=false;armPaused=armArmed;if(armArmed)for(int i=0;i<8;++i)armTarget[i]=armCurrent[i];
 armOffCount=armFullOff();
 if(armOffCount!=16){armFault=true;armOnline=false;armReason="off_nao_confirmado";return false;}
 armArmed=false;armPaused=false;armAxis=-1;armReason="cancelamento_manual";armTrace(armReason);
 for(int i=0;i<8;++i){armCurrent[i]=armTarget[i]=-1;armUs[i]=0;}
 return true;
}
void armTick(uint32_t now){
 if(!armActive||!armArmed)return;
 if(armFault||!armOnline){armPause("falha_pca");return;}
 if(armSegWifi&&WiFi.status()!=WL_CONNECTED){armPause("perda_wifi");return;}
 if(armSegContact&&uint32_t(now-armContact)>=1000){armPause("perda_contato");return;}
 if(armSegDeadline&&uint32_t(now-armStarted)>=armDuration){armPause("prazo_sessao");return;}
 if(uint32_t(now-armProbe)>=500){armProbe=now;if(!armCheck())return;}
 if(uint32_t(now-armLast)<20)return;
 armLast=now;const uint32_t budget=micros();int writes=0;
 // Round robin: max4 escritas/5ms por passagem; nenhuma espera pelo percurso.
 for(int n=0;n<8&&writes<4;++n){
  int id=armCursor;armCursor=(armCursor+1)%8;
  uint64_t credit=uint64_t(uint32_t(now-armAxisLast[id]))*armSpeed+armAxisFraction[id];
  armAxisLast[id]=now;armAxisFraction[id]=credit%1000;
  int delta=armTarget[id]-armCurrent[id];int step=armSpeed==0?abs(delta):min(abs(delta),int(credit/1000));
  if(step){int angle=armCurrent[id]+(delta>0?step:-step);if(!armWrite(id,angle)){armLatch();return;}armCurrent[id]=angle;++writes;}
  if(uint32_t(micros()-budget)>=5000)break;
 }

}
String armStatus(bool includeEvents=false){
 String s=String("{\"firmware\":\"")+ARM_FIRMWARE+"\",\"membro\":\"braco_d\",\"mac\":\""+WiFi.macAddress()+"\",\"braco_api\":3,\"modo_padrao\":true,\"boot_id\":"+armBoot+",\"sessao\":"+armSession+",\"sessao_pwm\":"+armSession+",\"ultimo_comando\":"+armCommand+",\"eixo_ativo\":"+armAxis;
 s+=String(",\"armado\":")+(armArmed?"true":"false")+",\"ativa\":"+(armActive?"true":"false")+",\"pausada\":"+(armPaused?"true":"false")+",\"falha_pca_travada\":"+(armFault?"true":"false")+",\"pca_online\":"+(armOnline?"true":"false")+",\"pca_endereco\":64,\"frequencia_hz\":50,\"oscilador_hz\":27000000,\"pwm_direto\":false,\"pwm_off_confirmados\":"+armOffCount+",\"motivo\":\""+armReason+"\",\"velocidade\":"+armSpeed+",\"watchdog_ms\":1000,\"prazo_ms\":"+armDuration;
 s+=String(",\"seguranca\":{\"api\":1,\"contato\":")+(armSegContact?"true":"false")+",\"wifi\":"+(armSegWifi?"true":"false")+",\"prazo\":"+(armSegDeadline?"true":"false")+"},\"eixos\":[";
 for(int i=0;i<8;++i){const ArmAxis&a=armAxes[i];if(i)s+=",";
 s+=String("{\"id\":")+i+",\"nome\":\""+a.name+"\",\"canal\":"+a.ch+",\"min\":"+a.lo+",\"max\":"+a.hi+",\"neutro\":"+a.rest+",\"pulso_unidade\":\""+(armRawTicks[i]?"ticks":"us")+"\",\"pulso_min\":"+armPulseLo[i]+",\"pulso_max\":"+armPulseHi[i]+",\"pulso_invertido\":"+(armInverted[i]?"true":"false")+",\"limite_min\":"+(armArmed?armLow[i]:a.lo)+",\"limite_max\":"+(armArmed?armHigh[i]:a.hi)+",\"atual_comandado\":"+armCurrent[i]+",\"destino\":"+armTarget[i]+",\"pulso_us_comandado\":"+armUs[i]+",\"pulso_comandado\":"+(armCurrent[i]<0?0:armSignal(i,armCurrent[i]))+"}";}
 const esp_partition_t *p=esp_ota_get_running_partition(),*next=esp_ota_get_next_update_partition(nullptr);
 s+="]";if(p&&next)s+=String(",\"slot\":\"")+p->label+"\",\"slot_offset\":"+p->address+",\"slot_bytes\":"+p->size+",\"ota_bytes\":"+next->size;
 esp_ota_img_states_t state;if(p&&esp_ota_get_state_partition(p,&state)==ESP_OK)s+=String(",\"ota_estado\":")+int(state);
 s+=String(",\"uptime_ms\":")+millis()+",\"reset_reason\":"+int(esp_reset_reason());
 if(WiFi.status()==WL_CONNECTED)s+=String(",\"rssi_dbm\":")+WiFi.RSSI();
 if(includeEvents){
  s+=",\"diagnostico_api\":1,\"eventos\":[";
  for(size_t i=0;i<armEventCount;++i){
   const auto& e=armEvents[(armEventNext+ARM_EVENTS-armEventCount+i)%ARM_EVENTS];
   if(i)s+=",";
   s+=String("{\"ms\":")+e.ms+",\"motivo\":\""+e.motivo+"\",\"wifi\":"+(e.wifi?"true":"false")+
    ",\"sem_contato_ms\":"+e.semContato+",\"falha_pca\":"+(e.falhaPca?"true":"false")+
    ",\"wifi_reason\":"+e.wifiReason+"}";
  }
  s+="]";
 }
 s+="}";return s;
}
bool armAuth(){if(strlen(ROBERTAO_TOKEN_API)<32||armHttp.header("X-Robertao-Token")!=ROBERTAO_TOKEN_API){armHttp.send(401,"application/json","{\"erro\":\"nao_autorizado\"}");return false;}return true;}
void armReply(bool includeEvents=false){armHttp.sendHeader("Cache-Control","no-store");armHttp.send(200,"application/json",armStatus(includeEvents));}
void armError(int code,const char*reason){armHttp.send(code,"application/json",String("{\"erro\":\"")+reason+"\"}");}
bool armNumber(const String&s,uint32_t&value){if(!s.length()||s.length()>10)return false;uint64_t n=0;for(size_t i=0;i<s.length();++i){if(s[i]<'0'||s[i]>'9')return false;n=n*10+s[i]-'0';if(n>UINT32_MAX)return false;}value=n;return true;}
void armControl(){
 if(!armAuth())return;armTick(millis());
 uint32_t boot,session,seq,speed,duration;
 if(armOta||!armNumber(armHttp.arg("boot_id"),boot)||boot!=armBoot||!armNumber(armHttp.arg("sessao_pwm"),session)||session!=armSession||!armNumber(armHttp.arg("comando_id"),seq)||seq<=armCommand){armError(409,"boot_sessao_sequencia_ou_ota");return;}
 String action=armHttp.arg("acao");
 // Rejeitar um nono eixo ou alvos ocultos numa acao sem movimento.
 for(int n=0;n<armHttp.args();++n){String k=armHttp.argName(n);if(k.startsWith("t_")&&(action!="alvos"||k.length()!=3||k[2]<'0'||k[2]>'7')){armError(422,"alvo_desconhecido");return;}}

 if(action=="seguranca"){
  String c=armHttp.arg("seg_contato"),w=armHttp.arg("seg_wifi"),p=armHttp.arg("seg_prazo");
  if((c!="0"&&c!="1")||(w!="0"&&w!="1")||(p!="0"&&p!="1")){armError(422,"seguranca_invalida");return;}
  armSegContact=c=="1";armSegWifi=w=="1";armSegDeadline=p=="1";armCommand=seq;armReply();return;
 }
 if(action=="parar"){armCommand=seq;armPause("parada_manual");armReply();return;}
 if(action=="desabilitar_pwm"){armCommand=seq;if(!armDisable()){armError(503,"pca_off_nao_confirmado");return;}armReply();return;}
 if(!armNumber(armHttp.arg("velocidade"),speed)||speed>180){armError(422,"velocidade_invalida");return;}
 if(action=="habilitar"){
  if(armHttp.arg("confirmacao")!="BRACO_DIREITO_COMPLETO_CONFERIDO"||!armNumber(armHttp.arg("duracao_s"),duration)||(duration!=15&&duration!=30&&duration!=60&&duration!=120&&duration!=300)||(armArmed&&!armPaused)){armError(409,"conferencia_ou_sessao");return;}
  uint32_t lo[8],hi[8],initial[8];
  // Validar os oito canais antes de inicializar ou escrever qualquer saida.
  for(int i=0;i<8;++i){
   if(!armNumber(armHttp.arg("lo_"+String(i)),lo[i])||!armNumber(armHttp.arg("hi_"+String(i)),hi[i])||!armNumber(armHttp.arg("in_"+String(i)),initial[i])||lo[i]<uint32_t(armAxes[i].lo)||hi[i]>uint32_t(armAxes[i].hi)||lo[i]>hi[i]||initial[i]<lo[i]||initial[i]>hi[i]||(armArmed&&(armCurrent[i]<int(lo[i])||armCurrent[i]>int(hi[i])))){armError(422,"calibracao_invalida");return;}
  }
  if(armFault||!armInitialize()){armError(503,"pca_ausente_ou_travada");return;}
  const bool resume=armArmed;
  if(!resume&&armFullOff()!=16){armLatch();armError(503,"falha_habilitacao");return;}
  for(int i=0;i<8;++i){armLow[i]=lo[i];armHigh[i]=hi[i];}
  if(!resume){for(int i=0;i<8;++i){if(!armWrite(i,initial[i])){armLatch();armError(503,"falha_habilitacao");return;}armCurrent[i]=initial[i];}}
  for(int i=0;i<8;++i){armTarget[i]=armCurrent[i];armAxisLast[i]=millis();armAxisFraction[i]=0;}
  armArmed=armActive=true;armPaused=false;++armSession;armCommand=seq;armSpeed=speed;armDuration=duration*1000;armStarted=armContact=armLast=millis();armReason="nenhum";armTrace("controle_liberado");armReply();return;
 }
 if((action!="alvos"&&action!="contato")||!armArmed||!armActive){armError(409,"controle_inativo");return;}
 uint32_t targets[8];bool present[8]={false};int count=0;
 for(int i=0;i<8;++i){String key="t_"+String(i);if(armHttp.hasArg(key)){
  if(action!="alvos"||!armNumber(armHttp.arg(key),targets[i])||targets[i]<uint32_t(armLow[i])||targets[i]>uint32_t(armHigh[i])||targets[i]<uint32_t(armAxes[i].lo)||targets[i]>uint32_t(armAxes[i].hi)){armError(422,"alvo_invalido");return;}present[i]=true;++count;
 }}
 if(action=="alvos"&&!count){armError(422,"alvos_ausentes");return;}
 if(!armCheck()){armError(503,"falha_pca");return;}
 // Nenhum alvo e aplicado se qualquer outro do lote for invalido.
 for(int i=0;i<8;++i)if(present[i])armTarget[i]=targets[i];
 if(armSpeed!=speed){for(int i=0;i<8;++i){armAxisLast[i]=millis();armAxisFraction[i]=0;}}
 armSpeed=speed;armCommand=seq;armContact=millis();armReply();

}
void iniciarBraco(){
 Serial.begin(115200);
 armTrace("boot");
 // Nenhum Wire.begin/PCA.begin/attach/PWM no boot; GPIO18/19 sem sinal de servo.
 pinMode(18,INPUT);pinMode(19,INPUT);
 const char*headers[]={"X-Robertao-Token"};armHttp.collectHeaders(headers,1);
 armHttp.on("/api/servos/status",HTTP_GET,[]{if(armAuth())armReply(true);});
 armHttp.on("/api/manutencao/status",HTTP_GET,[]{if(armAuth())armReply(true);});
 armHttp.on("/api/manual/controle",HTTP_POST,armControl);
 armHttp.onNotFound([]{armError(404,"rota_inexistente");});
 WiFi.onEvent([](WiFiEvent_t,WiFiEventInfo_t info){
  armDisconnectReason.store(unsigned(info.wifi_sta_disconnected.reason)+1);
 },ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
 WiFi.mode(WIFI_STA);WiFi.setHostname("robertao-braco-direito");WiFi.setAutoReconnect(true);WiFi.begin(ROBERTAO_WIFI_SSID,ROBERTAO_WIFI_SENHA);armWifiTry=millis();
 ArduinoOTA.setHostname("robertao-braco-direito");ArduinoOTA.setPassword(ROBERTAO_OTA_SENHA);
 ArduinoOTA.onStart([]{armOta=true;armReason="ota";});ArduinoOTA.onError([](ota_error_t){armOta=false;armReason="falha_ota";});
 Serial.println(ARM_FIRMWARE);Serial.println("MANUTENCAO: sem PCA/PWM; controle completo pelo painel. Serial s=status, x=pausa, z=FULL-OFF.");
}
void cicloBraco(){
 const uint32_t now=millis();
 const unsigned disconnect=armDisconnectReason.exchange(0);
 if(disconnect)armTrace("wifi_desassociado",int(disconnect)-1);
 const bool wifi=WiFi.status()==WL_CONNECTED;
 if(wifi!=armWifiSeen){
  armTrace(wifi?"wifi_conectado":"wifi_desconectado");
  armWifiSeen=wifi;
 }
 armTick(now);
 if(WiFi.status()==WL_CONNECTED){if(!armHttpReady){armHttp.begin();armHttpReady=true;}if(!armOtaReady){ArduinoOTA.begin();armOtaReady=true;Serial.print("IP: ");Serial.println(WiFi.localIP());}if(!armArmed||armOta)ArduinoOTA.handle();}
 else {if(armHttpReady){armHttp.stop();armHttpReady=false;}if(armOtaReady){ArduinoOTA.end();armOtaReady=false;armOta=false;}if(uint32_t(now-armWifiTry)>=15000){armWifiTry=now;WiFi.reconnect();}}
 if(armOta)return;
 if(armHttpReady)armHttp.handleClient();
 for(int i=0;i<16&&Serial.available();++i){char c=Serial.read();if(c=='s')Serial.println(armStatus(true));else if(c=='x')armPause("parada_serial");else if(c=='z')armDisable();else if(c!='\r'&&c!='\n'&&c!=' ')Serial.println("Movimentos seriais antigos bloqueados nesta bancada; usar painel e controle completo.");}
 yield();
}

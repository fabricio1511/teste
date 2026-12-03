#pragma once
// Contrato padrao: seis saidas coordenadas; sem biblioteca de movimentos na ESP32.
void bloquearOE();void liberarOE();void zerarEstadoEixos();void desabilitarSaidas();
bool verificarPCAParaComando();void travarPorFalhaPCA();bool escreverAngulo(Eixo&,int);
String jsonEstado();bool autorizarAlteracao();
void cuidarBancada(uint32_t agora);
constexpr char TRONCO_FIRMWARE[]="V6.7-DIAGNOSTICO-TRONCO-2026-11-26";
constexpr int janelaMin(int low,int center,int amp){return center-amp<low?low:center-amp;}
constexpr int janelaMax(int high,int center,int amp){return center+amp>high?high:center+amp;}
static_assert(janelaMin(120,180,60)==120&&janelaMax(180,180,60)==180,"Ombro dentro da calibracao");
static_assert(janelaMin(105,129,24)==105&&janelaMax(150,129,24)==150,"Inclinacao assimetrica");
static_assert(janelaMin(0,95,95)==0&&janelaMax(180,95,95)==180,"Rotacao respeita limites completos");
int BANC_MIN[6]={120,120,90,90,105,0},BANC_MAX[6]={180,180,180,180,150,180};
int BANC_CENTER[6]={180,180,180,180,129,95},BANC_INITIAL[6]={180,180,180,180,129,95};
bool segContato=true,segWifi=true,segPrazo=true;
uint32_t normalLast[6]={0},normalResto[6]={0};
uint32_t BANC_AMPLITUDE[6]={2,2,2,2,2,2};
bool dentroBancada(int id,int angulo){return id>=0&&id<6&&angulo>=BANC_MIN[id]&&angulo<=BANC_MAX[id]&&angulo>=0&&angulo<=180;}
uint32_t bancBoot=esp_random(),bancSessao=0,bancComando=0,bancInicio=0,bancContato=0,bancUltimo=0,bancFracao=0,bancDuracao=60000,bancVelocidade=1;
int bancEixo=-1;bool bancAtiva=false,bancPausada=false;uint8_t bancCanaisOff=0;
const char* bancMotivo="manutencao";

uint8_t fullOffTronco(){
 if(!pcaInicializada||!pcaOnline)return 0;
 Wire.beginTransmission(PCA_ENDERECO);Wire.write(uint8_t(0xFD));Wire.write(uint8_t(0x10));
 const bool escrito=Wire.endTransmission()==0;uint8_t count=0;
 for(uint8_t ch=0;ch<16;++ch){
  Wire.beginTransmission(PCA_ENDERECO);Wire.write(uint8_t(0x09+4*ch));
  if(Wire.endTransmission(false)!=0)continue;
  if(Wire.requestFrom(PCA_ENDERECO,uint8_t(1))==1 && (Wire.read()&0x10) && escrito)++count;
 }
 return count;
}
void pausarBancada(const char* motivo){
 if(!armado)return;
 for(auto &e:eixos)if(e.atual>=0)e.destino=e.atual;
 bancAtiva=false;bancPausada=true;bancFracao=0;bancMotivo=motivo;
}
bool iniciarPcaBancada(){
 if(!armado)bloquearOE();
 if(falhaPCATravada)return false;
 if(pcaInicializada)return verificarPCAParaComando();
 if(!Wire.begin(I2C_SDA,I2C_SCL))return false;
 Wire.setClock(100000);Wire.setTimeOut(15);pcaInicializada=true;pcaOnline=true;
 if(fullOffTronco()!=16||!pca.begin()){travarPorFalhaPCA();return false;}
 pca.setOscillatorFrequency(PCA_OSCILADOR_HZ);pca.setPWMFreq(PWM_FREQUENCIA_HZ);
 prescalePCAConfigurado=pca.readPrescale();bancCanaisOff=fullOffTronco();
 if(bancCanaisOff!=16){travarPorFalhaPCA();return false;}
 return verificarPCAParaComando();
}
bool numeroBancada(const String &s,uint32_t &out){
 if(!s.length()||s.length()>10)return false;uint64_t n=0;
 for(size_t i=0;i<s.length();++i){if(s[i]<'0'||s[i]>'9')return false;n=n*10+(s[i]-'0');if(n>UINT32_MAX)return false;}
 out=uint32_t(n);return true;
}
void erroBancada(int codigo,const char* mensagem){http.send(codigo,"application/json",String("{\"erro\":\"")+mensagem+"\"}");}
void respostaBancada(){http.sendHeader("Cache-Control","no-store");http.send(200,"application/json",jsonEstado());}
void receberBancada(){
 if(!autorizarAlteracao())return;cuidarBancada(millis());
 uint32_t boot,seq,sessao,speed=1,dur=60;String acao=http.arg("acao");
 if(!numeroBancada(http.arg("boot_id"),boot)||boot!=bancBoot||!numeroBancada(http.arg("comando_id"),seq)||seq<=bancComando||!numeroBancada(http.arg("sessao_pwm"),sessao)||sessao!=bancSessao||otaEmAndamento||bloqueadoOTA){erroBancada(409,"boot_sessao_sequencia_ou_ota");return;}
 if(acao=="seguranca"){
  String c=http.arg("seg_contato"),w=http.arg("seg_wifi"),p=http.arg("seg_prazo");
  if((c!="0"&&c!="1")||(w!="0"&&w!="1")||(p!="0"&&p!="1")){erroBancada(422,"seguranca_invalida");return;}
  segContato=c=="1";segWifi=w=="1";segPrazo=p=="1";bancComando=seq;respostaBancada();return;
 }
 if(acao=="desabilitar_pwm"){bancComando=seq;desabilitarSaidas();bancMotivo="cancelamento_manual";if(bancCanaisOff!=16){erroBancada(503,"pca_off_nao_confirmado_oe_bloqueado");return;}respostaBancada();return;}
 if(acao=="parar"){bancComando=seq;pausarBancada("parada_manual");respostaBancada();return;}
 if(!numeroBancada(http.arg("velocidade"),speed)||speed>180){erroBancada(422,"velocidade_invalida");return;}
 if(acao=="habilitar"){
  if(http.arg("confirmacao")!="TRONCO_COMPLETO_CONFERIDO"||!numeroBancada(http.arg("duracao_s"),dur)||(dur!=15&&dur!=30&&dur!=60&&dur!=120&&dur!=300)||(armado&&!bancPausada)){erroBancada(409,"conferencia_ou_sessao");return;}
  int lo[6],hi[6],center[6],initial[6];
  for(int i=0;i<6;++i){uint32_t a,b,c,d;
   if(!numeroBancada(http.arg("lo_"+String(i)),a)||!numeroBancada(http.arg("hi_"+String(i)),b)||!numeroBancada(http.arg("ce_"+String(i)),c)||!numeroBancada(http.arg("in_"+String(i)),d)||b>180||a>b||c<a||c>b||d<a||d>b||(armado&&(eixos[i].atual<int(a)||eixos[i].atual>int(b)))){erroBancada(422,"calibracao_invalida");return;}
   lo[i]=a;hi[i]=b;center[i]=c;initial[i]=d;
  }
  const bool resume=armado;
  if(!iniciarPcaBancada()){erroBancada(503,"pca_ausente_ou_travada");return;}
  if(!resume){bloquearOE();bancCanaisOff=fullOffTronco();zerarEstadoEixos();if(bancCanaisOff!=16){erroBancada(503,"falha_habilitacao");return;}}
  for(int i=0;i<6;++i){BANC_MIN[i]=lo[i];BANC_MAX[i]=hi[i];BANC_CENTER[i]=center[i];BANC_INITIAL[i]=initial[i];
   if(!resume){if(!escreverAngulo(eixos[i],initial[i])){desabilitarSaidas();erroBancada(503,"falha_habilitacao");return;}eixos[i].atual=initial[i];}
   eixos[i].destino=eixos[i].atual;normalLast[i]=millis();normalResto[i]=0;
  }
  if(!verificarPCAParaComando()){erroBancada(503,"falha_pca");return;}
  armado=true;bancEixo=-1;liberarOE();++bancSessao;bancInicio=bancContato=millis();bancDuracao=dur*1000;bancVelocidade=speed;bancAtiva=true;bancPausada=false;bancMotivo="nenhum";bancComando=seq;respostaBancada();return;
 }
 if((acao!="alvos"&&acao!="contato")||!armado||!bancAtiva){erroBancada(409,"controle_inativo");return;}
 int targets[6];bool present[6];
 for(int i=0;i<6;++i){uint32_t v;present[i]=http.hasArg("t_"+String(i));if(present[i]&&(acao=="contato"||!numeroBancada(http.arg("t_"+String(i)),v)||!dentroBancada(i,int(v)))){erroBancada(422,"alvo_invalido");return;}targets[i]=present[i]?int(v):eixos[i].destino;}
 if(!verificarPCAParaComando()){erroBancada(503,"falha_pca");return;}
 bancComando=seq;bancContato=millis();bancVelocidade=speed;for(int i=0;i<6;++i)if(present[i])eixos[i].destino=targets[i];respostaBancada();
}
void cuidarBancada(uint32_t agora){
 if(!bancAtiva||!armado)return;
 if(falhaPCATravada||!pcaOnline){pausarBancada("falha_pca");return;}
 if(segWifi&&WiFi.status()!=WL_CONNECTED){pausarBancada("perda_wifi");return;}
 if(segContato&&uint32_t(agora-bancContato)>=1000){pausarBancada("perda_contato");return;}
 if(segPrazo&&uint32_t(agora-bancInicio)>=bancDuracao){pausarBancada("prazo_sessao");return;}
 for(int i=0;i<6;++i){Eixo &e=eixos[i];uint64_t credit=uint64_t(uint32_t(agora-normalLast[i]))*bancVelocidade+normalResto[i];normalLast[i]=agora;normalResto[i]=credit%1000;int step=bancVelocidade==0?abs(e.destino-e.atual):min(int(credit/1000),abs(e.destino-e.atual));if(step){int v=e.atual+(e.destino>e.atual?step:-step);if(!dentroBancada(i,v)||!escreverAngulo(e,v)){travarPorFalhaPCA();return;}e.atual=v;}yield();}
}
struct EventoTronco {
 uint32_t ms;
 uint32_t semContatoMs;
 const char* motivo;
 bool wifi;
 bool ativo;
 bool falhaPca;
};

constexpr uint8_t LOG_TRONCO_MAX = 16;
EventoTronco logTronco[LOG_TRONCO_MAX];
uint8_t logTroncoProximo=0, logTroncoQuantidade=0;

void observarDiagnosticoTronco(){
 const uint32_t agora=millis();
 const EventoTronco atual={agora,bancSessao?uint32_t(agora-bancContato):0,bancMotivo,
  WiFi.status()==WL_CONNECTED,bancAtiva,falhaPCATravada};
 if(logTroncoQuantidade){
  const auto &anterior=logTronco[(logTroncoProximo+LOG_TRONCO_MAX-1)%LOG_TRONCO_MAX];
  if(strcmp(anterior.motivo,atual.motivo)==0 && anterior.wifi==atual.wifi &&
    anterior.ativo==atual.ativo && anterior.falhaPca==atual.falhaPca)return;
 }
 logTronco[logTroncoProximo]=atual;
 logTroncoProximo=(logTroncoProximo+1)%LOG_TRONCO_MAX;
 if(logTroncoQuantidade<LOG_TRONCO_MAX)++logTroncoQuantidade;
}

void statusDiagnosticoTronco(String &s){
 observarDiagnosticoTronco();
 s+=String(",\"diagnostico_api\":1,\"reset_reason\":")+int(esp_reset_reason())+",\"uptime_ms\":"+millis();
 if(WiFi.status()==WL_CONNECTED)s+=String(",\"rssi_dbm\":")+WiFi.RSSI();
 s+=",\"eventos\":[";
 for(uint8_t i=0;i<logTroncoQuantidade;++i){
  const auto &e=logTronco[(logTroncoProximo+LOG_TRONCO_MAX-logTroncoQuantidade+i)%LOG_TRONCO_MAX];
  if(i)s+=",";
  s+=String("{\"ms\":")+e.ms+",\"sem_contato_ms\":"+e.semContatoMs+",\"motivo\":\""+e.motivo+
   "\",\"wifi\":"+(e.wifi?"true":"false")+",\"ativo\":"+(e.ativo?"true":"false")+
   ",\"falha_pca\":"+(e.falhaPca?"true":"false")+"}";
 }
 s+="]";
}

void statusBancada(String &s){
 s+=String(",\"firmware\":\"")+TRONCO_FIRMWARE+"\",\"mac\":\""+WiFi.macAddress()+"\",\"bancada_api\":4,\"boot_id\":"+bancBoot+",\"sessao_pwm\":"+bancSessao+",\"sessao\":"+bancSessao+",\"ultimo_comando\":"+bancComando+",\"eixo_ativo\":"+bancEixo+",\"ativa\":"+(bancAtiva?"true":"false")+",\"pausada\":"+(bancPausada?"true":"false")+",\"motivo\":\""+bancMotivo+"\",\"pwm_off_confirmados\":"+bancCanaisOff+",\"velocidade\":"+bancVelocidade+",\"watchdog_ms\":1000,\"prazo_ms\":"+bancDuracao+",\"somente_bancada\":false,\"modo_padrao\":true,\"limites_configuraveis_api\":1";
 s+=String(",\"seguranca\":{\"api\":1,\"contato\":")+(segContato?"true":"false")+",\"wifi\":"+(segWifi?"true":"false")+",\"prazo\":"+(segPrazo?"true":"false")+"}";
 statusDiagnosticoTronco(s);
 const esp_partition_t *part=esp_ota_get_running_partition(),*next=esp_ota_get_next_update_partition(nullptr);
 if(part&&next)s+=String(",\"slot\":\"")+part->label+"\",\"slot_offset\":"+part->address+",\"slot_bytes\":"+part->size+",\"ota_bytes\":"+next->size;
}

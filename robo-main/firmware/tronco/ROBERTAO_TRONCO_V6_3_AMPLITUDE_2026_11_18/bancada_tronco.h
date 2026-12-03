#pragma once
// Contrato de bancada: uma unica saida ativa; sem biblioteca de movimentos na ESP32.
void bloquearOE();void liberarOE();void zerarEstadoEixos();void desabilitarSaidas();
bool verificarPCAParaComando();void travarPorFalhaPCA();bool escreverAngulo(Eixo&,int);
String jsonEstado();bool autorizarAlteracao();
void cuidarBancada(uint32_t agora);
constexpr char TRONCO_FIRMWARE[]="V6.3-AMPLITUDE-TRONCO-2026-11-18";
constexpr int janelaMin(int low,int center,int amp){return center-amp<low?low:center-amp;}
constexpr int janelaMax(int high,int center,int amp){return center+amp>high?high:center+amp;}
static_assert(janelaMin(120,180,60)==120&&janelaMax(180,180,60)==180,"Ombro dentro da calibracao");
static_assert(janelaMin(105,129,24)==105&&janelaMax(150,129,24)==150,"Inclinacao assimetrica");
static_assert(janelaMin(0,95,95)==0&&janelaMax(180,95,95)==180,"Rotacao respeita limites completos");
int BANC_MIN[6]={178,178,178,178,127,93},BANC_MAX[6]={180,180,180,180,131,97};
uint32_t BANC_AMPLITUDE[6]={2,2,2,2,2,2};
bool dentroBancada(int id,int angulo){return id>=0&&id<6&&angulo>=BANC_MIN[id]&&angulo<=BANC_MAX[id]&&angulo>=eixos[id].minimo&&angulo<=eixos[id].maximo;}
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
 bloquearOE();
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
 if(!autorizarAlteracao())return;
 cuidarBancada(millis());
 uint32_t boot,seq,sessao,id=0,angle=0,speed=1,dur=60,amp=2;
 const String acao=http.arg("acao");
 if(!numeroBancada(http.arg("boot_id"),boot)||boot!=bancBoot||!numeroBancada(http.arg("comando_id"),seq)||seq<=bancComando||!numeroBancada(http.arg("sessao_pwm"),sessao)||sessao!=bancSessao||otaEmAndamento||bloqueadoOTA){erroBancada(409,"boot_sessao_sequencia_ou_ota");return;}
 if(acao=="desabilitar_pwm"){
  bancComando=seq;desabilitarSaidas();bancMotivo="cancelamento_manual";
  if(bancCanaisOff!=16){erroBancada(503,"pca_off_nao_confirmado_oe_bloqueado");return;}
  respostaBancada();return;
 }
 if(acao=="parar"){bancComando=seq;pausarBancada("parada_manual");respostaBancada();return;}
 if(acao!="habilitar"&&http.hasArg("amplitude_graus")){erroBancada(422,"amplitude_somente_na_liberacao");return;}
 if(acao!="habilitar"&&acao!="alvos"&&acao!="contato"){erroBancada(400,"acao_invalida");return;}
 if(!numeroBancada(http.arg("eixo"),id)||id>=6||!numeroBancada(http.arg("velocidade"),speed)||speed<1||speed>5){erroBancada(422,"eixo_ou_velocidade");return;}
 if(acao=="habilitar"){
  const Eixo &cal=eixos[id];const uint32_t maxAmp=max(cal.neutro-cal.minimo,cal.maximo-cal.neutro);
  if((http.hasArg("amplitude_graus")&&!numeroBancada(http.arg("amplitude_graus"),amp))||amp<1||amp>maxAmp){erroBancada(422,"amplitude_fora_dos_limites_calibrados");return;}
  const int novoMin=janelaMin(cal.minimo,cal.neutro,amp),novoMax=janelaMax(cal.maximo,cal.neutro,amp);
  if(http.arg("confirmacao")!="TRONCO_UM_EIXO_CONFERIDO"||!numeroBancada(http.arg("duracao_s"),dur)||(dur!=15&&dur!=30&&dur!=60)){erroBancada(409,"conferencia_ou_prazo");return;}
  if(armado){
   if(!bancPausada||bancEixo!=int(id)||eixos[id].atual<novoMin||eixos[id].atual>novoMax){erroBancada(409,"encerre_antes_de_trocar_eixo");return;}
   if(!verificarPCAParaComando()){erroBancada(503,"falha_pca");return;}
   BANC_MIN[id]=novoMin;BANC_MAX[id]=novoMax;BANC_AMPLITUDE[id]=amp;
  }else{
   if(!iniciarPcaBancada()){erroBancada(503,"pca_ausente_ou_travada");return;}
   bloquearOE();bancCanaisOff=fullOffTronco();zerarEstadoEixos();
   bancEixo=int(id);BANC_MIN[id]=novoMin;BANC_MAX[id]=novoMax;BANC_AMPLITUDE[id]=amp;
   if(bancCanaisOff!=16||!dentroBancada(id,eixos[id].neutro)||!escreverAngulo(eixos[id],eixos[id].neutro)){desabilitarSaidas();erroBancada(503,"falha_habilitacao");return;}
   eixos[id].atual=eixos[id].destino=eixos[id].neutro;
   if(!verificarPCAParaComando()){erroBancada(503,"falha_pca");return;}
   armado=true;bancEixo=int(id);liberarOE();
  }
  ++bancSessao;bancInicio=bancContato=bancUltimo=millis();bancFracao=0;bancDuracao=dur*1000;bancVelocidade=speed;bancAtiva=true;bancPausada=false;bancMotivo="nenhum";bancComando=seq;respostaBancada();return;
 }
 if(!armado||!bancAtiva||bancEixo!=int(id)){erroBancada(409,"eixo_nao_liberado");return;}
 for(int i=0;i<6;++i)if(http.hasArg("t_"+String(i))&&(acao=="contato"||i!=int(id))){erroBancada(422,"somente_o_eixo_liberado");return;}
 if(acao=="alvos"&&(!numeroBancada(http.arg("t_"+String(id)),angle)||!dentroBancada(id,angle)||angle<uint32_t(eixos[id].minimo)||angle>uint32_t(eixos[id].maximo))){erroBancada(422,"fora_da_faixa_de_bancada");return;}
 if(!verificarPCAParaComando()){erroBancada(503,"falha_pca");return;}
 bancComando=seq;bancContato=millis();bancVelocidade=speed;
 if(acao=="alvos")eixos[id].destino=angle;
 respostaBancada();
}
void cuidarBancada(uint32_t agora){
 if(!bancAtiva||!armado)return;
 if(falhaPCATravada||!pcaOnline){pausarBancada("falha_pca");return;}
 if(WiFi.status()!=WL_CONNECTED){pausarBancada("perda_wifi");return;}
 if(uint32_t(agora-bancContato)>=1000){pausarBancada("perda_contato");return;}
 if(uint32_t(agora-bancInicio)>=bancDuracao){pausarBancada("prazo_sessao");return;}
 Eixo &e=eixos[bancEixo];
 const uint64_t credit=uint64_t(uint32_t(agora-bancUltimo))*bancVelocidade+bancFracao;
 bancUltimo=agora;bancFracao=credit%1000;const int passos=min(int(credit/1000),abs(e.destino-e.atual));
 if(passos){const int novo=e.atual+(e.destino>e.atual?passos:-passos);if(!dentroBancada(bancEixo,novo)||!escreverAngulo(e,novo)){travarPorFalhaPCA();return;}e.atual=novo;}
}
void statusBancada(String &s){
 s+=String(",\"firmware\":\"")+TRONCO_FIRMWARE+"\",\"mac\":\""+WiFi.macAddress()+"\",\"bancada_api\":2,\"boot_id\":"+bancBoot+",\"sessao_pwm\":"+bancSessao+",\"sessao\":"+bancSessao+",\"ultimo_comando\":"+bancComando+",\"eixo_ativo\":"+bancEixo+",\"ativa\":"+(bancAtiva?"true":"false")+",\"pausada\":"+(bancPausada?"true":"false")+",\"motivo\":\""+bancMotivo+"\",\"pwm_off_confirmados\":"+bancCanaisOff+",\"velocidade\":"+bancVelocidade+",\"watchdog_ms\":1000,\"prazo_ms\":"+bancDuracao+",\"somente_bancada\":true";
 const esp_partition_t *part=esp_ota_get_running_partition(),*next=esp_ota_get_next_update_partition(nullptr);
 if(part&&next)s+=String(",\"slot\":\"")+part->label+"\",\"slot_offset\":"+part->address+",\"slot_bytes\":"+part->size+",\"ota_bytes\":"+next->size;
}

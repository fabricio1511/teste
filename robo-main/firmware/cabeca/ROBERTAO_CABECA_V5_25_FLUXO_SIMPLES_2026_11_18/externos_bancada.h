#pragma once
constexpr uint8_t CANAL_MANDIBULA_PCA=13;
static_assert(CANAL_MANDIBULA_PCA==13,"Canal autorizado");
bool sinalManualAtivo(int i){return i==MANDIBULA?mandibulaPcaAtiva:externos[i].driver->attached();}
void escreverManual(int i,int angulo){
  const int seguro=constrain(angulo,externos[i].minimo,externos[i].maximo);
  if(i==MANDIBULA)pwm.writeMicroseconds(CANAL_MANDIBULA_PCA,anguloParaMicros(seguro));
  else externos[i].driver->write(seguro);
}
// Acesso manual isolado. Nunca chamado pela habilitacao PCA ou expressoes.
int indiceExternoManual(const String &eixo){
  if(eixo=="mandibula")return MANDIBULA;
  if(eixo=="pescoco_h")return CABECA_HORIZONTAL;
  return -1;
}
const char* nomeExternoManual(int i){return i==MANDIBULA?"mandibula":(i==CABECA_HORIZONTAL?"pescoco_h":"nenhum");}
int minimoManualExterno(int i){return i==MANDIBULA?MANDIBULA_MIN_GRAUS:int(CABECA_H_MIN_GRAUS);}
int maximoManualExterno(int i){return i==MANDIBULA?MANDIBULA_MAX_GRAUS:int(CABECA_H_MAX_GRAUS);}
int inicialManualExterno(int i){return i==MANDIBULA?ANGULO_ABERTA:CABECA_H_NEUTRO;}
static_assert(ANGULO_METADE>=MANDIBULA_MIN_GRAUS && ANGULO_METADE<=MANDIBULA_MAX_GRAUS,"Protecao dentro da calibracao");
bool iniciarProtecaoMandibula(const char* motivo){
  if(unificadoAtivo || unificadoPausado)return pausarUnificado(motivo);
  if(externoManualIndice!=MANDIBULA || !mandibulaPcaAtiva)return false;
  if(mandibulaProtecaoAtiva)return true;
  pararOutrosUnificados();
  mandibulaProtecaoAtiva=true;mandibulaProtecaoMotivo=motivo;
  externos[MANDIBULA].alvo=externos[MANDIBULA].atual;
  externoManualIntervaloMs=max(uint32_t(200),externoManualIntervaloMs);
  manualBancadaAtiva=true;sliderPcaAtivo=false;
  desarmarTrackingOlhos("mandibula_protecao");
  registrarEventoBancada("mandibula_protecao",-1,ANGULO_METADE,pwmUltimoComando);
  return true; // manter attach/PWM; nunca enviar angulo absoluto abrupto
}
void adicionarStatusExternos(String &json){
  json+=String(",\"externos_manual_api\":3,\"externo_manual\":\"")+nomeExternoManual(externoManualIndice)+"\",\"externos\":{";
  for(int n=0;n<2;++n){
    const int i=n==0?int(MANDIBULA):int(CABECA_HORIZONTAL);const ServoExterno &s=externos[i];
    if(n)json+=",";
    json+=String("\"")+nomeExternoManual(i)+"\":{\"gpio\":"+(i==MANDIBULA?-1:int(s.gpio))+",\"canal_pca\":"+(i==MANDIBULA?13:-1)+",\"min\":"+minimoManualExterno(i)+
      ",\"max\":"+maximoManualExterno(i)+",\"inicial\":"+inicialManualExterno(i)+
      ",\"ativo\":"+(externoManualIndice==i&&sinalManualAtivo(i)?"true":"false")+
      ",\"atual_comandado\":"+s.atual+",\"alvo\":"+s.alvo+"}";
  }
  json+="},\"mandibula_protecao\":{\"ativa\":";
  json+=(mandibulaProtecaoAtiva?"true":"false");
  json+=String(",\"angulo\":")+ANGULO_METADE+",\"motivo\":\""+mandibulaProtecaoMotivo+"\",\"pwm_mantido\":"+(mandibulaProtecaoAtiva&&mandibulaPcaAtiva?"true":"false")+"}";
}
void cuidarExternoManual(uint32_t agora){
  if(unificadoAtivo || unificadoPausado)return;
  if(externoManualIndice<0 || !atuadoresHabilitados)return;
  if(!mandibulaProtecaoAtiva && uint32_t(agora-externoManualContato)>=1000){
    registrarEventoBancada("externo_sem_contato");
    if(!iniciarProtecaoMandibula("perda_contato")){desabilitarPwmCabeca();return;}
  }
  if(uint32_t(agora-externoManualPasso)<externoManualIntervaloMs)return;
  externoManualPasso=agora;
  ServoExterno &s=externos[externoManualIndice];
  if(s.atual!=s.alvo){s.atual=constrain(externoManualIntervaloMs==0?s.alvo:proximoPassoSlider(s.atual,s.alvo),s.minimo,s.maximo);escreverManual(externoManualIndice,s.atual);}
}
void receberExternoManual(){
  if(!autorizarTrackingHttp())return;
  cuidarSessaoPwm(millis());cuidarExternoManual(millis());
  const String acao=servidorControle.arg("acao");
  const int indice=indiceExternoManual(servidorControle.arg("eixo"));
  uint32_t boot=0,seq=0,sessao=0,angulo=0,velocidade=5,duracao=60;
  if(indice<0 || !trackingInteiro(servidorControle.arg("boot_id"),boot) || boot!=pwmBootId ||
     !trackingInteiro(servidorControle.arg("comando_id"),seq) || seq<=pwmUltimoComando ||
     !trackingInteiro(servidorControle.arg("sessao_pwm"),sessao) || sessao!=pwmSessao){
    servidorControle.send(409,"application/json","{\"erro\":\"externo_identidade_invalida\"}");return;
  }
  if(acao=="desabilitar" && servidorControle.arg("confirmacao")=="EXTERNO_MANUAL_UM_EIXO" && externoManualIndice==indice){
    pwmUltimoComando=seq;
    if(!iniciarProtecaoMandibula("parada_manual"))desabilitarPwmCabeca();
    responderServosPwmStatus();return;
  }
  if(acao=="liberar_pwm" && indice==MANDIBULA && externoManualIndice==indice &&
     servidorControle.arg("confirmacao")=="POTENCIA_EXTERNA_DESLIGADA" && servidorControle.arg("potencia_desligada")=="1"){
    pwmUltimoComando=seq;mandibulaLiberacaoConferida=true;
    liberarBarramentoPca();atuadoresHabilitados=false;mandibulaPcaAtiva=false;entrarManutencao("potencia_desligada");mandibulaLiberacaoConferida=false;
    responderServosPwmStatus();return;
  }
  if(!trackingInteiro(servidorControle.arg("angulo"),angulo) || angulo>180 ||
     !trackingInteiro(servidorControle.arg("velocidade"),velocidade) || velocidade>180 || otaEmAndamento || trackingArmado){
    servidorControle.send(409,"application/json","{\"erro\":\"externo_alvo_ou_velocidade_invalida\"}");return;
  }
  ServoExterno &s=externos[indice];
  if(acao=="retomar"){
    if(indice!=MANDIBULA || !mandibulaProtecaoAtiva || !mandibulaPcaAtiva ||
       s.atual!=ANGULO_METADE || s.alvo!=ANGULO_METADE || angulo!=uint32_t(ANGULO_METADE) ||
       servidorControle.arg("confirmacao")!="EXTERNO_INICIAL_CONFERIDO" ||
       !trackingInteiro(servidorControle.arg("duracao_s"),duracao) ||
       !(duracao==15 || duracao==30 || duracao==60 || duracao==120 || duracao==300)){
      servidorControle.send(409,"application/json","{\"erro\":\"retomada_requer_protecao_concluida_e_conferencia\"}");return;
    }
    pwmUltimoComando=seq;mandibulaProtecaoAtiva=false;mandibulaProtecaoMotivo="nenhum";
    pwmInicioSessao=millis();pwmDuracaoSessaoMs=duracao*1000;++pwmSessao;
    externoManualContato=millis();externoManualPasso=externoManualContato;
    externoManualIntervaloMs=intervaloVelocidadeSlider(velocidade);
    registrarEventoBancada("mandibula_retomada",-1,ANGULO_METADE,seq);
    responderServosPwmStatus();return; // sem detach, attach ou salto ao angulo aberto
  }
  if(acao=="habilitar"){
    if(servidorControle.arg("confirmacao")!="EXTERNO_INICIAL_CONFERIDO" || atuadoresHabilitados || pcaInicializada || pcaRiscoResidual ||
       angulo!=uint32_t(inicialManualExterno(indice)) || !trackingInteiro(servidorControle.arg("duracao_s"),duracao) ||
       !(duracao==15 || duracao==30 || duracao==60 || duracao==120 || duracao==300)){
      servidorControle.send(409,"application/json","{\"erro\":\"externo_inicializacao_bloqueada\"}");return;
    }
    pwmUltimoComando=seq;
    if(indice==MANDIBULA){
      if(!Wire.begin(I2C_SDA,I2C_SCL)){servidorControle.send(409,"application/json","{\"erro\":\"pca_ausente\"}");return;}
      Wire.setTimeOut(10);barramentoPcaAtivo=true;
      if(aplicarFullOffPca()!=16 || !pwm.begin()){liberarBarramentoPca();servidorControle.send(409,"application/json","{\"erro\":\"pca_nao_confirmada\"}");return;}
      pwm.setOscillatorFrequency(OSCILADOR_PCA_HZ);pwm.setPWMFreq(FREQUENCIA_SERVO_HZ);delay(10);
      pcaInicializada=true;pcaRiscoResidual=true;mandibulaPcaAtiva=true;
    }else{
      s.driver->setPeriodHertz(50);s.driver->attach(s.gpio,PULSO_0_GRAUS_US,PULSO_180_GRAUS_US);
      if(!s.driver->attached()){pinMode(s.gpio,INPUT);servidorControle.send(409,"application/json","{\"erro\":\"attach_falhou\"}");return;}
    }
    escreverManual(indice,int(angulo));s.atual=int(angulo);s.alvo=s.atual;s.ativo=true;
    externoManualIndice=indice;atuadoresHabilitados=true;manualBancadaAtiva=true;manualIndice=-1;
    pwmInicioSessao=millis();pwmDuracaoSessaoMs=duracao*1000;++pwmSessao;
    externoManualContato=millis();externoManualPasso=externoManualContato;
    externoManualIntervaloMs=intervaloVelocidadeSlider(velocidade);
    registrarEventoBancada("externo_habilitado",-1,int(angulo),seq);
  }else if(acao=="alvo"){
    if(mandibulaProtecaoAtiva || servidorControle.arg("confirmacao")!="EXTERNO_MANUAL_UM_EIXO" || externoManualIndice!=indice ||
       !atuadoresHabilitados || !s.ativo || !sinalManualAtivo(indice) ||
       angulo<uint32_t(minimoManualExterno(indice)) || angulo>uint32_t(maximoManualExterno(indice)) ||
       uint32_t(millis()-externoManualContato)<100){
      servidorControle.send(409,"application/json","{\"erro\":\"externo_bloqueado_limites_ou_sessao\"}");return;
    }
    pwmUltimoComando=seq;s.alvo=int(angulo);externoManualContato=millis();externoManualIntervaloMs=intervaloVelocidadeSlider(velocidade);
  }else{servidorControle.send(409,"application/json","{\"erro\":\"externo_acao_invalida\"}");return;}
  responderServosPwmStatus();
}

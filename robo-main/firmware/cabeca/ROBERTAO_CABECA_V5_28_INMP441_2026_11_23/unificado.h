constexpr int UNI_COUNT=18,UNI_VERTICAL=17;
#pragma once
int uniMin[UNI_COUNT],uniMax[UNI_COUNT],uniInit[UNI_COUNT];
uint32_t uniResto[UNI_COUNT],uniLast[UNI_COUNT],uniContato=0,uniVelocidade=10;
uint8_t uniCursor=0,uniEscritasUltimoCiclo=0;
uint32_t uniCicloMaxUs=0,uniFechamentoEm=0;
bool uniRetornoPendente=false,uniChegouNaPose=false,uniRetorna[UNI_COUNT]={false};
int uniProximaPose[UNI_COUNT];
void cancelarFilaTemporaria(){uniRetornoPendente=false;uniChegouNaPose=false;for(int i=0;i<UNI_COUNT;++i)uniRetorna[i]=false;}
constexpr uint8_t UNI_MAX_ESCRITAS_CICLO=4;
constexpr uint32_t UNI_ORCAMENTO_US=5000;
constexpr uint32_t UNI_MIN_POSE_MS=20; // um periodo PWM, sem pausa de80ms ou viagem ao PC

constexpr uint32_t passosAcumulados(uint32_t ms,uint32_t velocidade,uint32_t fracao){return (uint64_t(ms)*velocidade+fracao)/1000;}
constexpr uint32_t totalEmUmSegundo(uint32_t intervalo,uint32_t velocidade){
  uint32_t total=0,resto=0;
  for(uint32_t ms=0;ms<1000;ms+=intervalo){total+=passosAcumulados(intervalo,velocidade,resto);resto=(uint64_t(intervalo)*velocidade+resto)%1000;}
  return total;
}
constexpr bool cicloEsgotado(uint32_t escritas,uint32_t us){return escritas>=UNI_MAX_ESCRITAS_CICLO || us>=UNI_ORCAMENTO_US;}
constexpr bool retornoPronto(bool chegou,bool marcado,uint32_t agora,uint32_t inicio){return chegou && marcado && uint32_t(agora-inicio)>=UNI_MIN_POSE_MS;}
static_assert(totalEmUmSegundo(20,180)==180,"Fracoes preservam velocidade180 com loop20ms");
static_assert(totalEmUmSegundo(5,10)==10,"Mesma velocidade geral em todo ciclo");
static_assert(!cicloEsgotado(3,4999) && cicloEsgotado(4,0) && cicloEsgotado(0,5000),"Limitar o trabalho antes de servir HTTP");
static_assert(!retornoPronto(true,true,19,0) && retornoPronto(true,true,20,0),"Um periodo PWM antes do retorno");
static_assert(!retornoPronto(false,true,100,0) && !retornoPronto(true,false,100,0),"Nao retornar antes de chegar");
static_assert(retornoPronto(true,true,10,UINT32_MAX-9),"Contador seguro com wrap millis");
const char* uniNome(int i){return i<15?nomeBancadaPca(i):(i==15?"mandibula":i==16?"pescoco_h":"pescoco_v");}
int uniAtual(int i){if(i==UNI_VERTICAL)return uniVerticalAtual;return i<15?posicaoAtual[i]:externos[i==15?MANDIBULA:CABECA_HORIZONTAL].atual;}
int uniAlvo(int i){if(i==UNI_VERTICAL)return uniVerticalAlvo;return i<15?posicaoAlvo[i]:externos[i==15?MANDIBULA:CABECA_HORIZONTAL].alvo;}
void uniSetAlvo(int i,int v){if(i==UNI_VERTICAL){uniVerticalAlvo=v;return;}if(i<15)posicaoAlvo[i]=v;else externos[i==15?MANDIBULA:CABECA_HORIZONTAL].alvo=v;}
void uniWrite(int i,int v){
  v=constrain(v,uniMin[i],uniMax[i]);
  if(i==UNI_VERTICAL){if(atuadoresHabilitados){pwm.writeMicroseconds(CANAL_CABECA_VERTICAL_PCA,anguloParaMicros(v));uniVerticalAtual=v;}return;}
  if(i<15){escreverCanalFacial(i,v);posicaoAtual[i]=v;}
  else{externos[i==15?MANDIBULA:CABECA_HORIZONTAL].atual=v;escreverManual(i==15?MANDIBULA:CABECA_HORIZONTAL,v);}
}
bool pausarUnificado(const char* motivo){
  if(!unificadoAtivo && !unificadoPausado)return false;
  cancelarFilaTemporaria();
  for(int i=0;i<UNI_COUNT;++i)uniSetAlvo(i,uniAtual(i));
  unificadoAtivo=false;unificadoPausado=true;
  mandibulaProtecaoAtiva=false;mandibulaProtecaoMotivo=motivo;
  manualBancadaAtiva=true;sliderPcaAtivo=false;
  desarmarTrackingOlhos("controle_pausado");
  return true; // Mantem PWM/ultima posicao; nenhum destino automatico.
}
void pararOutrosUnificados(){pausarUnificado("parada");}
void statusUnificado(String &json){
  json+=String(",\"unificado\":{\"api\":7,\"cancelamento_pwm_api\":1,\"ativo\":")+(unificadoAtivo?"true":"false")+String(",\"pausado\":")+(unificadoPausado?"true":"false")+",\"velocidade\":"+uniVelocidade+",\"retorno_automatico_mandibula\":false,\"posicoes\":{";
  for(int i=0;i<UNI_COUNT;++i){if(i)json+=",";json+=String("\"")+uniNome(i)+"\":"+uniAtual(i);}
  json+="},\"alvos\":{";
  for(int i=0;i<UNI_COUNT;++i){if(i)json+=",";json+=String("\"")+uniNome(i)+"\":"+uniAlvo(i);}
  json+=String("},\"fila_temporaria_api\":1,\"proxima_pose_pendente\":")+(uniRetornoPendente?"true":"false")+",\"max_escritas_ciclo\":"+UNI_MAX_ESCRITAS_CICLO+",\"escritas_ultimo_ciclo\":"+uniEscritasUltimoCiclo+",\"ciclo_max_us\":"+uniCicloMaxUs+",\"i2c_timeout_ms\":10,\"rssi_dbm\":"+WiFi.RSSI()+",\"mapa\":";
  json+="{\"testa_d\":{\"gpio\":25,\"canal_pca\":-1},\"testa_e\":{\"gpio\":33,\"canal_pca\":-1},\"pescoco_v\":{\"gpio\":-1,\"canal_pca\":10,\"calibrado\":true,\"habilitado\":true}}}";
  statusSeguranca(json);
}
void cuidarUnificado(uint32_t agora){
  if(!unificadoAtivo)return;
  atualizarSeguranca(agora);
  if(segContato && uint32_t(agora-uniContato)>=1000){iniciarProtecaoMandibula("perda_contato_unificado");return;}
  const uint32_t inicio=micros();uniEscritasUltimoCiclo=0;
  for(int visitados=0;visitados<UNI_COUNT;++visitados){
    const int i=uniCursor;uniCursor=(uniCursor+1)%UNI_COUNT;
    const uint32_t instante=millis();
    const uint32_t decorrido=uint32_t(instante-uniLast[i]);uniLast[i]=instante;
    const int atual=uniAtual(i),alvo=uniAlvo(i);
    if(atual==alvo){uniResto[i]=0;continue;}
    if(uniVelocidade==0){uniWrite(i,alvo);uniResto[i]=0;++uniEscritasUltimoCiclo;}
    else{
      const uint64_t credito=uint64_t(decorrido)*uniVelocidade+uniResto[i];
      const uint32_t passos=passosAcumulados(decorrido,uniVelocidade,uniResto[i]);uniResto[i]=credito%1000;
      if(passos){const int passo=min(int(passos),abs(alvo-atual));uniWrite(i,atual+(alvo>atual?passo:-passo));++uniEscritasUltimoCiclo;}
    }
    if(cicloEsgotado(uniEscritasUltimoCiclo,uint32_t(micros()-inicio)))break;
  }
  if(uniRetornoPendente){
    bool chegou=true;
    for(int i=0;i<UNI_COUNT;++i)if(uniRetorna[i] && uniAtual(i)!=uniAlvo(i))chegou=false;
    const uint32_t instante=millis();
    if(chegou && !uniChegouNaPose){uniChegouNaPose=true;uniFechamentoEm=instante;}
    if(retornoPronto(chegou,uniChegouNaPose,instante,uniFechamentoEm)){
      for(int i=0;i<UNI_COUNT;++i)if(uniRetorna[i]){uniSetAlvo(i,uniProximaPose[i]);uniResto[i]=0;uniLast[i]=instante;}
      cancelarFilaTemporaria(); // nao grava sequencias na flash
    }
  }
  uniCicloMaxUs=max(uniCicloMaxUs,uint32_t(micros()-inicio));
  yield();
}
void receberUnificado(){
  if(!autorizarTrackingHttp())return;
  cuidarSessaoPwm(millis());
  uint32_t boot=0,seq=0,sessao=0,dur=60,speed=10;
  String acao=servidorControle.arg("acao");
  if(!trackingInteiro(servidorControle.arg("boot_id"),boot)||boot!=pwmBootId||
     !trackingInteiro(servidorControle.arg("comando_id"),seq)||seq<=pwmUltimoComando||
     !trackingInteiro(servidorControle.arg("sessao_pwm"),sessao)||sessao!=pwmSessao||otaEmAndamento){
    servidorControle.send(409,"application/json","{\"erro\":\"sessao_invalida\"}");return;
  }
  if(acao=="seguranca"){
    uint32_t dur=0;
    const String c=servidorControle.arg("seg_contato"),w=servidorControle.arg("seg_wifi"),p=servidorControle.arg("seg_prazo");
    if((c!="0"&&c!="1") || (w!="0"&&w!="1") || (p!="0"&&p!="1") || !trackingInteiro(servidorControle.arg("excecao_s"),dur) || !(dur==0||dur==15||dur==30||dur==60||dur==UINT32_MAX)){
      servidorControle.send(409,"application/json","{\"erro\":\"excecao_invalida\"}");return;
    }
    pwmUltimoComando=seq;
    restaurarSeguranca();
    if(dur && (c=="0"||w=="0"||p=="0")){segContato=c=="1";segWifi=w=="1";segPrazo=p=="1";segInicio=millis();segSemPrazo=dur==UINT32_MAX;segDuracao=segSemPrazo?0:dur*1000;segExcecao=true;}
    responderServosPwmStatus();return;
  }
  if(acao=="desabilitar_pwm"){
    // Acao explicita do operador: cancelar sinais, sem enviar angulos.
    pwmUltimoComando=seq;cancelarFilaTemporaria();
    unificadoAtivo=false;unificadoPausado=false;
    mandibulaLiberacaoConferida=true; // nao converter cancelamento em pausa com PWM
    const bool pcaOff=desabilitarPwmCabeca(false); // nunca abrir I2C ausente
    mandibulaLiberacaoConferida=false;
    digitalWrite(GPIO_CABECA_HORIZONTAL,LOW);pinMode(GPIO_CABECA_HORIZONTAL,OUTPUT);
    registrarEventoBancada(pcaOff?"cancelar_sinais_ok":"cancelar_sinais_pca_nao_confirmada");
    if(!pcaOff){servidorControle.send(409,"application/json","{\"erro\":\"pca_off_nao_confirmado_gpio_sem_pwm\"}");return;}
    responderServosPwmStatus();return;
  }
  if(acao=="parar"){
    pwmUltimoComando=seq;if(!iniciarProtecaoMandibula("parada_manual"))desabilitarPwmCabeca();responderServosPwmStatus();return;
  }
  if(acao=="manutencao"&&servidorControle.arg("potencia_desligada")=="1"){
    pwmUltimoComando=seq;cancelarFilaTemporaria();unificadoAtivo=false;unificadoPausado=false;liberarBarramentoPca();atuadoresHabilitados=false;mandibulaPcaAtiva=false;entrarManutencao("potencia_desligada");responderServosPwmStatus();return;
  }
  if(!trackingInteiro(servidorControle.arg("velocidade"),speed)||speed>180){servidorControle.send(409,"application/json","{}");return;}
  if(acao=="habilitar"||acao=="retomar"){
    bool resume=acao=="retomar";
    if((resume&&!unificadoPausado)||(!resume&&atuadoresHabilitados)||
       servidorControle.arg("confirmacao")!="CABECA_COMPLETA_CONFERIDA"||
       !trackingInteiro(servidorControle.arg("duracao_s"),dur)||!(dur==15||dur==30||dur==60||dur==120||dur==300)){
      servidorControle.send(409,"application/json","{\"erro\":\"habilitacao_bloqueada\"}");return;
    }
    int lo[UNI_COUNT],hi[UNI_COUNT],init[UNI_COUNT];
    for(int i=0;i<UNI_COUNT;++i){
      uint32_t a,b,c;
      if(!trackingInteiro(servidorControle.arg("lo_"+String(i)),a)||!trackingInteiro(servidorControle.arg("hi_"+String(i)),b)||!trackingInteiro(servidorControle.arg("in_"+String(i)),c)||a>b||b>180||c<a||c>b||(resume&&(uniAtual(i)<int(a)||uniAtual(i)>int(b)))){servidorControle.send(409,"application/json","{\"erro\":\"calibracao_invalida\"}");return;}
      lo[i]=a;hi[i]=b;init[i]=c;
    }
    pwmUltimoComando=seq;cancelarFilaTemporaria();
    if(!resume){
      if(!Wire.begin(I2C_SDA,I2C_SCL)){servidorControle.send(409,"application/json","{}");return;}
      Wire.setTimeOut(10);barramentoPcaAtivo=true;
      if(aplicarFullOffPca()!=16||!pwm.begin()){liberarBarramentoPca();servidorControle.send(409,"application/json","{}");return;}
      pwm.setOscillatorFrequency(OSCILADOR_PCA_HZ);pwm.setPWMFreq(FREQUENCIA_SERVO_HZ);delay(10);
    }
    for(int i=0;i<UNI_COUNT;++i){uniMin[i]=lo[i];uniMax[i]=hi[i];uniInit[i]=init[i];uniResto[i]=0;uniLast[i]=millis();}
    externos[MANDIBULA].minimo=lo[15];externos[MANDIBULA].maximo=hi[15];
    externos[CABECA_HORIZONTAL].minimo=lo[16];externos[CABECA_HORIZONTAL].maximo=hi[16];
    atuadoresHabilitados=true;pcaInicializada=true;pcaRiscoResidual=true;mandibulaPcaAtiva=true;
    if((!resume && !inicializarTestaDireita(init[TESTA_DIR])) || (resume && !driverTestaDireita.attached())){
      if(resume)pausarUnificado("falha_testa25");else desabilitarPwmCabeca();
      servidorControle.send(409,"application/json","{\"erro\":\"testa25_sem_attach\"}");return;
    }
    if((!resume && !inicializarTestaEsquerda(init[TESTA_ESQ])) || (resume && !driverTestaEsquerda.attached())){
      if(resume)pausarUnificado("falha_testa33");else desabilitarPwmCabeca();
      servidorControle.send(409,"application/json","{\"erro\":\"testa33_sem_attach\"}");return;
    }
    if(!resume){driverCabecaHorizontal.setPeriodHertz(50);driverCabecaHorizontal.attach(GPIO_CABECA_HORIZONTAL,PULSO_0_GRAUS_US,PULSO_180_GRAUS_US);}
    if(!driverCabecaHorizontal.attached()){if(resume)iniciarProtecaoMandibula("falha_rotacao");else desabilitarPwmCabeca();servidorControle.send(409,"application/json","{}");return;}
    for(int i=0;i<UNI_COUNT;++i){int v=resume?uniAtual(i):init[i];if(!resume)uniWrite(i,v);uniSetAlvo(i,v);}
    externos[MANDIBULA].ativo=true;externos[CABECA_HORIZONTAL].ativo=true;externoManualIndice=MANDIBULA;
    manualBancadaAtiva=true;manualIndice=-1;sliderPcaAtivo=false;mandibulaProtecaoAtiva=false;mandibulaProtecaoMotivo="nenhum";
    pwmInicioSessao=millis();pwmDuracaoSessaoMs=dur*1000;++pwmSessao;uniContato=millis();uniVelocidade=speed;unificadoPausado=false;unificadoAtivo=true;
    responderServosPwmStatus();return;
  }
  if(!unificadoAtivo||mandibulaProtecaoAtiva||(acao!="alvos"&&acao!="contato")){
    servidorControle.send(409,"application/json","{\"erro\":\"controle_inativo\"}");return;
  }
  int valores[UNI_COUNT],retorno[UNI_COUNT];bool present[UNI_COUNT],temRetorno[UNI_COUNT];
  for(int i=0;i<UNI_COUNT;++i){present[i]=servidorControle.hasArg("t_"+String(i));uint32_t v=0;
    if(present[i]&&(!trackingInteiro(servidorControle.arg("t_"+String(i)),v)||int(v)<uniMin[i]||int(v)>uniMax[i])){servidorControle.send(409,"application/json","{\"erro\":\"alvo_invalido\"}");return;}
    if(acao=="contato" && present[i]){servidorControle.send(409,"application/json","{\"erro\":\"contato_sem_alvos\"}");return;}
    valores[i]=v;
    temRetorno[i]=servidorControle.hasArg("r_"+String(i));uint32_t proximo=0;
    if(temRetorno[i] && (acao!="alvos" || !present[i] || !trackingInteiro(servidorControle.arg("r_"+String(i)),proximo) || int(proximo)<uniMin[i] || int(proximo)>uniMax[i])){
      servidorControle.send(409,"application/json","{\"erro\":\"proxima_pose_invalida\"}");return;
    }
    retorno[i]=proximo;
  }
  pwmUltimoComando=seq;uniContato=millis();
  if(acao=="alvos"){
    cancelarFilaTemporaria();
    for(int i=0;i<UNI_COUNT;++i)if(temRetorno[i]){uniRetorna[i]=true;uniProximaPose[i]=retorno[i];uniRetornoPendente=true;}
  }
  if(uniVelocidade!=speed){
    uniVelocidade=speed;
    for(int i=0;i<UNI_COUNT;++i){uniResto[i]=0;uniLast[i]=millis();}
  }
  for(int i=0;i<UNI_COUNT;++i)if(present[i]){
    if(uniAlvo(i)!=valores[i]){uniLast[i]=millis();uniResto[i]=0;}
    uniSetAlvo(i,valores[i]);
  }
  responderServosPwmStatus();
}

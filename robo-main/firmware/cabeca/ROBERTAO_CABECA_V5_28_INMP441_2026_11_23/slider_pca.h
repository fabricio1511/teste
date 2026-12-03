#pragma once
constexpr uint32_t intervaloVelocidadeSlider(uint32_t velocidade){return velocidade==0?0:(1000+velocidade-1)/velocidade;}
static_assert(intervaloVelocidadeSlider(1)==1000,"Um grau por segundo");
static_assert(intervaloVelocidadeSlider(10)==100,"Dez graus por segundo");
static_assert(intervaloVelocidadeSlider(3)==334,"Arredondar sem exceder velocidade");
constexpr uint32_t SLIDER_WATCHDOG_MS=1000;
constexpr int16_t proximoPassoSlider(int16_t atual,int16_t alvo){
  return atual==alvo?atual:(atual<alvo?atual+1:atual-1);
}
constexpr bool sliderExpirado(uint32_t agora,uint32_t contato){
  return uint32_t(agora-contato)>=SLIDER_WATCHDOG_MS;
}
static_assert(proximoPassoSlider(5,150)==6,"Sem salto para destino distante");
static_assert(proximoPassoSlider(150,0)==149,"Retorno um grau");
static_assert(proximoPassoSlider(0,0)==0,"Sem ultrapassar destino");
static_assert(!sliderExpirado(999,0),"Contato recente");
static_assert(sliderExpirado(1000,0),"Corte no prazo");
static_assert(sliderExpirado(990,UINT32_MAX-9),"Watchdog com wrap millis");

constexpr bool alvoSliderValido(int a,int b,int alvo){
  return alvo >= (a<b?a:b) && alvo <= (a>b?a:b);
}
static_assert(alvoSliderValido(113,72,72),"Limites invertidos");
static_assert(alvoSliderValido(113,72,113),"Maximo incluso");
static_assert(!alvoSliderValido(113,72,116),"Alvo fora do codigo");
static_assert(alvoSliderValido(0,150,150),"Limite original preservado");

void cuidarSliderPca(uint32_t agora){
  if(!sliderPcaAtivo)return;
  if(!atuadoresHabilitados){sliderPcaAtivo=false;return;}
  if(sliderExpirado(agora,sliderUltimoContato)){
    registrarEventoBancada("slider_sem_contato");
    sliderPcaAtivo=false;
    desabilitarPwmCabeca();
    return;
  }
  if(uint32_t(agora-sliderUltimoPasso)<sliderIntervaloMs)return;
  sliderUltimoPasso=agora;
  if(manualIndice<0 || manualIndice>=TOTAL_SERVOS)return;
  int16_t &atual=posicaoAtual[manualIndice];
  const int16_t alvo=posicaoAlvo[manualIndice];
  if(atual==alvo)return;
  atual=sliderIntervaloMs==0?alvo:proximoPassoSlider(atual,alvo);
  escreverServo(uint8_t(manualIndice),atual);
}

void receberSliderPca(){
  if(!autorizarTrackingHttp())return;
  cuidarSessaoPwm(millis());
  cuidarSliderPca(millis());
  uint32_t boot=0,sessao=0,comando=0,angulo=0,velocidade=10;
  if(servidorControle.hasArg("velocidade") &&
     (!trackingInteiro(servidorControle.arg("velocidade"),velocidade) || velocidade>180)){
    servidorControle.send(409,"application/json","{\"erro\":\"velocidade_fora_1_a_10\"}");return;
  }
  const int indice=indiceBancadaPca(servidorControle.arg("eixo"));
  if(indice<0 || servidorControle.arg("confirmacao")!="SLIDER_PCA_LIMITES_CODIGO" ||
     !trackingInteiro(servidorControle.arg("boot_id"),boot) || boot!=pwmBootId ||
     !trackingInteiro(servidorControle.arg("sessao_pwm"),sessao) || sessao!=pwmSessao ||
     !trackingInteiro(servidorControle.arg("comando_id"),comando) || comando<=pwmUltimoComando ||
     !trackingInteiro(servidorControle.arg("angulo"),angulo) || angulo>180){
    servidorControle.send(409,"application/json","{\"erro\":\"slider_identidade_ou_alvo_invalido\"}");return;
  }
  const uint32_t agora=millis();
  bool neutros=true;
  if(!manualBancadaAtiva){
    for(uint8_t i=0;i<TOTAL_SERVOS;++i)
      if(posicaoAtual[i]!=servos[i].neutro || posicaoAlvo[i]!=posicaoAtual[i])neutros=false;
  }
  if(!atuadoresHabilitados || !pcaInicializada || trackingArmado || otaEmAndamento ||
     externos[MANDIBULA].ativo || driverMandibula.attached() || estadoPiscada!=SEM_PISCADA ||
     prazoPwmExpirado(agora,pwmInicioSessao,pwmDuracaoSessaoMs) || !neutros ||
     (manualBancadaAtiva && manualIndice!=indice) ||
     (sliderPcaAtivo && uint32_t(agora-sliderUltimoContato)<100) ||
     !alvoSliderValido(servos[indice].limiteA,servos[indice].limiteB,int(angulo))){
    servidorControle.send(409,"application/json","{\"erro\":\"slider_bloqueado_limites_reserva_ou_sessao\"}");return;
  }
  const bool alterou=!sliderPcaAtivo || posicaoAlvo[indice]!=int(angulo);
  if(!sliderPcaAtivo)sliderUltimoPasso=agora;
  sliderIntervaloMs=intervaloVelocidadeSlider(velocidade);
  manualBancadaAtiva=true;manualIndice=indice;
  manualUltimoAlvoEm=agora;sliderPcaAtivo=true;sliderUltimoContato=agora;
  pwmUltimoComando=comando;
  definirAlvo(uint8_t(indice),int16_t(angulo));
  if(alterou)registrarEventoBancada("slider_alvo",indice,int(angulo),comando);
  // Contatos com mesmo alvo apenas mantem watchdog; nao renovam a sessao PWM.
  responderServosPwmStatus();
}

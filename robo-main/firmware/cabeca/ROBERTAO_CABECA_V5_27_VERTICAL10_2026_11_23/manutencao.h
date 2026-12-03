#pragma once

void liberarBarramentoPca() {
  if(driverTestaEsquerda.attached())driverTestaEsquerda.detach();
  digitalWrite(GPIO_TESTA_ESQUERDA,LOW);pinMode(GPIO_TESTA_ESQUERDA,OUTPUT);
  if(driverTestaDireita.attached())driverTestaDireita.detach();
  digitalWrite(GPIO_TESTA_DIREITA,LOW);
  pinMode(GPIO_TESTA_DIREITA,OUTPUT); // nivel definido, sem PWM durante manutencao
  if (barramentoPcaAtivo) Wire.end();
  barramentoPcaAtivo = false;
  pcaInicializada = false;
  // INPUT sem pull-up interno: nao manter SDA/SCL ativamente em nivel alto.
  pinMode(I2C_SDA, INPUT);
  pinMode(I2C_SCL, INPUT);
}

void entrarManutencao(const char* motivo) {
  restaurarSeguranca();
  if (atuadoresHabilitados) {
    desabilitarPwmCabeca();
    return;
  }
  desarmarTrackingOlhos(motivo);
  atuadoresHabilitados = false;
  sliderPcaAtivo = false;
  sliderIntervaloMs = 100;
  manualBancadaAtiva = false;
  manualIndice = -1;
  for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) posicaoAlvo[i] = posicaoAtual[i];
  for (ServoExterno &s : externos) {
    if (s.ativo) s.driver->detach();
    s.ativo = false;
    s.alvo = s.atual;
    if(s.gpio==GPIO_MANDIBULA){/* GPIO25 pertence a testa; liberado acima. */}
    else pinMode(s.gpio,INPUT);
  }
  uniVerticalAtual=uniVerticalAlvo=-1;
  cancelarFilaTemporaria();unificadoAtivo=false;unificadoPausado=false;
  externoManualIndice=-1;mandibulaPcaAtiva=false;
  mandibulaProtecaoAtiva=false;mandibulaProtecaoMotivo="nenhum";
  liberarBarramentoPca();
  estadoPiscada = SEM_PISCADA;
  // Nao escreve na PCA, mesmo para "desligar PWM": ela pode estar sem VCC.
  // PCA alimentada continua com seus pulsos anteriores; isto nao e E-STOP.
}

bool ativarAtuadoresConferidos() {
  registrarEventoBancada("pedido_habilitar_pca");
  if (otaEmAndamento || atuadoresHabilitados) return false;
  if (!Wire.begin(I2C_SDA, I2C_SCL)) {
    liberarBarramentoPca();
    return false;
  }
  Wire.setTimeOut(10);barramentoPcaAtivo = true;
  // Impedir pulsos retidos durante reset/configuracao de frequencia da biblioteca.
  if(aplicarFullOffPca()!=16){
    registrarEventoBancada("pca_off_pre_init_falhou");
    liberarBarramentoPca();
    return false;
  }
  if (!pwm.begin()) {
    liberarBarramentoPca();
    return false;
  }
  pwm.setOscillatorFrequency(OSCILADOR_PCA_HZ);
  pwm.setPWMFreq(FREQUENCIA_SERVO_HZ);
  delay(10);
  if(!inicializarTestaDireita(servos[TESTA_DIR].neutro)){
    liberarBarramentoPca();return false;
  }
  if(!inicializarTestaEsquerda(servos[TESTA_ESQ].neutro)){liberarBarramentoPca();return false;}
  pcaInicializada = true;
  pcaRiscoResidual = true;
  atuadoresHabilitados = true;
  pwmInicioSessao = millis();
  ++pwmSessao;
  sliderPcaAtivo = false;
  sliderIntervaloMs = 100;
  manualBancadaAtiva = false;
  manualIndice = -1;
  expressaoAtual = NEUTRA;
  estadoPiscada = SEM_PISCADA;
  for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) {
    posicaoAtual[i] = limitarAngulo(i, servos[i].neutro);
    posicaoAlvo[i] = posicaoAtual[i];
    escreverServo(i, posicaoAtual[i]);
  }
  inicializarServosExternos(); // Mandibula bloqueada antes de attach/write.
  registrarEventoBancada("pca_habilitada_mandibula_bloqueada");
  return true;
}

void receberManutencaoControle() {
  if (!autorizarTrackingHttp()) return;
  const String acao = servidorControle.arg("acao");
  if (acao == "manutencao" &&
      servidorControle.arg("confirmacao") == "POTENCIA_DESLIGADA") {
    if(externoManualIndice==MANDIBULA && driverMandibula.attached()){
      servidorControle.send(409,"application/json","{\"erro\":\"use_liberacao_explicita_com_potencia_desligada\"}");return;
    }
    entrarManutencao("manutencao_remota");
    servidorControle.send(200, "application/json", "{\"ok\":true,\"manutencao\":true}");
    return;
  }
  if (acao == "ativar" &&
      servidorControle.arg("confirmacao") == "PCA_E_ATUADORES_CONFERIDOS") {
    if (!ativarAtuadoresConferidos()) {
      servidorControle.send(409, "application/json", "{\"erro\":\"pca_ausente_ou_ativacao_indisponivel\"}");
      return;
    }
    servidorControle.send(200, "application/json", "{\"ok\":true,\"manutencao\":false,\"neutros_inicializados\":true}");
    return;
  }
  servidorControle.send(400, "application/json", "{\"erro\":\"confirmacao_explicita_obrigatoria\"}");
}

void configurarManutencaoHttp() {
  servidorControle.on("/api/manutencao/status", HTTP_GET, responderTrackingStatus);
  servidorControle.on("/api/manutencao/controle", HTTP_POST, receberManutencaoControle);
}

#pragma once
#include "bancada_h_limites.h"

void receberBancadaPcaAlvo(bool somenteH) {
  if (!autorizarTrackingHttp()) return;
  cuidarSessaoPwm(millis());
  uint32_t boot = 0, comando = 0, sessao = 0, angulo = 0;
  const String eixo = servidorControle.arg("eixo");
  const int indice = indiceBancadaPca(eixo);
  const char* confirmacao = somenteH ? "BANCADA_H_UM_EIXO" : "BANCADA_PCA_UM_EIXO";
  if (indice < 0 || (somenteH && indice != OLHO_DIR_H && indice != OLHO_ESQ_H) ||
      servidorControle.arg("confirmacao") != confirmacao ||
      !trackingInteiro(servidorControle.arg("boot_id"), boot) || boot != pwmBootId ||
      !trackingInteiro(servidorControle.arg("sessao_pwm"), sessao) || sessao != pwmSessao ||
      !trackingInteiro(servidorControle.arg("comando_id"), comando) || comando <= pwmUltimoComando ||
      !trackingInteiro(servidorControle.arg("angulo"), angulo) || angulo > 180) {
    servidorControle.send(409, "application/json", "{\"erro\":\"eixo_confirmacao_boot_sessao_ou_sequencia_invalida\"}");
    return;
  }
  const uint32_t agora = millis();
  const ServoConfig &s = servos[indice];
  bool poseInicialNeutra = true;
  if (!manualBancadaAtiva) {
    poseInicialNeutra = estadoPiscada == SEM_PISCADA && !externos[MANDIBULA].ativo &&
      !driverMandibula.attached();
    for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) {
      if (posicaoAtual[i] != servos[i].neutro || posicaoAlvo[i] != posicaoAtual[i]) poseInicialNeutra = false;
    }
  }
  if (!atuadoresHabilitados || !pcaInicializada || otaEmAndamento || trackingArmado || sliderPcaAtivo ||
      !poseInicialNeutra ||
      prazoPwmExpirado(agora, pwmInicioSessao, pwmDuracaoSessaoMs) ||
      (manualBancadaAtiva && (manualIndice != indice || uint32_t(agora - manualUltimoAlvoEm) < 100)) ||
      !alvoBancadaHValido(s.neutro, s.limiteA, s.limiteB, posicaoAtual[indice], posicaoAlvo[indice], int(angulo))) {
    servidorControle.send(409, "application/json", "{\"erro\":\"bloqueado_prazo_reserva_envelope_passo_ou_taxa\"}");
    return;
  }
  pwmUltimoComando = comando;
  manualBancadaAtiva = true;
  manualIndice = indice;
  manualUltimoAlvoEm = agora;
  definirAlvo(uint8_t(indice), int16_t(angulo));
  registrarEventoBancada("alvo_pca_aceito",indice,int(angulo),comando);
  // Nao reinicia prazo PWM, nao escreve outros canais nem reabilita servos.
  responderServosPwmStatus();
}

void receberBancadaHAlvo() { receberBancadaPcaAlvo(true); }
void receberBancadaPcaTodosAlvo() { receberBancadaPcaAlvo(false); }

void configurarBancadaHHttp() {
  servidorControle.on("/api/bancada/h/alvo", HTTP_POST, receberBancadaHAlvo);
  servidorControle.on("/api/bancada/pca/alvo", HTTP_POST, receberBancadaPcaTodosAlvo);
}

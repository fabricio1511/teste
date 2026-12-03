#pragma once
#include "seguranca_temporaria.h"

// FULL-OFF: datasheet NXP PCA9685, secoes 7.3.3/7.3.5.
// ALL_LED_OFF_H e somente escrita; conferir LEDn_OFF_H de cada canal.
uint8_t pwmCanaisOff = 0;
const char* pwmEstado = "desconhecido";
uint32_t pwmBootId = esp_random();
uint32_t pwmUltimoComando = 0;
constexpr uint32_t PWM_SESSAO_MAX_MS = 60000;
constexpr uint8_t PCA_ADDR_PWM = 0x40;

constexpr bool prazoPwmExpirado(uint32_t agora, uint32_t inicio, uint32_t duracao = PWM_SESSAO_MAX_MS) {
  return uint32_t(agora - inicio) >= duracao;
}
static_assert(!prazoPwmExpirado(59999, 0), "Antes do prazo");
static_assert(prazoPwmExpirado(60000, 0), "No prazo");
static_assert(prazoPwmExpirado(59990, UINT32_MAX - 9), "Wrap millis");
static_assert(!prazoPwmExpirado(14999,0,15000),"Antes de15s");
static_assert(prazoPwmExpirado(300000,0,300000),"No prazo5min");

bool desabilitarPwmCabeca(bool tentarBarramento) {
  if(!mandibulaLiberacaoConferida && iniciarProtecaoMandibula("parada_segura"))return true;
  // Bloquear todos os produtores antes de alterar os sinais.
  bool podeEscrever = pcaInicializada && barramentoPcaAtivo;
  atuadoresHabilitados = false;
  desarmarTrackingOlhos("pwm_desabilitado");
  pwmCanaisOff = 0;
  // So a acao manual com confirmacao de PCA alimentada pode abrir o I2C.
  // Boot/manutencao/watchdog nao tentam alimentar logica ausente pelo barramento.
  if (!podeEscrever && tentarBarramento) {
    barramentoPcaAtivo = Wire.begin(I2C_SDA, I2C_SCL);
    podeEscrever = barramentoPcaAtivo;
  }
  if (podeEscrever) {
    Wire.setTimeOut(20);
    Wire.beginTransmission(PCA_ADDR_PWM);
    Wire.write(uint8_t(0xFD));
    Wire.write(uint8_t(0x10));
    const bool escrita = Wire.endTransmission() == 0;
    // Nao confiar no ACK como prova do resultado nos 16 canais.
    for (uint8_t canal = 0; canal < 16; ++canal) {
      Wire.beginTransmission(PCA_ADDR_PWM);
      Wire.write(uint8_t(0x09 + 4 * canal)); // LEDn_OFF_H
      if (Wire.endTransmission(false) != 0) continue;
      if (Wire.requestFrom(PCA_ADDR_PWM, uint8_t(1)) != 1) continue;
      if ((Wire.read() & 0x10) && escrita) ++pwmCanaisOff;
    }
  }
  if(pwmCanaisOff==16)pcaRiscoResidual=false;
  // Com flag false nao ha recursao; detach GPIO25, congela alvos e libera I2C.
  entrarManutencao("pwm_desabilitado");
  pwmEstado = pwmCanaisOff == 16 ? "off_registradores_confirmados" : "falha_pca_desconhecida";
  registrarEventoBancada(pwmCanaisOff == 16 ? "pwm_off_confirmado" : "pwm_off_falha");
  return pwmCanaisOff == 16;
}

void cuidarSessaoPwm(uint32_t agora) {
  atualizarSeguranca(agora);
  if(mandibulaProtecaoAtiva || unificadoPausado)return;
  const bool falhaWifi=segWifi && WiFi.status()!=WL_CONNECTED;
  const bool prazo=segPrazo && prazoPwmExpirado(agora,pwmInicioSessao,pwmDuracaoSessaoMs);
  if(atuadoresHabilitados && (falhaWifi || prazo)){
    const char* motivo=falhaWifi?"perda_wifi":"prazo_sessao";
    registrarEventoBancada(motivo);
    if(!iniciarProtecaoMandibula(motivo))desabilitarPwmCabeca();
  }
}

void responderServosPwmStatus() {
  if (!autorizarTrackingHttp()) return;
  String json = String("{\"firmware\":\"") + TRACKING_FIRMWARE +
    "\",\"mac\":\"" + WiFi.macAddress() + "\",\"pwm_api\":2,\"boot_id\":" + pwmBootId +
    ",\"ultimo_comando\":" + pwmUltimoComando + ",\"atuadores_habilitados\":" +
    (atuadoresHabilitados ? "true" : "false") + ",\"estado_pwm\":\"" +
    (mandibulaProtecaoAtiva ? "mandibula_protecao_pwm_mantido" : (atuadoresHabilitados ? "habilitado_sem_feedback_fisico" : pwmEstado)) +
    "\",\"canais_off_ultima_conferencia\":" + pwmCanaisOff +
    ",\"sessao_max_ms\":" + pwmDuracaoSessaoMs + ",\"duracoes_permitidas_s\":[15,30,60,120,300],\"corte_5v\":false,\"escopo\":\"pca_sem_mandibula_sem_pescoco\"";
  json += String(",\"mandibula_bloqueada\":true,\"manual_api\":5,\"sessao_pwm\":") + pwmSessao +
    ",\"manual_eixo\":\"" + nomeBancadaPca(manualIndice) + "\",\"posicoes_comandadas\":{";
  for(uint8_t i=0;i<TOTAL_SERVOS;++i){
    if(i)json+=",";
    json+=String("\"")+nomeBancadaPca(i)+"\":"+posicaoAtual[i];
  }
  json+="},\"alvos\":{";
  for(uint8_t i=0;i<TOTAL_SERVOS;++i){
    if(i)json+=",";
    json+=String("\"")+nomeBancadaPca(i)+"\":"+posicaoAlvo[i];
  }
  json+="},\"slider_api\":3,\"slider_ativo\":";
  json+=(sliderPcaAtivo?"true":"false");
  json+=String(",\"velocidade_direta\":true,\"slider_passo_ms\":")+sliderIntervaloMs+",\"slider_watchdog_ms\":1000,\"velocidade_min\":0,\"velocidade_max\":180,\"limites_pca\":{";
  for(uint8_t i=0;i<TOTAL_SERVOS;++i){
    if(i)json+=",";
    json+=String("\"")+nomeBancadaPca(i)+"\":{\"min\":"+min(servos[i].limiteA,servos[i].limiteB)+
      ",\"max\":"+max(servos[i].limiteA,servos[i].limiteB)+",\"neutro\":"+servos[i].neutro+"}";
  }
  json+="}";
  adicionarStatusExternos(json);
  statusUnificado(json);
  json+="}";
  servidorControle.sendHeader("Cache-Control", "no-store");
  servidorControle.send(200, "application/json", json);
}

void receberServosPwmControle() {
  if (!autorizarTrackingHttp()) return;
  const String acao = servidorControle.arg("acao");
  uint32_t boot = 0, comando = 0;
  if ((acao != "habilitar" && acao != "desabilitar_pwm") ||
      servidorControle.arg("confirmacao") != "PCA_E_MANDIBULA_CONFERIDAS" ||
      !trackingInteiro(servidorControle.arg("boot_id"), boot) || boot != pwmBootId ||
      !trackingInteiro(servidorControle.arg("comando_id"), comando) || comando <= pwmUltimoComando) {
    servidorControle.send(409, "application/json", "{\"erro\":\"confirmacao_boot_ou_sequencia_invalida\"}");
    return;
  }
  uint32_t duracaoS=60;
  if(acao=="habilitar" && servidorControle.hasArg("duracao_s") &&
     (!trackingInteiro(servidorControle.arg("duracao_s"),duracaoS) ||
      !(duracaoS==15 || duracaoS==30 || duracaoS==60 || duracaoS==120 || duracaoS==300))){
    servidorControle.send(409,"application/json","{\"erro\":\"duracao_invalida\"}");return;
  }
  if (otaEmAndamento || (acao == "habilitar" && atuadoresHabilitados)) {
    servidorControle.send(409, "application/json", "{\"erro\":\"ocupado\"}");
    return;
  }
  pwmUltimoComando = comando; // consumir antes de atuar; nenhuma repeticao automatica
  registrarEventoBancada(acao == "habilitar" ? "comando_habilitar" : "comando_desabilitar",-1,-1,comando);
  if (acao == "habilitar") {
    pwmDuracaoSessaoMs=duracaoS*1000;
    pwmCanaisOff = 0;
    pwmEstado = "ativacao_em_andamento";
    if (!ativarAtuadoresConferidos() || externos[MANDIBULA].ativo || driverMandibula.attached()) {
      desabilitarPwmCabeca();
      servidorControle.send(409, "application/json", "{\"erro\":\"ativacao_incompleta\"}");
      return;
    }
  } else {
    const bool eraExterno=externoManualIndice>=0;
    if(!desabilitarPwmCabeca(!eraExterno) && !eraExterno){
      servidorControle.send(409, "application/json", "{\"erro\":\"pca_off_nao_confirmado_gpio_desanexado\"}");
      return;
    }
  }
  responderServosPwmStatus();
}

void configurarServosPwmHttp() {
  servidorControle.on("/api/servos/status", HTTP_GET, responderServosPwmStatus);
  servidorControle.on("/api/servos/controle", HTTP_POST, receberServosPwmControle);
}

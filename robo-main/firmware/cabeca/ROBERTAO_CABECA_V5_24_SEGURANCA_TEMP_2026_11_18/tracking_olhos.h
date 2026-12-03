#pragma once
#include "tracking_incremental.h"

// Somente os dois horizontais. Centros/extremos/limites vem do codigo V5.6.
constexpr const char* TRACKING_FIRMWARE = "V5.24-SEGURANCA-TEMP-2026-11-18";
constexpr uint32_t TRACKING_WATCHDOG_MS = 1200;
constexpr uint32_t TRACKING_SESSAO_MAX_MS = 30000;
constexpr uint32_t TRACKING_PASSO_MS = 100;
bool trackingArmado = false;
uint32_t trackingSessao = 0;
uint32_t trackingUltimoId = 0;
uint32_t trackingUltimoFonteId = 0;
bool trackingTemFonteId = false;
float trackingAcumuladoDir = 0.0f; // Inicializados da posicao comandada ao armar.
float trackingAcumuladoEsq = 0.0f;
uint32_t trackingUltimoPacote = 0;
uint32_t trackingInicio = 0;
uint32_t ultimaAtualizacaoTracking = 0;
int16_t trackingJanela = 2; // Envelope temporario de teste, nao calibracao.
const char* trackingMotivo = "inicio_desarmado";

bool trackingInteiro(const String &texto, uint32_t &valor) {
  if (texto.length() == 0 || texto.length() > 10) return false;
  valor = 0;
  for (size_t i = 0; i < texto.length(); ++i) {
    char c = texto[i];
    if (c < '0' || c > '9') return false;
    uint32_t digito = c - '0';
    if (valor > (UINT32_MAX - digito) / 10) return false;
    valor = valor * 10 + digito;
  }
  return true;
}

void desarmarTrackingOlhos(const char* motivo) {
  if (trackingArmado) {
    // Retem os ultimos comandos estimados; nao envia neutro nem corta PWM.
    posicaoAlvo[OLHO_DIR_H] = posicaoAtual[OLHO_DIR_H];
    posicaoAlvo[OLHO_ESQ_H] = posicaoAtual[OLHO_ESQ_H];
  }
  trackingArmado = false;
  trackingMotivo = motivo;
}

void cuidarTrackingOlhos(uint32_t agora) {
  if (!trackingArmado) return;
  if (!atuadoresHabilitados) desarmarTrackingOlhos("manutencao");
  else if (otaEmAndamento) desarmarTrackingOlhos("ota");
  else if (WiFi.status() != WL_CONNECTED) desarmarTrackingOlhos("wifi");
  else if ((uint32_t)(agora - trackingUltimoPacote) > TRACKING_WATCHDOG_MS)
    desarmarTrackingOlhos("watchdog");
  else if ((uint32_t)(agora - trackingInicio) >= TRACKING_SESSAO_MAX_MS)
    desarmarTrackingOlhos("fim_sessao");
}

bool autorizarTrackingHttp() {
  const String recebido = servidorControle.header("X-Robertao-Token");
  if (strlen(ROBERTAO_TRACKING_TOKEN) < 24 || recebido != ROBERTAO_TRACKING_TOKEN) {
    servidorControle.send(401, "application/json", "{\"erro\":\"nao_autorizado\"}");
    return false;
  }
  return true;
}

String trackingEixoJson(uint8_t indice, int16_t direita, int16_t esquerda) {
  const ServoConfig &s = servos[indice];
  return String("{\"canal\":") + s.canal + ",\"min\":" + min(s.limiteA, s.limiteB) +
    ",\"max\":" + max(s.limiteA, s.limiteB) + ",\"centro\":" + s.neutro +
    ",\"direita\":" + direita + ",\"esquerda\":" + esquerda +
    ",\"atual_comandado\":" + posicaoAtual[indice] +
    ",\"alvo\":" + posicaoAlvo[indice] + "}";
}

void responderTrackingStatus() {
  if (!autorizarTrackingHttp()) return;
  cuidarTrackingOlhos(millis());
  const esp_partition_t* atual = esp_ota_get_running_partition();
  const esp_partition_t* selecionada = esp_ota_get_boot_partition();
  const esp_partition_t* proxima = esp_ota_get_next_update_partition(nullptr);
  esp_ota_img_states_t estadoAtual;
  int estadoOta = atual && esp_ota_get_state_partition(atual, &estadoAtual) == ESP_OK
                    ? (int)estadoAtual : -1;
  String json = String("{\"firmware\":\"") + TRACKING_FIRMWARE +
    "\",\"mac\":\"" + WiFi.macAddress() +
    "\",\"uptime_ms\":" + millis() + ",\"reset_reason\":" + (int)esp_reset_reason() +
    ",\"slot_executado\":\"" + (atual ? atual->label : "ausente") +
    "\",\"slot_executado_offset\":" + (atual ? atual->address : 0) +
    ",\"slot_selecionado\":\"" + (selecionada ? selecionada->label : "ausente") +
    "\",\"slot_selecionado_offset\":" + (selecionada ? selecionada->address : 0) +
    ",\"ota_estado\":" + estadoOta + ",\"manutencao\":" +
    (atuadoresHabilitados ? "false" : "true") + ",\"atuadores_habilitados\":" +
    (atuadoresHabilitados ? "true" : "false") + ",\"pca_inicializada\":" +
    (pcaInicializada ? "true" : "false") + ",\"posicao_e_apenas_referencia\":" +
    (pcaInicializada ? "false" : "true") + ",\"armado\":" +
    (trackingArmado ? "true" : "false") + ",\"sessao\":" + trackingSessao +
    ",\"ultimo_id\":" + trackingUltimoId + ",\"tracking_id\":" + trackingUltimoFonteId +
    ",\"ganho_graus_pixel\":0.035,\"zona_morta_px\":35,\"janela_graus\":" + trackingJanela +
    ",\"motivo\":\"" + trackingMotivo + "\",\"flash_bytes\":" + ESP.getFlashChipSize() +
    ",\"slot_atual_bytes\":" + (atual ? atual->size : 0) +
    ",\"slot_ota_bytes\":" + (proxima ? proxima->size : 0) +
    ",\"direito_h\":" + trackingEixoJson(OLHO_DIR_H, OLHO_DIR_H_DIREITA, OLHO_DIR_H_ESQUERDA) +
    ",\"esquerdo_h\":" + trackingEixoJson(OLHO_ESQ_H, OLHO_ESQ_H_DIREITA, OLHO_ESQ_H_ESQUERDA) + "}";
  servidorControle.sendHeader("Cache-Control", "no-store");
  servidorControle.send(200, "application/json", json);
}

void receberTrackingControle() {
  if (!autorizarTrackingHttp()) return;
  if (servidorControle.arg("acao") == "parar") {
    uint32_t sessao = 0;
    if (!trackingInteiro(servidorControle.arg("sessao"), sessao) || sessao != trackingSessao) {
      servidorControle.send(409, "application/json", "{\"erro\":\"sessao_invalida\"}");
      return;
    }
    desarmarTrackingOlhos("parada_remota");
    servidorControle.send(200, "application/json", "{\"ok\":true,\"armado\":false}");
    return;
  }
  uint32_t sessao = 0, janela = 0;
  if (servidorControle.arg("acao") != "armar" ||
      !trackingInteiro(servidorControle.arg("sessao"), sessao) || sessao == 0 ||
      !trackingInteiro(servidorControle.arg("janela"), janela) || janela < 1 || janela > 2) {
    servidorControle.send(400, "application/json", "{\"erro\":\"parametros_invalidos\"}");
    return;
  }
  cuidarTrackingOlhos(millis());
  if (!atuadoresHabilitados || otaEmAndamento || trackingArmado || manualBancadaAtiva) {
    servidorControle.send(409, "application/json", "{\"erro\":\"ocupado\"}");
    return;
  }
  for (uint8_t i : {uint8_t(OLHO_DIR_H), uint8_t(OLHO_ESQ_H)}) {
    if (abs(posicaoAtual[i] - servos[i].neutro) > 2 || posicaoAtual[i] != posicaoAlvo[i]) {
      servidorControle.send(409, "application/json", "{\"erro\":\"olhos_fora_do_centro_ou_em_movimento\"}");
      return;
    }
  }
  trackingSessao = sessao;
  trackingJanela = janela;
  trackingUltimoId = 0;
  trackingUltimoFonteId = 0;
  trackingTemFonteId = false;
  trackingAcumuladoDir = posicaoAtual[OLHO_DIR_H];
  trackingAcumuladoEsq = posicaoAtual[OLHO_ESQ_H];
  trackingInicio = trackingUltimoPacote = ultimaAtualizacaoTracking = millis();
  trackingMotivo = "armado_sem_movimento";
  trackingArmado = true;
  servidorControle.send(200, "application/json", "{\"ok\":true,\"armado\":true}");
}

int16_t trackingAlvoHorizontal(uint8_t indice, float &acumulado, const char* comando,
                              float erro, int16_t direita, int16_t esquerda) {
  const ServoConfig &s = servos[indice];
  acumulado = acumularTrackingHorizontal(acumulado, s.neutro, s.limiteA, s.limiteB,
                                        direita, esquerda, trackingJanela, comando, erro);
  return limitarAngulo(indice, (int16_t)lroundf(acumulado));
}

void receberTrackingAlvo() {
  if (!autorizarTrackingHttp()) return;
  cuidarTrackingOlhos(millis());
  uint32_t sessao = 0, id = 0, fonteId = 0;
  String texto = servidorControle.arg("erro_x");
  String comando = servidorControle.arg("comando");
  char* fim = nullptr;
  float erro = strtof(texto.c_str(), &fim);
  if (!trackingInteiro(servidorControle.arg("sessao"), sessao) ||
      !trackingInteiro(servidorControle.arg("id"), id) ||
      !trackingInteiro(servidorControle.arg("tracking_id"), fonteId) || texto.length() == 0 ||
      fim == texto.c_str() || *fim != '\0' || !isfinite(erro) || fabsf(erro) > 640.0f ||
      (comando != "manter" && comando != "direita" && comando != "esquerda") ||
      (comando == "direita" && erro >= -35.0f) ||
      (comando == "esquerda" && erro <= 35.0f)) {
    servidorControle.send(400, "application/json", "{\"erro\":\"alvo_invalido\"}");
    return;
  }
  if (!atuadoresHabilitados || otaEmAndamento || !trackingArmado || sessao != trackingSessao || id <= trackingUltimoId ||
      (trackingTemFonteId && fonteId <= trackingUltimoFonteId)) {
    servidorControle.send(409, "application/json", "{\"erro\":\"desarmado_sessao_ou_sequencia\"}");
    return;
  }
  definirAlvo(OLHO_DIR_H, trackingAlvoHorizontal(OLHO_DIR_H, trackingAcumuladoDir, comando.c_str(),
                                              erro, OLHO_DIR_H_DIREITA, OLHO_DIR_H_ESQUERDA));
  definirAlvo(OLHO_ESQ_H, trackingAlvoHorizontal(OLHO_ESQ_H, trackingAcumuladoEsq, comando.c_str(),
                                              erro, OLHO_ESQ_H_DIREITA, OLHO_ESQ_H_ESQUERDA));
  trackingUltimoId = id;
  trackingUltimoFonteId = fonteId;
  trackingTemFonteId = true;
  trackingUltimoPacote = millis();
  trackingMotivo = "seguindo_horizontal";
  servidorControle.send(200, "application/json", "{\"ok\":true}");
}

void configurarTrackingHttp() {
  const char* headers[] = {"X-Robertao-Token"};
  servidorControle.collectHeaders(headers, 1);
  servidorControle.on("/api/olhos/status", HTTP_GET, responderTrackingStatus);
  servidorControle.on("/api/olhos/controle", HTTP_POST, receberTrackingControle);
  servidorControle.on("/api/olhos/alvo", HTTP_POST, receberTrackingAlvo);
}

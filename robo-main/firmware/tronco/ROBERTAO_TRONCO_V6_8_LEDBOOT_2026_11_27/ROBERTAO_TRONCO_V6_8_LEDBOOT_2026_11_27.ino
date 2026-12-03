#include <Arduino.h>
#include "config_local.h"
#include "led_boot.h"
#include <esp_system.h>
#include <esp_ota_ops.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoOTA.h>
#include <Adafruit_PWMServoDriver.h>
#include <string.h>

// ROBERTAO TRONCO V6.5 CONTROLE TOTAL - derivado do V6.1 recebido em18/11/2026.
// Calibracao/PCA preservadas; afirmacoes de testes do arquivo original sao
// referencia do remetente, nao prova de teste fisico desta versao.
// Mesmo padrao HTTP da cabeca: X-Robertao-Token, boot/sessao/sequencia,
// /api/servos/status, /api/manutencao/status e /api/manual/controle.
// Manutencao no boot: OE HIGH, sem I2C e sem angulos automaticos.
// Habilitacao dos seis canais explicita; primeira referencia pode causar salto.
// Faixas reais com calibracao no Python; velocidade0-180. Tempos ativos por padrao, suspensao autenticada.
// Serial: s/m/w diagnostico; x pausa; z cancela sinais. Extremos bloqueados.
// Sequencias e biblioteca ficam no Python. Nenhuma IA ou movimento salvo aqui.
// Nao substitui apoio mecanico nem corte fisico da potencia dos servos.

// ============================ REDE E SEGREDOS ================================
const char WIFI_SSID[]  = ROBERTAO_WIFI_SSID;
const char WIFI_SENHA[] = ROBERTAO_WIFI_SENHA;
const char OTA_SENHA[]  = ROBERTAO_OTA_SENHA;
const char TOKEN_API[]  = ROBERTAO_TOKEN_API;
const char NOME_HOST[]  = "robertao-tronco";
constexpr uint32_t WIFI_RECONEXAO_MS = 15000;
constexpr uint16_t PORTA_HTTP = 80;
constexpr uint16_t PORTA_OTA = 3232;

// =============================== HARDWARE ===================================
constexpr uint8_t I2C_SDA = 21;
constexpr uint8_t I2C_SCL = 22;
constexpr uint8_t PCA_ENDERECO = 0x40;
constexpr uint8_t GPIO_PCA_OE = 27; // OE ativo BAIXO. Pull-up externo a 3V3.
constexpr uint16_t PWM_FREQUENCIA_HZ = 50;
// Mesma configuracao V5. Nominal, NAO uma medicao de oscilador.
constexpr uint32_t PCA_OSCILADOR_HZ = 25000000;
// Conversao padrao da ESP32Servo quando attach() nao especifica min/max.
// Mantida da V5 que passou nos testes fisicos do usuario.
constexpr uint16_t ESP32SERVO_MIN_US = 544;
constexpr uint16_t ESP32SERVO_MAX_US = 2400;

// ======================= CANAIS PCA E CALIBRACAO =============================
// TODOS os angulos abaixo sao LOGICOS: comando esperado -> pulso PWM;
// NAO representam leitura de posicao (nao existe feedback de potenciometro).
// IMPORTANTE: 180 do ombro e NEUTRO; os movimentos diminuem o angulo.
//
// CH0 - ELEVACAO LATERAL DIREITA: neutro 180; levantar 120; 120..180.
// CH1 - ELEVACAO LATERAL ESQUERDA: neutro 180; levantar 120; 120..180.
// CH2 - ELEVACAO FRONTAL DIREITA: neutro 180; levantar 90; 90..180.
// CH3 - ELEVACAO FRONTAL ESQUERDA: neutro 180; levantar 90; 90..180.
// CH4 - INCLINACAO DO TRONCO: centro 129; direita 150; esquerda 105;
//       faixa permitida 105..150.
// CH5 - ROTACAO DO TRONCO: centro 95; direita 180; esquerda 0;
//       faixa permitida 0..180.
//
// Os canais foram PROPOSTOS originalmente, mas os seis foram exercitados na
// V5 pelo usuario. Se a ligacao fisica foi alterada, confira NOVAMENTE.
constexpr uint8_t CH_LATERAL_DIREITO  = 0;
constexpr uint8_t CH_LATERAL_ESQUERDO = 1;
constexpr uint8_t CH_FRONTAL_DIREITO  = 2;
constexpr uint8_t CH_FRONTAL_ESQUERDO = 3;
constexpr uint8_t CH_INCLINACAO       = 4;
constexpr uint8_t CH_ROTACAO          = 5;

constexpr int LATERAL_NEUTRO    = 180;
constexpr int LATERAL_ERGUIDO   = 120;
constexpr int FRONTAL_NEUTRO    = 180;
constexpr int FRONTAL_ERGUIDO   = 90;
constexpr int INCLINACAO_CENTRO   = 129;
constexpr int INCLINACAO_DIREITA  = 150;
constexpr int INCLINACAO_ESQUERDA = 105;
constexpr int ROTACAO_CENTRO    = 95;
constexpr int ROTACAO_DIREITA   = 180;
constexpr int ROTACAO_ESQUERDA  = 0;

constexpr uint32_t INTERVALO_MOVIMENTO_MS = 20;
constexpr int PASSO_OMBRO_GRAUS = 2;
constexpr int PASSO_TRONCO_GRAUS = 1;
constexpr uint32_t INTERVALO_VERIFICACAO_PCA_MS = 500;

enum EixoId : uint8_t {
  LATERAL_DIR = 0, LATERAL_ESQ, FRONTAL_DIR, FRONTAL_ESQ,
  INCLINACAO, ROTACAO, QUANTIDADE_EIXOS
};

struct Eixo {
  const char* nome;
  uint8_t canal;
  int minimo, maximo, neutro;
  uint16_t minUs, maxUs;     // compatibilidade ESP32Servo, por eixo
  bool inverterPWM;         // false nos 6 servos (igual V5 validada)
  int passoGraus;
  int atual;                // ultimo angulo solicitado fisicamente via PWM
  int destino;              // angulo alvo da rampa
  uint16_t ultimoPulsoUs;   // comando, nao medida de osciloscopio
};

Eixo eixos[QUANTIDADE_EIXOS] = {
  {"lateral_direito",  CH_LATERAL_DIREITO,  120, 180, LATERAL_NEUTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_OMBRO_GRAUS, -1, -1, 0},
  {"lateral_esquerdo", CH_LATERAL_ESQUERDO, 120, 180, LATERAL_NEUTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_OMBRO_GRAUS, -1, -1, 0},
  {"frontal_direito",  CH_FRONTAL_DIREITO,   90, 180, FRONTAL_NEUTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_OMBRO_GRAUS, -1, -1, 0},
  {"frontal_esquerdo", CH_FRONTAL_ESQUERDO,  90, 180, FRONTAL_NEUTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_OMBRO_GRAUS, -1, -1, 0},
  {"inclinacao_tronco",CH_INCLINACAO,      105, 150, INCLINACAO_CENTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_TRONCO_GRAUS, -1, -1, 0},
  {"rotacao_tronco",   CH_ROTACAO,           0, 180, ROTACAO_CENTRO,
   ESP32SERVO_MIN_US, ESP32SERVO_MAX_US, false, PASSO_TRONCO_GRAUS, -1, -1, 0}
};

// ============================================================================
// CORRECAO ARDUINO IDE (erro: 'Resultado' does not name a type):
// A Arduino IDE pode inserir declaracoes automaticas de funcoes antes da
// definicao de tipos definidos dentro do .ino. Resultado e declarado
// ANTES de qualquer funcao; todos os prototipos que usam Resultado sao
// declarados explicitamente aqui, evitando a geracao automatica incorreta.
// ============================================================================
struct Resultado {
  bool ok;
  int httpStatus;
  const char* mensagem;
};

Resultado sucesso(const char* mensagem);
Resultado erro(int codigo, const char* mensagem);
Resultado armarNeutros();
Resultado comandarEixo(EixoId id, int destino);
Resultado neutralizarTodos();
Resultado comandarDois(EixoId a, EixoId b, int angulo);
Resultado congelarRampas();
Resultado executarComando(char cmd);
void enviarResposta(const Resultado& r);

Adafruit_PWMServoDriver pca(PCA_ENDERECO);
WebServer http(PORTA_HTTP);

bool pcaInicializada = false;
bool pcaOnline = false;
uint8_t prescalePCAConfigurado = 0; // detecta reset da PCA enquanto ESP32 segue ligado
bool falhaPCATravada = false; // evita armamento apos queda detectada
bool armado = false;
bool wifiConfigurado = false;
bool otaPermitido = false;
bool otaIniciado = false;
bool otaEmAndamento = false;
bool bloqueadoOTA = false;
bool apiTokenConfigurado = false;
bool httpIniciado = false;
uint32_t ultimaTentativaWiFi = 0;
uint32_t ultimaVerificacaoPCA = 0;
uint32_t ultimoPasso = 0;
uint8_t ultimoProgressoOTA = 255;

#include "bancada_tronco.h"

// =============================== SEGURANCA ==================================
void bloquearOE() { digitalWrite(GPIO_PCA_OE, HIGH); }
void liberarOE() { digitalWrite(GPIO_PCA_OE, LOW); }

void zerarEstadoEixos() {
  armado = false;
  for (uint8_t i = 0; i < QUANTIDADE_EIXOS; ++i) {
    eixos[i].atual = -1;
    eixos[i].destino = -1;
    eixos[i].ultimoPulsoUs = 0;
  }
}

void desligarPwmPCA() {
  bancCanaisOff=0;
  if (!pcaOnline) return;
  // PCA FULL_OFF de todos os 16 canais (mesma tecnica V5).
  bancCanaisOff = fullOffTronco();
}

void desabilitarSaidas() {
  bloquearOE(); // desliga ANTES de qualquer tentativa I2C
  desligarPwmPCA();
  zerarEstadoEixos();bancAtiva=false;bancPausada=false;bancEixo=-1;
  Serial.println("PWM OFF. Isto NAO e parada fisica; APOIE O TRONCO.");
}

bool testarACKPCA() {
  if (!pcaInicializada) return false;
  Wire.beginTransmission(PCA_ENDERECO);
  return Wire.endTransmission() == 0;
}

void travarPorFalhaPCA() {
  if (falhaPCATravada) return;
  bloquearOE();
  pcaOnline = false;
  falhaPCATravada = true;bancAtiva=false;bancPausada=false;bancMotivo="falha_pca";
  zerarEstadoEixos();
  Serial.println("FALHA PCA/I2C: PWM BLOQUEADO. Corrija alimentacao/fios e REINICIE ESP32.");
}

bool verificarPCAParaComando() {
  if (!pcaInicializada || !pcaOnline || falhaPCATravada) return false;
  if (!testarACKPCA()) {
    travarPorFalhaPCA();
    return false;
  }
  // Alem do ACK, checar se nao houve reboot da PCA sem reboot do ESP32.
  if (pca.readPrescale() != prescalePCAConfigurado) {
    Serial.println("ALERTA: preescala PCA alterada (possivel queda de alimentacao)!");
    travarPorFalhaPCA();
    return false;
  }
  return true;
}

void vigiarPCA(uint32_t agora) {
  if ((uint32_t)(agora - ultimaVerificacaoPCA) < INTERVALO_VERIFICACAO_PCA_MS) return;
  ultimaVerificacaoPCA = agora;
  if (pcaInicializada && !falhaPCATravada) verificarPCAParaComando();
}

uint16_t anguloParaPulso(const Eixo& e, int angulo) {
  // Valida tambem na origem em comandarEixo / escreverAngulo.
  angulo = constrain(angulo, 0, 180);
  long us = map((long)angulo, 0L, 180L, (long)e.minUs, (long)e.maxUs);
  if (e.inverterPWM) us = (long)e.maxUs - (us - (long)e.minUs);
  long a = map(0L, 0L, 180L, (long)e.minUs, (long)e.maxUs);
  long b = map(180L, 0L, 180L, (long)e.minUs, (long)e.maxUs);
  if (e.inverterPWM) {
    a = (long)e.maxUs - (a - (long)e.minUs);
    b = (long)e.maxUs - (b - (long)e.minUs);
  }
  us = constrain(us, min(a, b), max(a, b));
  return (uint16_t)us;
}

bool escreverAngulo(Eixo& e, int angulo) {
  const int index=int(&e-eixos);if(!dentroBancada(index,angulo))return false;
  if (!pcaOnline || falhaPCATravada || bloqueadoOTA) return false;
  if (angulo < 0 || angulo > 180) return false;
  uint16_t pulso = anguloParaPulso(e, angulo);
  pca.writeMicroseconds(e.canal, pulso);
  e.ultimoPulsoUs = pulso;
  return true;
}

Resultado sucesso(const char* mensagem) { return {true, 200, mensagem}; }
Resultado erro(int codigo, const char* mensagem) { return {false, codigo, mensagem}; }

Resultado armarNeutros() {
  return erro(423,"Bancada individual: habilite um eixo pelo painel");
  // Rotina original preservada abaixo; indisponivel nesta versao de testes.
  if (bloqueadoOTA || otaEmAndamento) return erro(423, "OTA bloqueia acionamento");
  if (!verificarPCAParaComando())
    return erro(503, "PCA offline/resetada; verificar hardware e reiniciar");
  if (armado) return sucesso("Servos ja habilitados");

  // Prepara TODOS os neutros com as saidas eletricamente inibidas.
  bloquearOE();
  desligarPwmPCA();
  for (uint8_t i = 0; i < QUANTIDADE_EIXOS; ++i) {
    Eixo& e = eixos[i];
    if (!escreverAngulo(e, e.neutro)) {
      desabilitarSaidas();
      return erro(503, "Falha configurando neutros; PWM permanece OFF");
    }
    e.atual = e.neutro;
    e.destino = e.neutro;
  }
  if (!verificarPCAParaComando())
    return erro(503, "PCA perdeu configuracao/comunicacao durante armamento");
  armado = true;
  ultimoPasso = millis();
  liberarOE();
  Serial.println("SEIS SERVOS HABILITADOS NOS NEUTROS. Primeiro armamento pode mover de repente!");
  return sucesso("Seis servos habilitados nos neutros");
}

// ============================ INTERTRAVAMENTOS ===============================
bool eixoOpostoNeutro(EixoId id) {
  const Eixo& e = eixos[id];
  // So posicao COMANDADA (sem sensor de retorno), tal como na V5.
  return e.atual == e.neutro && e.destino == e.neutro;
}

bool movimentoOmbroPermitido(EixoId id, int destino) {
  if (destino == eixos[id].neutro) return true;
  EixoId oposto = id;
  switch (id) {
    case LATERAL_DIR: oposto = FRONTAL_DIR; break;
    case FRONTAL_DIR: oposto = LATERAL_DIR; break;
    case LATERAL_ESQ: oposto = FRONTAL_ESQ; break;
    case FRONTAL_ESQ: oposto = LATERAL_ESQ; break;
    default: return true;
  }
  return eixoOpostoNeutro(oposto);
}

Resultado comandarEixo(EixoId id, int destino) {
  if (bloqueadoOTA || otaEmAndamento) return erro(423, "OTA em andamento/bloqueada");
  if (falhaPCATravada || !pcaOnline) return erro(503, "PCA indisponivel");
  if (!armado) return erro(409, "Primeiro envie 0 para habilitar nos neutros");
  if (!verificarPCAParaComando())
    return erro(503, "PCA perdeu configuracao/comunicacao; PWM bloqueado");
  Eixo& e = eixos[id];
  if (destino < e.minimo || destino > e.maximo)
    return erro(422, "Angulo fora do limite configurado para o servo");
  if (!movimentoOmbroPermitido(id, destino))
    return erro(409, "Intertravamento: outro movimento do mesmo ombro ainda nao esta neutro");
  e.destino = destino;
  Serial.print("CH"); Serial.print(e.canal);
  Serial.print(" "); Serial.print(e.nome);
  Serial.print(" -> "); Serial.print(destino);
  Serial.print(" graus (alvo, pulso nominal ");
  Serial.print(anguloParaPulso(e, destino)); Serial.println(" us)");
  return sucesso("Destino angular aceito");
}

Resultado neutralizarTodos() {
  if (!armado) return armarNeutros(); // PRIMEIRO '0' = habilitar todos em neutro
  if (bloqueadoOTA || otaEmAndamento) return erro(423, "OTA bloqueia acionamento");
  if (!verificarPCAParaComando())
    return erro(503, "PCA indisponivel/resetada; PWM bloqueado");
  for (uint8_t i = 0; i < QUANTIDADE_EIXOS; ++i)
    eixos[i].destino = eixos[i].neutro;
  Serial.println("TODOS OS SEIS SERVOS -> NEUTRO (rampa progressiva)");
  return sucesso("Neutro geral solicitado");
}

Resultado comandarDois(EixoId a, EixoId b, int angulo) {
  // Os dois sao retornos ao NEUTRO; nao violam intertravamentos.
  Resultado ra = comandarEixo(a, angulo);
  if (!ra.ok) return ra;
  return comandarEixo(b, angulo);
}

Resultado congelarRampas() {
  if (!armado) return erro(409, "PWM ja desabilitado");
  for (uint8_t i = 0; i < QUANTIDADE_EIXOS; ++i)
    eixos[i].destino = eixos[i].atual;
  Serial.println("RAMPAS CONGELADAS; PWM CONTINUA (NAO e parada de emergencia)");
  return sucesso("Rampas congeladas; PWM continua ativo");
}

// MESMA FUNCAO PARA O MONITOR SERIAL E PARA O PAINEL HTTP.
Resultado executarComando(char cmd) {
  if(cmd=='x'||cmd=='X'){pausarBancada("parada_serial_http");return sucesso("Pausado com PWM mantido");}
  if(cmd!='z'&&cmd!='Z')return erro(423,"Extremos bloqueados: use bancada individual do painel");
  switch (cmd) {
    case '0': return neutralizarTodos();
    case '1': return comandarEixo(ROTACAO, ROTACAO_DIREITA);    // 180
    case '2': return comandarEixo(ROTACAO, ROTACAO_ESQUERDA);   // 0
    case '3': return comandarEixo(INCLINACAO, INCLINACAO_DIREITA); // 150
    case '4': return comandarEixo(INCLINACAO, INCLINACAO_ESQUERDA); // 105
    case '5': return comandarEixo(LATERAL_DIR, LATERAL_ERGUIDO); // 120
    case '6': return comandarEixo(LATERAL_ESQ, LATERAL_ERGUIDO); // 120
    case '7': return comandarEixo(FRONTAL_DIR, FRONTAL_ERGUIDO); // 90
    case '8': return comandarEixo(FRONTAL_ESQ, FRONTAL_ERGUIDO); // 90
    case 'a': case 'A': return comandarEixo(LATERAL_DIR, LATERAL_NEUTRO);
    case 'b': case 'B': return comandarEixo(LATERAL_ESQ, LATERAL_NEUTRO);
    case 'c': case 'C': return comandarEixo(FRONTAL_DIR, FRONTAL_NEUTRO);
    case 'd': case 'D': return comandarEixo(FRONTAL_ESQ, FRONTAL_NEUTRO);
    case 'e': case 'E': return comandarDois(LATERAL_DIR, LATERAL_ESQ, LATERAL_NEUTRO);
    case 'f': case 'F': return comandarDois(FRONTAL_DIR, FRONTAL_ESQ, FRONTAL_NEUTRO);
    case 't': case 'T': return comandarEixo(ROTACAO, ROTACAO_CENTRO);
    case 'u': case 'U': return comandarEixo(INCLINACAO, INCLINACAO_CENTRO);
    case 'r': case 'R': return comandarEixo(ROTACAO, ROTACAO_DIREITA);
    case 'l': case 'L': return comandarEixo(ROTACAO, ROTACAO_ESQUERDA);
    case 'g': case 'G': return armado ? neutralizarTodos() : armarNeutros();
    case 'z': case 'Z':
      if (otaEmAndamento) return erro(423, "OTA em andamento");
      desabilitarSaidas();
      return sucesso("PWM desabilitado; apoiar estrutura");
    case 'x': case 'X': return congelarRampas();
    default: return erro(400, "Comando desconhecido ou reservado");
  }
}

void atualizarMovimentos(uint32_t agora) {
  if (!armado || !pcaOnline || falhaPCATravada || bloqueadoOTA) return;
  if ((uint32_t)(agora - ultimoPasso) < INTERVALO_MOVIMENTO_MS) return;
  ultimoPasso = agora;
  for (uint8_t i = 0; i < QUANTIDADE_EIXOS; ++i) {
    Eixo& e = eixos[i];
    if (e.atual < 0 || e.destino < 0 || e.atual == e.destino) continue;
    int diferenca = e.destino - e.atual;
    int novo = e.atual + constrain(diferenca, -e.passoGraus, e.passoGraus);
    novo = constrain(novo, e.minimo, e.maximo);
    if (escreverAngulo(e, novo)) e.atual = novo;
  }
}

// ================================ OTA =======================================
void prepararOTA() {
  ArduinoOTA.setHostname(NOME_HOST);
  ArduinoOTA.setPassword(OTA_SENHA);
  ArduinoOTA.setPort(PORTA_OTA);
  ArduinoOTA.onStart([]() {
    otaEmAndamento = true;
    bloqueadoOTA = true;
    ultimoProgressoOTA = 255;
    desabilitarSaidas();
    Serial.println("OTA INICIADA. SAIDAS OFF. Apoiar tronco.");
  });
  ArduinoOTA.onProgress([](unsigned int atual, unsigned int total) {
    if (!total) return;
    uint8_t pct = (uint8_t)(((uint64_t)atual * 100ULL) / total);
    if (ultimoProgressoOTA == 255 || pct / 10 != ultimoProgressoOTA / 10) {
      ultimoProgressoOTA = pct;
      Serial.print("OTA "); Serial.print(pct); Serial.println('%');
    }
  });
  ArduinoOTA.onEnd([]() { Serial.println("OTA concluida: reiniciando"); });
  ArduinoOTA.onError([](ota_error_t e) {
    Serial.print("ERRO OTA "); Serial.println((int)e);
    otaEmAndamento = false;
    bloqueadoOTA = true;
    bloquearOE();
    Serial.println("PWM bloqueado ate reiniciar");
  });
}

// ================================ HTTP ======================================
String jsonEstado() {
  String s;
  s.reserve(1600);
  s += "{\"versao\":\"V6.3\",\"hostname\":\"robertao-tronco\"";
  s += ",\"pca_online\":"; s += pcaOnline ? "true" : "false";
  s += ",\"falha_pca_travada\":"; s += falhaPCATravada ? "true" : "false";
  s += ",\"armado\":"; s += armado ? "true" : "false";
  s += ",\"ota_em_andamento\":"; s += otaEmAndamento ? "true" : "false";
  s += ",\"wifi_conectado\":"; s += WiFi.status() == WL_CONNECTED ? "true" : "false";
  s += ",\"ip\":\""; s += WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString() : ""; s += "\"";
  s += ",\"eixos\":[";
  for (uint8_t i=0; i<QUANTIDADE_EIXOS; ++i) {
    const Eixo& e=eixos[i];
    if (i) s += ',';
    s += "{\"id\":"; s += String(i);
    s += ",\"nome\":\""; s += e.nome; s += "\"";
    s += ",\"canal\":"; s += String(e.canal);
    s += ",\"min\":"; s += String(e.minimo);
    s += ",\"neutro\":"; s += String(e.neutro);
    s += ",\"max\":"; s += String(e.maximo);
    s += ",\"atual_comandado\":"; s += String(e.atual);
    s += ",\"destino\":"; s += String(e.destino);
    s += ",\"pulso_us_comandado\":"; s += String(e.ultimoPulsoUs);
    s += ",\"centro_configurado\":"+String(BANC_CENTER[i])+",\"inicial_configurado\":"+String(BANC_INITIAL[i])+",\"amplitude\":"+String(BANC_AMPLITUDE[i])+",\"teste_min\":"+String(BANC_MIN[i])+",\"teste_max\":"+String(BANC_MAX[i]);
    s += '}';
  }
  s += "]";statusBancada(s);s+="}";
  return s;
}

void enviarResposta(const Resultado& r) {
  String s = "{\"ok\":";
  s += r.ok ? "true" : "false";
  s += ",\"mensagem\":\"";
  s += r.mensagem; // mensagens literais internas sem aspas
  s += "\",\"armado\":";
  s += armado ? "true" : "false";
  s += '}';
  http.send(r.httpStatus, "application/json; charset=utf-8", s);
}

bool autorizarAlteracao() {
  if (!apiTokenConfigurado) {
    enviarResposta(erro(503, "TOKEN_API nao configurado no firmware"));
    return false;
  }
  if (http.header("X-Robertao-Token") != String(TOKEN_API)) {
    enviarResposta(erro(401, "Token da API ausente ou incorreto"));
    return false;
  }
  return true;
}

void rotaComando() {
  if (!autorizarAlteracao()) return;
  String cmd = http.hasArg("n") ? http.arg("n") : http.arg("cmd");
  cmd.trim();
  if (cmd.length() != 1) {
    enviarResposta(erro(400, "Envie um comando de um caractere em n ou cmd"));
    return;
  }
  enviarResposta(executarComando(cmd.charAt(0)));
}

void prepararHTTP() {
  const char* cabecalhos[] = {"X-Robertao-Token"};
  http.collectHeaders(cabecalhos, 1);
  http.on("/health", HTTP_GET, []() {
    String resposta = "{\"ok\":";
    resposta += (pcaOnline && !falhaPCATravada) ? "true" : "false";
    resposta += ",\"pca_online\":";
    resposta += pcaOnline ? "true" : "false";
    resposta += ",\"armado\":";
    resposta += armado ? "true" : "false";
    resposta += '}';
    http.send(200, "application/json; charset=utf-8", resposta);
  });
  http.on("/api/status", HTTP_GET, []() {
    http.send(200, "application/json; charset=utf-8", jsonEstado());
  });
  http.on("/api/comandos", HTTP_GET, []() {
    http.send(200,"application/json","{\"modo\":\"bancada_individual\",\"controle\":\"/api/manual/controle\",\"extremos_bloqueados\":true}");
  });
  // POST legado n/cmd nao e registrado nesta bancada; somente protocolo da cabeca.
  http.on("/api/manual/controle",HTTP_POST,receberBancada);
  http.on("/api/servos/status",HTTP_GET,respostaBancada);
  http.on("/api/manutencao/status",HTTP_GET,respostaBancada);
  http.onNotFound([]() { http.send(404, "application/json", "{\"ok\":false,\"mensagem\":\"Rota inexistente\"}"); });
}

void iniciarRede() {
  if (strlen(WIFI_SENHA) == 0 ||
      strcmp(WIFI_SENHA, "COLOQUE_A_SENHA_DO_WIFI_AQUI") == 0) {
    Serial.println("Sem senha Wi-Fi: apenas Monitor Serial funcionara.");
    return;
  }
  wifiConfigurado = true;
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(NOME_HOST);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_SENHA);
  ultimaTentativaWiFi = millis();
  Serial.print("Conectando Wi-Fi: "); Serial.println(WIFI_SSID);
}

void cuidarRede(uint32_t agora) {
  if (!wifiConfigurado) return;
  if (WiFi.status() != WL_CONNECTED) {
    if (otaIniciado) {
      ArduinoOTA.end();
      otaIniciado = false;
      if (otaEmAndamento) bloqueadoOTA = true;
      otaEmAndamento = false;
    }
    if ((uint32_t)(agora-ultimaTentativaWiFi) >= WIFI_RECONEXAO_MS) {
      ultimaTentativaWiFi = agora;
      WiFi.reconnect();
      Serial.println("Wi-Fi: reconectando");
    }
    return;
  }
  if (!httpIniciado) {
    http.begin();
    httpIniciado = true;
    Serial.print("HTTP iniciado em http://"); Serial.println(WiFi.localIP());
  }
  http.handleClient();
  if (otaPermitido && !otaIniciado) {
    ArduinoOTA.begin();
    otaIniciado = true;
    Serial.println("ArduinoOTA ativo (atendido apenas com PWM OFF)");
  }
  // Iniciar OTA apenas com PWM OFF, MAS continuar atendendo handle() durante
  // a transferencia. O bloqueioOTA e ligado no onStart para impedir comandos,
  // e nao deve interromper a propria transferencia OTA.
  if (otaIniciado && ((!armado && !bloqueadoOTA) || otaEmAndamento))
    ArduinoOTA.handle();
}

// =============================== SERIAL =====================================
void mostrarMapa() {
  Serial.println("===== ANGULOS DEFINITIVOS DO CODIGO (BASE V5 TESTADA) =====");
  for (uint8_t i=0; i<QUANTIDADE_EIXOS; ++i) {
    const Eixo& e=eixos[i];
    Serial.print("CH"); Serial.print(e.canal); Serial.print(" ");
    Serial.print(e.nome); Serial.print(" | min="); Serial.print(e.minimo);
    Serial.print(" neutro="); Serial.print(e.neutro);
    Serial.print(" max="); Serial.print(e.maximo);
    Serial.print(" | PWM(us) neutro="); Serial.println(anguloParaPulso(e,e.neutro));
  }
  Serial.println("GPIO21=SDA, GPIO22=SCL, GPIO27=OE, 3V3=VCC, GND comum");
}

void mostrarStatus() {
  Serial.print("PCA: "); Serial.println(pcaOnline ? "OK" : "OFFLINE");
  Serial.print("Falha PCA travada: "); Serial.println(falhaPCATravada ? "SIM" : "NAO");
  Serial.print("Servo PWM habilitado: "); Serial.println(armado ? "SIM" : "NAO");
  for (uint8_t i=0; i<QUANTIDADE_EIXOS; ++i) {
    const Eixo& e=eixos[i];
    Serial.print("CH"); Serial.print(e.canal); Serial.print(" "); Serial.print(e.nome);
    Serial.print(" | angulo comandado="); Serial.print(e.atual);
    Serial.print(" destino="); Serial.print(e.destino);
    Serial.print(" pulso_us="); Serial.println(e.ultimoPulsoUs);
  }
  Serial.println("ATENCAO: sao valores de comando; NAO posicao real dos servos.");
}

void mostrarRede() {
  Serial.print("Wi-Fi: "); Serial.println(WiFi.status() == WL_CONNECTED ? "CONECTADO" : "DESCONECTADO");
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("IP: "); Serial.println(WiFi.localIP());
  }
  Serial.print("HTTP: "); Serial.println(httpIniciado ? "CONFIGURADO" : "INATIVO");
  Serial.print("Token HTTP configurado: "); Serial.println(apiTokenConfigurado ? "SIM" : "NAO");
  Serial.print("ArduinoOTA: "); Serial.println(otaPermitido ? "CONFIGURADO" : "SEM SENHA/INATIVO");
  Serial.println(armado ? "Para OTA: APOIE tronco e envie z" : "OTA liberavel (se rede configurada)");
}

void mostrarAjuda() {
  Serial.println("TRONCO V6.5 CONTROLE TOTAL: seis eixos, limites reais, velocidade0-180, watchdog1s por padrao");
  Serial.println("Serial: s/m/w diagnostico; x pausa; z cancela sinais. Outros movimentos bloqueados.");
  return; // Ajuda operacional original abaixo para referencia da migracao
  Serial.println("PARTIDA: PWM OFF; primeira vez envie 0 (arma nos seis neutros)");
  Serial.println("0  TODOS neutros: laterais=180, frontais=180, inclinacao=129, rotacao=95");
  Serial.println("1  ROTACAO DIREITA=180 | 2 ROTACAO ESQUERDA=0");
  Serial.println("3  INCLINACAO DIREITA=150 | 4 INCLINACAO ESQUERDA=105");
  Serial.println("5  LATERAL DIREITO=120 | 6 LATERAL ESQUERDO=120");
  Serial.println("7  FRONTAL DIREITO=90 | 8 FRONTAL ESQUERDO=90");
  Serial.println("a/b  lateral direito/esquerdo neutro=180");
  Serial.println("c/d  frontal direito/esquerdo neutro=180");
  Serial.println("e/f  laterais/frontais neutros=180");
  Serial.println("t rotacao centro=95 | u inclinacao centro=129");
  Serial.println("g habilitar nos neutros (igual ao primeiro 0)");
  Serial.println("x congela RAMPA, mas PWM SEGUE | z PWM OFF (sem sustentacao)");
  Serial.println("s status | m mapa | w rede/OTA | i verifica PCA | h ajuda");
  Serial.println("SEM k0..k5/j/+/-/v nem calibracao individual neste firmware.");
  Serial.println("Rede HTTP: GET /api/status; POST /api/comando com token e n/cmd");
  Serial.println("PWM OFF antes de OTA. Monitor 115200 baud.");
}

void processarSerial(char c) {
  if (c=='\r' || c=='\n' || c==' ' || c=='\t') return;
  if (c=='s' || c=='S') { mostrarStatus(); return; }
  if (c=='m' || c=='M') { mostrarMapa(); return; }
  if (c=='w' || c=='W') { mostrarRede(); return; }
  if (c=='i' || c=='I') {
    if(!pcaInicializada){Serial.println("PCA nao inicializada: manutencao; somente habilitacao explicita abre I2C.");return;}
    bool ok = testarACKPCA();
    if (!ok) travarPorFalhaPCA();
    Serial.println(ok ? "PCA 0x40 responde" : "PCA 0x40 nao responde");
    return;
  }
  if (c=='h' || c=='H') { mostrarAjuda(); return; }
  Resultado r = executarComando(c);
  if (!r.ok) {
    Serial.print("COMANDO REJEITADO: "); Serial.println(r.mensagem);
  } else {
    Serial.print("OK: "); Serial.println(r.mensagem);
  }
}

void setup() {
  // Inibir saídas ANTES de inicializar barramento e rede.
  digitalWrite(GPIO_PCA_OE, HIGH);
  pinMode(GPIO_PCA_OE, OUTPUT);
  bloquearOE();
  iniciarLedBoot();  // depois de inibir a PCA: pisca 10 s no boot, sem bloquear
  Serial.begin(115200);

  // Manutencao: sem abrir I2C/inicializar PCA. Rede e OTA independentes.
  zerarEstadoEixos();

  if (strcmp(OTA_SENHA, "TROQUE_POR_UMA_SENHA_OTA_FORTE") != 0 &&
      strlen(OTA_SENHA) >= 12) {
    otaPermitido = true;
    prepararOTA();
  } else Serial.println("OTA desativada: configurar senha OTA com 12+ caracteres.");

  if (strcmp(TOKEN_API, "COLOQUE_TOKEN_API_FORTE_AQUI") != 0 &&
      strlen(TOKEN_API) >= 16) apiTokenConfigurado = true;
  else Serial.println("POST HTTP bloqueado: configurar TOKEN_API com 16+ caracteres.");

  prepararHTTP();
  iniciarRede();
  mostrarAjuda();
  Serial.println("PRONTO: manutencao sem I2C/PWM. Habilitacao conjunta dos seis canais pelo painel.");
}

void loop() {
  uint32_t agora = millis();
  vigiarPCA(agora);
  cuidarRede(agora);
  // Mesmo com OTA ativo, status da rede e processamento OTA continuam.
  if (bloqueadoOTA || otaEmAndamento) return;
  uint8_t contagem = 0;
  while (Serial.available() > 0 && contagem < 16) {
    processarSerial((char)Serial.read());
    ++contagem;
  }
  cuidarBancada(millis()); // substitui apenas o produtor de rampas nesta bancada
  observarDiagnosticoTronco();
}

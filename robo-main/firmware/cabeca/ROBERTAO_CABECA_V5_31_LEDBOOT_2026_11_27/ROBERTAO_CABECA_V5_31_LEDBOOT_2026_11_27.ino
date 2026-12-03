/*
  ROBERTAO V5.26-TEMPOS-GLOBAIS-2026-11-19
  Testa direita: GPIO25, referencia119..137/neutro137 preservada.
  PCA CH10: movimento vertical com a calibracao existente.
  Mandibula: PCA CH13,115 fechada/125 centro/160 aberta.
  Rotacao horizontal: PCA CH9,20..90; velocidade geral0..180 graus/s.
  GPIO25 pertence exclusivamente a testa; objeto antigo da mandibula sem attach.
  Restantes canais faciais e protocolos preservados da V5.20.
  Boot em manutencao: sem Wire/PCA, sem attach e sem neutros.
  Ativacao autenticada explicita inicializa os angulos configurados e pode mover.
  Parada/timeout/conexao: mantem ultimas posicoes/PWM; retomada explicita.
  Firmware nao corta potencia nem substitui parada fisica. OTA somente autorizada,
  com fonte externa/PCA inteira e servos desligados; cabeca somente USB.
  Funcoes legadas abaixo permanecem para compatibilidade; a biblioteca de
  expressoes e trajetorias continua no Python/SQLite, nunca nesta flash.
*/

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include "driver/i2s_std.h"
#include <ArduinoOTA.h>
#include <WebServer.h>   // Painel por navegador e API de comandos na rede local.
#include <ESP32Servo.h>  // Servos externos direto nos GPIOs do ESP32
#include <string.h>
#include <esp_ota_ops.h>
#include <esp_system.h>
#include <math.h>
#include "config_local.h"
#include "led_boot.h"

// ====================================================================
// CONFIGURE AQUI A REDE DO ROBERTAO ANTES DA PRIMEIRA GRAVACAO POR USB
// ====================================================================
const char WIFI_SSID[]  = ROBERTAO_WIFI_SSID;   // SSID planejado para o TCC
const char WIFI_SENHA[] = ROBERTAO_WIFI_SENHA;
const char OTA_SENHA[]  = ROBERTAO_OTA_SENHA;
const char OTA_NOME[]   = "robertao-cabeca";
// IP automatico (DHCP). Para IP fixo, prefira reserva de DHCP no roteador.
constexpr uint32_t WIFI_TENTAR_NOVAMENTE_MS = 15000;
// ====================================================================

Adafruit_PWMServoDriver pwm(0x40);
WebServer servidorControle(80); // http://IP_DA_ESP32/

// Parametros NOMINAIS da base original (ESP32Servo attach padrao).
constexpr uint16_t PULSO_0_GRAUS_US = 544;
constexpr uint16_t PULSO_180_GRAUS_US = 2400;
constexpr float FREQUENCIA_SERVO_HZ = 50.0f;
constexpr uint32_t OSCILADOR_PCA_HZ = 25000000UL;
constexpr uint8_t I2C_SDA = 21;
constexpr uint8_t I2C_SCL = 22;

// ====================================================================
// SERVOS EXTERNOS, NAO LIGADOS AO PCA9685
// Estes GPIOs substituem os anteriores 18 (horizontal) e 19 (mandibula).
// SOMENTE a mandibula esta ativa e acompanha as expressoes.
// Rotacoes de cabeca seguem bloqueadas ate calibracao e teste fisico.
// ====================================================================
constexpr uint8_t GPIO_CABECA_HORIZONTAL = 32;
constexpr uint8_t GPIO_CABECA_VERTICAL   = 33;
constexpr uint8_t GPIO_MANDIBULA         = 25; // legado: nunca anexar nem configurar este pino pela mandibula
constexpr uint8_t GPIO_TESTA_DIREITA=25;
constexpr uint8_t CANAL_CABECA_VERTICAL_PCA=10;
constexpr uint8_t CANAL_CABECA_HORIZONTAL_PCA=9;
constexpr uint8_t GPIO_TESTA_ESQUERDA=33;
constexpr uint8_t CANAL_FORA_PCA=255;

// Mandibula habilitada por solicitacao; cabeca permanece desabilitada.
// false = nenhum PWM no pino do servo correspondente.
constexpr bool HABILITAR_CABECA_HORIZONTAL = false;
constexpr bool HABILITAR_CABECA_VERTICAL   = false;
constexpr bool HABILITAR_MANDIBULA         = true;

// Angulos conhecidos do teste separado de video (NAO sao uma nova
// calibracao do eixo vertical nem garantem ausencia de colisao).
constexpr int16_t CABECA_H_MIN_GRAUS = 20;   // janela
constexpr int16_t CABECA_H_MAX_GRAUS = 90;   // neutro
constexpr int16_t CABECA_H_NEUTRO = 90;
// Angulos de COMANDO do teste isolado validado pelo usuario.
constexpr int16_t ANGULO_FECHADA = 115;
constexpr int16_t ANGULO_ABERTA  = 160;
constexpr int16_t ANGULO_METADE  = 125; // reservado, nao usado nas expressoes
constexpr int16_t MANDIBULA_MIN_GRAUS = ANGULO_FECHADA;
constexpr int16_t MANDIBULA_MAX_GRAUS = ANGULO_ABERTA;
constexpr int16_t MANDIBULA_NEUTRA = ANGULO_METADE;

// Vertical calibrado pelo responsavel:0 cima,120 baixo,60 reto.
// GPIO33 legado NAO e anexado pelo executor externo; agora e testa esquerda.
constexpr int16_t CABECA_V_MIN_GRAUS = 0;
constexpr int16_t CABECA_V_MAX_GRAUS = 120;
constexpr int16_t CABECA_V_NEUTRO = 60;

constexpr uint32_t INTERVALO_EXTERNOS_MS = 20;
constexpr int16_t PASSO_EXTERNOS_GRAUS = 1;

// Botões originais, ativos em LOW (GPIO -> botao -> GND).
constexpr uint8_t BOTAO_NEUTRA = 13;
constexpr uint8_t BOTAO_ESPANTADA = 14;
constexpr uint8_t BOTAO_SERIA = 27;
constexpr uint8_t BOTAO_PISCAR = 26;
constexpr uint32_t DEBOUNCE_MS = 40;

// Suavizacao original dos outros 11 servos faciais (PRESERVADA).
constexpr uint32_t INTERVALO_MOVIMENTO_MS = 10;
constexpr uint8_t PASSO_MAXIMO_GRAUS = 2;

// Velocidade INDEPENDENTE das 4 palpebras, inclusive durante piscadas.
// Ajuste gradualmente se necessario; a velocidade fisica depende do servo.
constexpr uint32_t INTERVALO_PALPEBRAS_MS = 5;
constexpr uint8_t PASSO_PALPEBRAS_GRAUS = 5;
constexpr uint32_t TEMPO_PISCADA_FECHADA_MS = 80;

// ====================================================================
// CONTROLE MANUAL PELO MONITOR SERIAL; DEMONSTRACAO AUTOMATICA DESATIVADA.
// Escolha 115200 baud. Preferir "Nova linha"; tambem aceita sem terminador.
// ====================================================================
constexpr uint32_t TEMPO_CONFIRMAR_SERIAL_MS = 200;
constexpr uint8_t MAX_CARACTERES_COMANDO = 8;

// ================================================================
// CALIBRACAO INDIVIDUAL DOS OLHOS - PCA INVERTIDA
// Estes alvos sao CONSERVADORES/PROVISORIOS: confira os sentidos.
// Alterar apenas 1-2 graus por teste e observar os batentes.
// Centros efetivos sao os valores 'neutro' do array servos[]:
// direito H=85 (CH8), V=100 (CH7);
// esquerdo H=70 (CH4), V=90 (CH3).
// ATENCAO: os sentidos na planilha antiga diferem do sketch de
// teste inicial. Aqui usamos os sentidos anotados na PLANILHA:
// H: MENOR = direita, MAIOR = esquerda, em AMBOS os olhos;
// V direito: MAIOR = cima; V esquerdo: MENOR = cima.
// Se um olho se mover ao contrario, INVERTA os alvos daquele eixo.
// ================================================================
constexpr int16_t OLHO_DIR_H_DIREITA  = 69;  // CH8: diminuir -> mais direita (min 67)
constexpr int16_t OLHO_DIR_H_ESQUERDA = 101;  // CH8: aumentar -> mais esquerda (max 103)
constexpr int16_t OLHO_ESQ_H_DIREITA  = 50;  // CH4: diminuir -> mais direita (min 71)
constexpr int16_t OLHO_ESQ_H_ESQUERDA = 93;  // CH4: aumentar -> mais esquerda (max 101)
constexpr int16_t OLHO_DIR_V_CIMA     = 127;  // CH7: aumentar -> mais cima (max 122)
constexpr int16_t OLHO_DIR_V_BAIXO    = 74;  // CH7: diminuir -> mais baixo (min 74)
constexpr int16_t OLHO_ESQ_V_CIMA     = 72;  // CH3: diminuir -> mais cima (min 74)
constexpr int16_t OLHO_ESQ_V_BAIXO    = 116; // CH3: aumentar -> mais baixo (max 113)
// ================================================================


// Verifica em compilacao que todos os alvos de teste estao dentro
// dos limites preservados do firmware V5.4.
static_assert(OLHO_DIR_H_DIREITA >= 67 && OLHO_DIR_H_DIREITA <= 103, "Olho dir H direita fora dos limites");
static_assert(OLHO_DIR_H_ESQUERDA >= 67 && OLHO_DIR_H_ESQUERDA <= 103, "Olho dir H esquerda fora dos limites");
static_assert(OLHO_ESQ_H_DIREITA >= 50 && OLHO_ESQ_H_DIREITA <= 101, "Olho esq H direita fora dos limites");
static_assert(OLHO_ESQ_H_ESQUERDA >= 71 && OLHO_ESQ_H_ESQUERDA <= 101, "Olho esq H esquerda fora dos limites");
static_assert(OLHO_DIR_V_CIMA >= 74 && OLHO_DIR_V_CIMA <= 127, "Olho dir V cima fora dos limites");
static_assert(OLHO_DIR_V_BAIXO >= 74 && OLHO_DIR_V_BAIXO <= 122, "Olho dir V baixo fora dos limites");
static_assert(OLHO_ESQ_V_CIMA >= 72 && OLHO_ESQ_V_CIMA <= 113, "Olho esq V cima fora dos limites");
static_assert(OLHO_ESQ_V_BAIXO >= 74 && OLHO_ESQ_V_BAIXO <= 116, "Olho esq V baixo fora dos limites");

// Novos angulos confirmados como preferidos no teste de piscadas.
// Os limites numericos de 0..50 das palpebras esquerdas foram usados
// naquele teste, mas NAO sao comprovacao de curso mecanico seguro.
constexpr int16_t SUP_ESQ_ABERTA = 5;
constexpr int16_t SUP_ESQ_FECHADA = 50;
constexpr int16_t INF_ESQ_ABERTA = 45;
constexpr int16_t INF_ESQ_FECHADA = 15;
constexpr int16_t SUP_DIR_ABERTA = 30;
constexpr int16_t SUP_DIR_FECHADA = 0;
constexpr int16_t INF_DIR_ABERTA = 10;
constexpr int16_t INF_DIR_FECHADA = 35;

// Posicoes visuais INICIAIS para a expressao seria (ajuste fino no robo).
constexpr int16_t SUP_ESQ_SERIA = 25;
constexpr int16_t INF_ESQ_SERIA = 25;
constexpr int16_t SUP_DIR_SERIA = 17;
constexpr int16_t INF_DIR_SERIA = 25;

// ====================================================================
// MOVIMENTOS A CALIBRAR: BOCHECHAS E LABIO SUPERIOR
// ====================================================================
// -1 = NAO CALIBRADO: comandos 10, 11 e 12 apenas avisam no Serial.
// Quando tiver certeza dos angulos, substitua cada -1 por um valor que
// respeite os limites de cada servo. Nao use valores arbitrarios.
//
// BOCHECHAS: neutro 90 em ambos; limites atuais 66..110.
constexpr int16_t BOCHECHA_ESQ_CIMA  = 66;  // EX.: definir apos teste fisico
constexpr int16_t BOCHECHA_DIR_CIMA  = 110;  // EX.: definir apos teste fisico
constexpr int16_t BOCHECHA_ESQ_BAIXO = 110;  // EX.: definir apos teste fisico
constexpr int16_t BOCHECHA_DIR_BAIXO = 66;  // EX.: definir apos teste fisico
//
// LABIO SUPERIOR: na base atual e FIXO em 5 graus. Nao mover antes de
// confirmar o curso real e verificar se ele nao colide com a mandibula.
// Alterar os TRES valores depois de calibrar (MIN, MAX e CIMA).
constexpr int16_t LABIO_SUP_LIMITE_MIN = 5;  // ainda travado
constexpr int16_t LABIO_SUP_LIMITE_MAX = 15;  // ainda travado
constexpr int16_t LABIO_SUP_CIMA = 10;       // definir apos teste fisico


const int16_t PALPEBRAS_ABERTAS[4] = {
  SUP_ESQ_ABERTA, INF_ESQ_ABERTA, SUP_DIR_ABERTA, INF_DIR_ABERTA
};
const int16_t PALPEBRAS_FECHADAS[4] = {
  SUP_ESQ_FECHADA, INF_ESQ_FECHADA, SUP_DIR_FECHADA, INF_DIR_FECHADA
};
const int16_t PALPEBRAS_SERIAS[4] = {
  SUP_ESQ_SERIA, INF_ESQ_SERIA, SUP_DIR_SERIA, INF_DIR_SERIA
};

enum IndiceServo : uint8_t {
  BOCHECHA_ESQ, BOCHECHA_DIR, SOBRANCELHA_ESQ, SOBRANCELHA_DIR,
  TESTA_ESQ, TESTA_DIR, OLHO_DIR_H, OLHO_DIR_V,
  OLHO_ESQ_H, OLHO_ESQ_V, LABIO_SUP,
  PALP_SUP_ESQ, PALP_INF_ESQ, PALP_SUP_DIR, PALP_INF_DIR,
  TOTAL_SERVOS
};

struct ServoConfig {
  const char *nome;
  uint8_t canal;
  int16_t limiteA;
  int16_t limiteB;
  int16_t neutro;
};

// Angulos/limites dos onze servos originais permanecem da base.
// Palpebras mantem angulos atualizados V5, e SOMENTE os canais foram espelhados.
// CONEXAO: canal novo = 15 - canal antigo (CH2 original livre -> CH13 livre).
const ServoConfig servos[TOTAL_SERVOS] = {
  {"Bochecha esquerda",        15,  66, 110,  90},
  {"Bochecha direita",         14,  66, 110,  90},
  {"Sobrancelha esquerda",     12,  55, 100,  80},
  {"Sobrancelha direita",      11,  50,  95,  75},
  {"Testa esquerda",           10,  84, 105,  84},
  {"Testa direita",            CANAL_FORA_PCA, 119, 137, 137},
  {"Olho direito horizontal",  8,  67, 103,  85},
  {"Olho direito vertical",    7,  74, 127,  100},
  {"Olho esquerdo horizontal",4,  50, 101,  70},
  {"Olho esquerdo vertical",  3, 113,  72, 90},
  {"Labio superior",          0, LABIO_SUP_LIMITE_MIN, LABIO_SUP_LIMITE_MAX, 5},
  {"Palpebra superior esq.",  2,   0,  150, SUP_ESQ_ABERTA},
  {"Palpebra inferior esq.",  1,   0,  100, INF_ESQ_ABERTA},
  {"Palpebra superior dir.",   6,  0,  50, SUP_DIR_ABERTA},
  {"Palpebra inferior dir.",  5,   0,  50, INF_DIR_ABERTA}
};

const uint8_t INDICES_PALPEBRAS[4] = {
  PALP_SUP_ESQ, PALP_INF_ESQ, PALP_SUP_DIR, PALP_INF_DIR
};

enum Expressao : uint8_t { NEUTRA, ESPANTADA, SERIA };
enum EstadoPiscada : uint8_t { SEM_PISCADA, FECHANDO, FECHADO, ABRINDO };
Expressao expressaoAtual = NEUTRA;
EstadoPiscada estadoPiscada = SEM_PISCADA;
uint32_t instanteFechou = 0;
uint32_t ultimaAtualizacao = 0;
uint32_t ultimaAtualizacaoPalpebras = 0;
int16_t posicaoAtual[TOTAL_SERVOS];
int16_t posicaoAlvo[TOTAL_SERVOS];


struct Botao {
  uint8_t pino;
  bool leituraAnterior;
  bool estadoEstavel;
  uint32_t ultimaMudanca;
};
Botao botoes[] = {
  {BOTAO_NEUTRA, HIGH, HIGH, 0},
  {BOTAO_ESPANTADA, HIGH, HIGH, 0},
  {BOTAO_SERIA, HIGH, HIGH, 0},
  {BOTAO_PISCAR, HIGH, HIGH, 0}
};

bool otaIniciado = false;
bool otaEmAndamento = false;
bool wifiHabilitado = false;
bool otaPermitido = false;
bool controleWebIniciado = false;
uint32_t ultimaTentativaWiFi = 0;
// Nao persistir esta liberacao: todo reboot retorna a manutencao.
bool atuadoresHabilitados = false;
bool barramentoPcaAtivo = false;
bool pcaInicializada = false;
constexpr bool BLOQUEAR_MANDIBULA_POR_INCIDENTE = true;
uint32_t pwmInicioSessao = 0;
uint32_t pwmSessao = 0;
bool manualBancadaAtiva = false;
int manualIndice = -1;
uint32_t manualUltimoAlvoEm = 0;
bool sliderPcaAtivo=false;
uint32_t sliderUltimoContato=0,sliderUltimoPasso=0;
uint32_t sliderIntervaloMs=100;
uint32_t pwmDuracaoSessaoMs=60000;
int externoManualIndice=-1;
uint32_t externoManualContato=0,externoManualPasso=0,externoManualIntervaloMs=200;
bool pcaRiscoResidual=false;
bool mandibulaPcaAtiva=false;
bool unificadoAtivo=false,unificadoPausado=false;
int uniVerticalAtual=-1,uniVerticalAlvo=-1;
bool pausarUnificado(const char* motivo);
void cancelarFilaTemporaria();
void restaurarSeguranca();
void pararOutrosUnificados();
void statusUnificado(String &json);
bool mandibulaProtecaoAtiva=false,mandibulaLiberacaoConferida=false;
const char* mandibulaProtecaoMotivo="nenhum";
bool iniciarProtecaoMandibula(const char* motivo);
void adicionarStatusExternos(String &json);
bool desabilitarPwmCabeca(bool tentarBarramento = false);

// Preparacao da arquitetura futura de comandos de IA: os 3 motores externos
// tem limite, alvo e atuacao independente da PCA. Nenhum comando de IA e
// aceito nesta versao. Por padrao nao sao conectados ao PWM.
Servo driverCabecaHorizontal;
Servo driverCabecaVertical;
Servo driverMandibula; // objeto legado sem attach
Servo driverTestaDireita;
Servo driverTestaEsquerda;

enum IndiceExterno : uint8_t { CABECA_HORIZONTAL, CABECA_VERTICAL, MANDIBULA, TOTAL_EXTERNOS };

struct ServoExterno {
  const char* nome;
  Servo* driver;
  uint8_t gpio;
  int16_t minimo;
  int16_t maximo;
  int16_t neutro;
  bool habilitar;
  bool ativo;
  int16_t atual;
  int16_t alvo;
};

ServoExterno externos[TOTAL_EXTERNOS] = {
  {"Cabeca horizontal", &driverCabecaHorizontal, GPIO_CABECA_HORIZONTAL,
    CABECA_H_MIN_GRAUS, CABECA_H_MAX_GRAUS, CABECA_H_NEUTRO,
    HABILITAR_CABECA_HORIZONTAL, false, CABECA_H_NEUTRO, CABECA_H_NEUTRO},
  {"Cabeca vertical", &driverCabecaVertical, GPIO_CABECA_VERTICAL,
    CABECA_V_MIN_GRAUS, CABECA_V_MAX_GRAUS, CABECA_V_NEUTRO,
    HABILITAR_CABECA_VERTICAL, false, CABECA_V_NEUTRO, CABECA_V_NEUTRO},
  {"Mandibula", &driverMandibula, GPIO_MANDIBULA,
    MANDIBULA_MIN_GRAUS, MANDIBULA_MAX_GRAUS, MANDIBULA_NEUTRA,
    HABILITAR_MANDIBULA, false, MANDIBULA_NEUTRA, MANDIBULA_NEUTRA}
};

uint32_t ultimaAtualizacaoExternos = 0;

bool calibracaoExternaValida(const ServoExterno &s) {
  return s.minimo >= 0 && s.maximo <= 180 &&
         s.minimo <= s.maximo &&
         s.neutro >= s.minimo && s.neutro <= s.maximo;
}

void inicializarServosExternos() {
  if (!atuadoresHabilitados) return;
  for (uint8_t i = 0; i < TOTAL_EXTERNOS; ++i) {
    ServoExterno &s = externos[i];
    if (i == MANDIBULA) {
      if (s.driver->attached()) s.driver->detach();
      s.ativo = false;
      // GPIO25 agora pertence exclusivamente a testa direita.
      Serial.println("MANDIBULA BLOQUEADA: nao conectar PWM automaticamente.");
      continue;
    }
    if (&s == &externos[CABECA_HORIZONTAL] || !s.habilitar) {
      Serial.print("Servo externo desativado: ");
      Serial.println(s.nome);
      continue;
    }
    if (!calibracaoExternaValida(s)) {
      Serial.print("BLOQUEADO: servo sem limites calibrados: ");
      Serial.println(s.nome);
      continue;
    }
    // CUIDADO: attach() ja pode emitir um pulso; write() em seguida
    // solicita o neutro. Testar SEM carga e com desligamento acessivel.
    s.driver->setPeriodHertz(50);
    s.driver->attach(s.gpio, PULSO_0_GRAUS_US, PULSO_180_GRAUS_US);
    if (!s.driver->attached()) {
      Serial.print("Falha ao associar servo no GPIO ");
      Serial.println(s.gpio);
      continue;
    }
    s.driver->write(s.neutro);
    s.atual = s.neutro;
    s.alvo = s.neutro;
    s.ativo = true;
    Serial.print("Servo externo ativo GPIO ");
    Serial.println(s.gpio);
  }
}

// Interfaces para integracao FUTURA. Nao existe comando remoto ativo.
// Retorna false se desabilitado, sem calibracao ou fora dos limites.
bool definirAlvoExterno(IndiceExterno indice, int16_t angulo) {
  if (indice == MANDIBULA && BLOQUEAR_MANDIBULA_POR_INCIDENTE) return false;
  if (!atuadoresHabilitados || otaEmAndamento || indice >= TOTAL_EXTERNOS) return false;
  ServoExterno &s = externos[indice];
  if (!s.ativo || angulo < s.minimo || angulo > s.maximo) return false;
  s.alvo = angulo;
  return true;
}

bool moverCabecaHorizontal(int16_t angulo) {
  return definirAlvoExterno(CABECA_HORIZONTAL, angulo);
}
bool moverCabecaVertical(int16_t angulo) {
  return definirAlvoExterno(CABECA_VERTICAL, angulo);
}
// Mandibula em comando DIRETO, sem suavizacao do firmware.
// A velocidade final depende da velocidade fisica do servo e da fonte.
bool moverMandibula(int16_t angulo) {
  if (BLOQUEAR_MANDIBULA_POR_INCIDENTE) return false;
  if (!atuadoresHabilitados || otaEmAndamento) return false;
  ServoExterno &s = externos[MANDIBULA];
  if (!s.ativo || angulo < s.minimo || angulo > s.maximo) return false;
  s.alvo = angulo;
  s.atual = angulo;
  s.driver->write(angulo);
  return true;
}

void escreverManual(int i,int angulo);

void atualizarServosExternos(uint32_t agora) {
  if (!atuadoresHabilitados || externoManualIndice>=0) return;
  if ((uint32_t)(agora - ultimaAtualizacaoExternos) < INTERVALO_EXTERNOS_MS) return;
  ultimaAtualizacaoExternos = agora;
  for (uint8_t i = 0; i < TOTAL_EXTERNOS; ++i) {
    ServoExterno &s = externos[i];
    if (!s.ativo || s.atual == s.alvo) continue;
    if (s.atual < s.alvo) {
      s.atual = min((int)s.atual + PASSO_EXTERNOS_GRAUS, (int)s.alvo);
    } else {
      s.atual = max((int)s.atual - PASSO_EXTERNOS_GRAUS, (int)s.alvo);
    }
    if (i == CABECA_HORIZONTAL) escreverManual(i, s.atual);
    else s.driver->write(s.atual);
  }
}

int16_t limitarAngulo(uint8_t indice, int16_t desejado) {
  const ServoConfig &s = servos[indice];
  return constrain(desejado, min(s.limiteA, s.limiteB), max(s.limiteA, s.limiteB));
}

uint16_t anguloParaMicros(int16_t angulo) {
  int16_t a = constrain(angulo, 0, 180);
  return (uint16_t)map(a, 0, 180, PULSO_0_GRAUS_US, PULSO_180_GRAUS_US);
}

bool inicializarTestaEsquerda(int inicial){
  if(driverTestaEsquerda.attached())return true;
  driverTestaEsquerda.setPeriodHertz(50);
  driverTestaEsquerda.attach(GPIO_TESTA_ESQUERDA,PULSO_0_GRAUS_US,PULSO_180_GRAUS_US);
  if(driverTestaEsquerda.attached())driverTestaEsquerda.writeMicroseconds(anguloParaMicros(inicial));
  return driverTestaEsquerda.attached();
}
bool inicializarTestaDireita(int inicial){
  if(driverTestaDireita.attached())return true;
  driverTestaDireita.setPeriodHertz(50);
  driverTestaDireita.attach(GPIO_TESTA_DIREITA,PULSO_0_GRAUS_US,PULSO_180_GRAUS_US);
  if(driverTestaDireita.attached())driverTestaDireita.writeMicroseconds(anguloParaMicros(inicial));
  return driverTestaDireita.attached();
}
void escreverCanalFacial(uint8_t indice,int angulo){
  if(!atuadoresHabilitados || indice>=TOTAL_SERVOS)return;
  if(indice==TESTA_ESQ){if(driverTestaEsquerda.attached())driverTestaEsquerda.writeMicroseconds(anguloParaMicros(angulo));return;}
  if(indice==TESTA_DIR){
    if(driverTestaDireita.attached())driverTestaDireita.writeMicroseconds(anguloParaMicros(angulo));
    return;
  }
  const uint8_t canal=servos[indice].canal;
  if(canal>=16 || canal==CANAL_CABECA_VERTICAL_PCA || canal==CANAL_CABECA_HORIZONTAL_PCA)return;
  pwm.writeMicroseconds(canal,anguloParaMicros(angulo));
}
void escreverServo(uint8_t indice, int16_t angulo) {
  if (!atuadoresHabilitados) return;
  escreverCanalFacial(indice,limitarAngulo(indice,angulo));
}

void definirAlvo(uint8_t indice, int16_t angulo) {
  if (!atuadoresHabilitados || otaEmAndamento) return;
  posicaoAlvo[indice] = limitarAngulo(indice, angulo);
}

#include "tracking_olhos.h"
#include "agendamento_tracking.h"
#include "bancada_pca_ids.h"
#include "eventos_bancada.h"
#include "pca_full_off.h"
#include "manutencao.h"
#include "servos_pwm.h"
#include "bancada_h.h"
#include "slider_pca.h"
#include "externos_bancada.h"
#include "unificado.h"

void definirPalpebras(const int16_t valores[4]) {
  for (uint8_t i = 0; i < 4; ++i) {
    definirAlvo(INDICES_PALPEBRAS[i], valores[i]);
  }
}

void restaurarPalpebras() {
  definirPalpebras(expressaoAtual == SERIA ? PALPEBRAS_SERIAS : PALPEBRAS_ABERTAS);
}

// PONTO DE INTEGRACAO FUTURA COM A IA:
// A IA deve solicitar SOMENTE NEUTRA/ESPANTADA/SERIA.
// A autorizacao e a validacao dos comandos remotos ficarao no Python/ESP32.
void aplicarExpressao(Expressao e) {
  if (!atuadoresHabilitados || otaEmAndamento) return;
  expressaoAtual = e;

  for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) {
    definirAlvo(i, servos[i].neutro);
  }

  if (e == ESPANTADA) {
    definirAlvo(SOBRANCELHA_ESQ, 55);
    definirAlvo(SOBRANCELHA_DIR, 95);
    definirAlvo(TESTA_ESQ, 105);
    definirAlvo(TESTA_DIR, 119);
    // Labio superior permanece fixo em 5 graus nesta calibracao.
  } else if (e == SERIA) {
    definirAlvo(SOBRANCELHA_ESQ, 100);
    definirAlvo(SOBRANCELHA_DIR, 50);
  }

  if (estadoPiscada == FECHANDO || estadoPiscada == FECHADO) {
    definirPalpebras(PALPEBRAS_FECHADAS);
  } else {
    restaurarPalpebras();
  }

  // MANDIBULA: aberta e permanece aberta enquanto for ESPANTADA.
  // Nas expressoes NEUTRA e SERIA, fica fechada.
  // Controle direto pelo ESP32 no GPIO25; nao utiliza PCA9685.
  moverMandibula(e == ESPANTADA ? ANGULO_ABERTA : ANGULO_FECHADA);

  Serial.print("Expressao: ");
  Serial.println(e == NEUTRA ? "NEUTRA" : (e == ESPANTADA ? "ESPANTADA" : "SERIA"));
}

void olharCentro() {
  definirAlvo(OLHO_DIR_H, servos[OLHO_DIR_H].neutro);
  definirAlvo(OLHO_ESQ_H, servos[OLHO_ESQ_H].neutro);
  definirAlvo(OLHO_DIR_V, servos[OLHO_DIR_V].neutro);
  definirAlvo(OLHO_ESQ_V, servos[OLHO_ESQ_V].neutro);
}

void olharDireita() {
  definirAlvo(OLHO_DIR_H, OLHO_DIR_H_DIREITA);
  definirAlvo(OLHO_ESQ_H, OLHO_ESQ_H_DIREITA);
  definirAlvo(OLHO_DIR_V, 95);
  definirAlvo(OLHO_ESQ_V, servos[OLHO_ESQ_V].neutro);
}
void olharEsquerda() {
  definirAlvo(OLHO_DIR_H, OLHO_DIR_H_ESQUERDA);
  definirAlvo(OLHO_ESQ_H, OLHO_ESQ_H_ESQUERDA);
  definirAlvo(OLHO_DIR_V, servos[OLHO_DIR_V].neutro);
  definirAlvo(OLHO_ESQ_V, 95);
}
void olharCima() {
  definirAlvo(OLHO_DIR_H, 88);
  definirAlvo(OLHO_ESQ_H, servos[OLHO_ESQ_H].neutro);
  definirAlvo(OLHO_DIR_V, OLHO_DIR_V_CIMA);
  definirAlvo(OLHO_ESQ_V, OLHO_ESQ_V_CIMA);
  int16_t subida = max(
    0,
    (int)OLHO_DIR_V_CIMA - servos[OLHO_DIR_V].neutro
  );
  definirAlvo(SOBRANCELHA_ESQ, servos[SOBRANCELHA_ESQ].neutro - subida);
  definirAlvo(SOBRANCELHA_DIR,servos[SOBRANCELHA_DIR].neutro + subida);
  definirAlvo(PALP_SUP_ESQ, SUP_ESQ_ABERTA - subida);
  definirAlvo(PALP_INF_ESQ, INF_ESQ_ABERTA - subida);
  definirAlvo(PALP_SUP_DIR, SUP_DIR_ABERTA + subida);
  definirAlvo(PALP_INF_DIR, INF_DIR_ABERTA + subida);
}
void olharBaixo() {
  definirAlvo(OLHO_DIR_H, servos[OLHO_DIR_H].neutro);
  definirAlvo(OLHO_ESQ_H, servos[OLHO_ESQ_H].neutro);
  definirAlvo(OLHO_DIR_V, OLHO_DIR_V_BAIXO);
  definirAlvo(OLHO_ESQ_V, OLHO_ESQ_V_BAIXO);
  int16_t descidaDir = max(0, (int)servos[OLHO_DIR_V].neutro - OLHO_DIR_V_BAIXO);
  int16_t descidaEsq = max(0, (int)OLHO_ESQ_V_BAIXO - servos[OLHO_ESQ_V].neutro);
  definirAlvo(SOBRANCELHA_ESQ, servos[SOBRANCELHA_ESQ].neutro - descidaEsq);
  definirAlvo(SOBRANCELHA_DIR, servos[SOBRANCELHA_DIR].neutro + descidaDir);
  definirAlvo(PALP_SUP_ESQ, SUP_ESQ_ABERTA + descidaEsq);
  definirAlvo(PALP_INF_ESQ, INF_ESQ_ABERTA + descidaEsq);
  definirAlvo(PALP_SUP_DIR, SUP_DIR_ABERTA - descidaDir);
  definirAlvo(PALP_INF_DIR, INF_DIR_ABERTA - descidaDir);
}

bool palpebrasNoAlvo() {
  for (uint8_t i = 0; i < 4; ++i) {
    uint8_t s = INDICES_PALPEBRAS[i];
    if (posicaoAtual[s] != posicaoAlvo[s]) return false;
  }
  return true;
}

void iniciarPiscada() {
  if (!atuadoresHabilitados || otaEmAndamento || estadoPiscada != SEM_PISCADA) return;
  estadoPiscada = FECHANDO;
  definirPalpebras(PALPEBRAS_FECHADAS);
  Serial.println("Piscada iniciada");
}

void atualizarPiscada(uint32_t agora) {
  if (estadoPiscada == FECHANDO && palpebrasNoAlvo()) {
    estadoPiscada = FECHADO;
    instanteFechou = agora;
  } else if (estadoPiscada == FECHADO && agora - instanteFechou >= TEMPO_PISCADA_FECHADA_MS) {
    estadoPiscada = ABRINDO;
    restaurarPalpebras();
  } else if (estadoPiscada == ABRINDO && palpebrasNoAlvo()) {
    estadoPiscada = SEM_PISCADA;
    Serial.println("Piscada concluida");
  }
}

// ====================================================================
// COMANDOS PELO MONITOR SERIAL (0..14)
// 0: neutraliza TODOS os servos faciais e a mandibula;
// 1/2: expressoes completas, ja existentes;
// 3..14: movimentos pontuais, mantidos ate novo comando ou reset (0).
// ====================================================================
void imprimirMenuComandos() {
  Serial.println();
  Serial.println("===== ROBERTAO V5.6 - COMANDOS SERIAIS =====");
  Serial.println(" 0  = NEUTRA (reseta TUDO, centraliza olhos, fecha boca)");
  Serial.println(" 1  = ESPANTADA (boca 180)");
  Serial.println(" 2  = BRAVA/SERIA (boca 125)");
  Serial.println(" 3  = OLHOS ESQUERDA");
  Serial.println(" 4  = OLHOS DIREITA");
  Serial.println(" 5  = OLHOS CIMA");
  Serial.println(" 6  = OLHOS BAIXO");
  Serial.println(" 7  = SOBRANCELHAS BAIXO");
  Serial.println(" 8  = SOBRANCELHAS CIMA");
  Serial.println(" 9  = TESTA CURVADA");
  Serial.println(" 10 = BOCHECHAS CIMA (requer calibracao)");
  Serial.println(" 11 = BOCHECHAS BAIXO (requer calibracao)");
  Serial.println(" 12 = BEICO CIMA (requer calibracao)");
  Serial.println(" 13 = MANDIBULA ABERTA (180)");
  Serial.println(" 14 = PISCAR AMBOS OS OLHOS");
  Serial.println("Digite um numero de 0 a 14 e pressione Enviar.");
  Serial.println("Botoes fisicos continuam ativos. Sem ciclo automatico.");
  Serial.println("============================================");
}

// Verifica alvo antes de enviar -1 ou valores fora dos limites.
// Assim canais sem calibracao NAO recebem movimento inesperado.
bool alvoCalibrado(uint8_t indice, int16_t angulo) {
  if (angulo < 0) return false;
  const ServoConfig &s = servos[indice];
  return angulo >= min(s.limiteA, s.limiteB) &&
         angulo <= max(s.limiteA, s.limiteB);
}

void movimentarBochechas(bool paraCima) {
  int16_t esq = paraCima ? BOCHECHA_ESQ_CIMA : BOCHECHA_ESQ_BAIXO;
  int16_t dir = paraCima ? BOCHECHA_DIR_CIMA : BOCHECHA_DIR_BAIXO;
  if (!alvoCalibrado(BOCHECHA_ESQ, esq) || !alvoCalibrado(BOCHECHA_DIR, dir)) {
    Serial.println("Bochechas: BLOQUEADAS. Calibre os dois alvos -1 (66..110 graus). Nada foi movido.");
    return;
  }
  definirAlvo(BOCHECHA_ESQ, esq);
  definirAlvo(BOCHECHA_DIR, dir);
  Serial.println(paraCima ? "Bochechas para cima" : "Bochechas para baixo");
}

void levantarBeico() {
  if (!alvoCalibrado(LABIO_SUP, LABIO_SUP_CIMA)) {
    Serial.println("Beico: BLOQUEADO. Calibre LABIO_SUP_CIMA e limites MIN/MAX (atualmente 5..5).");
    return;
  }
  definirAlvo(LABIO_SUP, LABIO_SUP_CIMA);
  Serial.println("Beico para cima");
}

void executarComando(uint8_t comando) {
  if (manualBancadaAtiva) {
    Serial.println("BANCADA H: sessao reservada a um eixo; comandos faciais bloqueados ate desabilitar PWM.");
    return;
  }
  if (!atuadoresHabilitados) {
    Serial.println("MANUTENCAO: atuadores bloqueados. Wi-Fi e OTA disponiveis sem PCA.");
    return;
  }
  if (otaEmAndamento) {
    Serial.println("OTA em andamento: comando ignorado");
    return;
  }
  desarmarTrackingOlhos("comando_manual");
  Serial.print("Comando recebido: ");
  Serial.println((int)comando);

  switch (comando) {
    case 0:
      // Reset COMPLETO, inclusive durante uma piscada.
      estadoPiscada = SEM_PISCADA;
      aplicarExpressao(NEUTRA);  // redefine os 15 alvos e fecha mandibula
      olharCentro();            // explicito para facilitar a leitura
      Serial.println("Neutra total: olhos centrados, rosto neutro e boca fechada");
      break;
    case 1:
      aplicarExpressao(ESPANTADA);
      break;
    case 2:
      aplicarExpressao(SERIA);
      break;
    case 3:
      olharEsquerda();
      Serial.println("Olhos para esquerda");
      break;
    case 4:
      olharDireita();
      Serial.println("Olhos para direita");
      break;
    case 5:
      olharCima();
      Serial.println("Olhos para cima");
      break;
    case 6:
      olharBaixo();
      Serial.println("Olhos para baixo");
      break;
    case 7:
      // Da expressao SERIA: sobrancelhas visivelmente baixas.
      definirAlvo(SOBRANCELHA_ESQ, 100);
      definirAlvo(SOBRANCELHA_DIR, 60);
      Serial.println("Sobrancelhas para baixo");
      break;
    case 8:
      // Da expressao ESPANTADA: sobrancelhas erguidas.
      definirAlvo(SOBRANCELHA_ESQ, 55);
      definirAlvo(SOBRANCELHA_DIR, 95);
      Serial.println("Sobrancelhas para cima");
      break;
    case 9:
      // Usa a curvatura da testa da expressao ESPANTADA existente.
      definirAlvo(TESTA_ESQ, 105);
      definirAlvo(TESTA_DIR, 119);
      Serial.println("Testa curvada (angulos ja usados na ESPANTADA)");
      break;
    case 10:
      movimentarBochechas(true);
      break;
    case 11:
      movimentarBochechas(false);
      break;
    case 12:
      levantarBeico();
      break;
    case 13:
      if (moverMandibula(ANGULO_ABERTA)) Serial.println("Mandibula aberta: 180");
      else Serial.println("Mandibula nao disponivel");
      break;
    case 14:
      if (estadoPiscada == SEM_PISCADA) iniciarPiscada();
      else Serial.println("Piscada ja em andamento; aguarde a conclusao");
      break;
    default:
      Serial.println("Comando invalido. Use de 0 a 14.");
      break;
  }
}

// ====================================================================
// CONTROLE MANUAL PELO TECLADO, VIA REDE WI-FI (HTTP LOCAL)
// - Porta 80: formulario no navegador (http://IP_DA_ESP32/)
// - POST /api/comando: campo "n" com numero inteiro de 0 a 14.
// - Os mesmos comandos usam executarComando() e TODAS as calibracoes.
// - Sem demo/ciclo automatico. O Monitor Serial USB continua funcionando.
// SEGURANCA: esta interface nao tem autenticacao HTTP. Use somente em
// rede local privada/confiavel; NAO abra a porta 80 no roteador.
// ====================================================================
static const char PAGINA_CONTROLE[] PROGMEM = R"ROBERTAOWEB(
<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Robertao - Controle da cabeca</title>
<style>
 body{font:16px Arial,sans-serif;background:#101820;color:#f5f7fa;margin:0;padding:20px}
 main{max-width:580px;margin:12px auto;background:#1e2b38;border-radius:16px;padding:22px}
 h1{font-size:24px;margin-top:0}p{line-height:1.45}
 input{width:100px;font-size:27px;padding:10px;border-radius:8px;border:0}
 button{font-size:19px;padding:12px 18px;border:0;border-radius:9px;background:#69d4ad;color:#061c16;cursor:pointer}
 #status{min-height:28px;margin:14px 0;font-weight:bold}
 .lista{display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:14px}
 .lista div{padding:7px;border-radius:6px;background:#2a3b49}
 small{color:#b7c8d4}
</style>
</head>
<body><main>
<h1>Robertao - expressoes</h1>
<p>Digite um numero de <strong>0 a 14</strong> e pressione <strong>Enter</strong>.</p>
<form id="formulario">
 <input id="numero" name="n" type="number" min="0" max="14" step="1" value="0" autofocus required>
 <button type="submit">Executar</button>
</form>
<div id="status" role="status">Apos reiniciar, a cabeca inicia em manutencao. Movimentos exigem liberacao.</div>
<div class="lista">
 <div>0 - Neutro</div><div>1 - Espantado</div>
 <div>2 - Bravo/serio</div><div>3 - Olhos esquerda</div>
 <div>4 - Olhos direita</div><div>5 - Olhos cima</div>
 <div>6 - Olhos baixo</div><div>7 - Sobrancelhas baixo</div>
 <div>8 - Sobrancelhas cima</div><div>9 - Testa curvada</div>
 <div>10 - Bochechas cima</div><div>11 - Bochechas baixo</div>
 <div>12 - Beico cima</div><div>13 - Mandibula aberta</div>
 <div>14 - Piscar</div>
</div>
<p><small>Controle local por Wi-Fi. OTA permanece ativo. Para desfazer movimentos: 0.</small></p>
</main>
<script>
const f=document.getElementById('formulario');
const n=document.getElementById('numero');
const s=document.getElementById('status');
f.addEventListener('submit', async (e) => {
 e.preventDefault();
 s.textContent='Enviando...';
 try {
  const r=await fetch('/api/comando',{
   method:'POST',
   headers:{'Content-Type':'application/x-www-form-urlencoded'},
   body:new URLSearchParams({n:n.value}).toString(),cache:'no-store'
  });
  const mensagem=await r.text();
  s.textContent=mensagem;
 } catch(erro) {
  s.textContent='Falha na conexao Wi-Fi com o Robertao.';
 }
 n.focus();n.select();
});
n.focus();n.select();
</script></body></html>
)ROBERTAOWEB";

const char* nomeComandoControle(uint8_t c) {
  static const char* const NOMES[] = {
    "NEUTRO", "ESPANTADO", "BRAVO/SERIO", "OLHOS ESQUERDA",
    "OLHOS DIREITA", "OLHOS CIMA", "OLHOS BAIXO",
    "SOBRANCELHAS BAIXO", "SOBRANCELHAS CIMA", "TESTA CURVADA",
    "BOCHECHAS CIMA", "BOCHECHAS BAIXO", "BEICO CIMA",
    "MANDIBULA ABERTA", "PISCAR"
  };
  return c <= 14 ? NOMES[c] : "INVALIDO";
}

bool extrairComandoHttp(const String &entrada, uint8_t &resultado) {
  // Aceita SOMENTE um numero decimal inteiro valido entre 0 e 14.
  if (entrada.length() < 1 || entrada.length() > 2) return false;
  uint8_t n = 0;
  for (size_t i = 0; i < entrada.length(); ++i) {
    char c = entrada.charAt(i);
    if (c < '0' || c > '9') return false;
    n = (uint8_t)(n * 10 + (c - '0'));
  }
  if (n > 14) return false;
  resultado = n;
  return true;
}

void responderPaginaControle() {
  servidorControle.sendHeader("Cache-Control", "no-store");
  servidorControle.send_P(200, "text/html; charset=UTF-8", PAGINA_CONTROLE);
}

void receberComandoHttp() {
  if (manualBancadaAtiva) {
    servidorControle.send(409, "text/plain", "BANCADA H: eixo reservado.");
    return;
  }
  servidorControle.sendHeader("Cache-Control", "no-store");
  if (!atuadoresHabilitados) {
    servidorControle.send(409, "text/plain; charset=UTF-8", "MANUTENCAO: atuadores bloqueados. Wi-Fi/OTA ativos sem PCA.");
    return;
  }
  if (otaEmAndamento) {
    servidorControle.send(503, "text/plain; charset=UTF-8", "OTA em andamento: comandos bloqueados.");
    return;
  }
  if (!servidorControle.hasArg("n")) {
    servidorControle.send(400, "text/plain; charset=UTF-8", "Informe n=0..14.");
    return;
  }
  uint8_t comando = 0;
  if (!extrairComandoHttp(servidorControle.arg("n"), comando)) {
    servidorControle.send(400, "text/plain; charset=UTF-8", "Comando invalido: use apenas 0 a 14.");
    return;
  }
  if (comando == 14 && estadoPiscada != SEM_PISCADA) {
    servidorControle.send(409, "text/plain; charset=UTF-8", "Piscada ja em andamento.");
    return;
  }
  executarComando(comando);  // A MESMA funcao do Monitor Serial da base calibrada.
  String resposta = "OK | " + String(comando) + " - " + nomeComandoControle(comando);
  servidorControle.send(200, "text/plain; charset=UTF-8", resposta);
}

void configurarServidorControle() {
  configurarTrackingHttp();
  configurarManutencaoHttp();
  configurarServosPwmHttp();
  configurarBancadaHHttp();
  servidorControle.on("/api/bancada/eventos", HTTP_GET, responderEventosBancada);
  servidorControle.on("/api/bancada/pca/slider", HTTP_POST, receberSliderPca);
  servidorControle.on("/api/externos/controle", HTTP_POST, receberExternoManual);
  servidorControle.on("/api/manual/controle",HTTP_POST,receberUnificado);
  servidorControle.on("/", HTTP_GET, responderPaginaControle);
  servidorControle.on("/api/comando", HTTP_POST, receberComandoHttp);
  servidorControle.onNotFound([]() {
    servidorControle.send(404, "text/plain; charset=UTF-8", "Rota inexistente. Acesse /.");
  });
}

void cuidarServidorControle() {
  if (!wifiHabilitado || WiFi.status() != WL_CONNECTED) {
    if (controleWebIniciado) {
      servidorControle.stop();
      controleWebIniciado = false;
      Serial.println("Controle web pausado: Wi-Fi indisponivel.");
    }
    return;
  }
  if (!controleWebIniciado) {
    servidorControle.begin();
    controleWebIniciado = true;
    Serial.print("CONTROLE POR TECLADO: http://");
    Serial.println(WiFi.localIP());
  }
  if (!otaEmAndamento) servidorControle.handleClient();
}

// Acumula caracteres: entende 10..14 como UM comando, nao como 1 e 0.
// Aceita NOVA LINHA, CR, CRLF e "Sem terminacao" (timeout 200 ms).
char bufferComando[MAX_CARACTERES_COMANDO + 1] = {0};
uint8_t tamanhoComando = 0;
bool comandoMuitoLongo = false;
uint32_t ultimoCaractereMs = 0;

void concluirComandoSerial() {
  if (tamanhoComando == 0 && !comandoMuitoLongo) return;

  if (comandoMuitoLongo) {
    Serial.println("Entrada muito longa. Digite somente 0..14.");
  } else {
    // Permite espacos ao redor, mas NAO interpreta letras nem varios comandos juntos.
    uint8_t inicio = 0;
    while (inicio < tamanhoComando && bufferComando[inicio] == ' ') ++inicio;
    uint8_t fim = tamanhoComando;
    while (fim > inicio && bufferComando[fim - 1] == ' ') --fim;

    int numero = 0;
    bool valido = (inicio < fim);
    for (uint8_t i = inicio; i < fim; ++i) {
      char c = bufferComando[i];
      if (c < '0' || c > '9') { valido = false; break; }
      numero = numero * 10 + (c - '0');
      if (numero > 14) { valido = false; break; }
    }
    if (valido) executarComando((uint8_t)numero);
    else Serial.println("Entrada invalida. Envie apenas um numero entre 0 e 14.");
  }

  tamanhoComando = 0;
  comandoMuitoLongo = false;
  bufferComando[0] = '\0';
}

void lerComandoSerial(uint32_t agora) {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n') {
      concluirComandoSerial();
      continue;
    }
    if (tamanhoComando < MAX_CARACTERES_COMANDO) {
      bufferComando[tamanhoComando++] = c;
      bufferComando[tamanhoComando] = '\0';
    } else {
      comandoMuitoLongo = true;
    }
    ultimoCaractereMs = agora;
  }
  if ((tamanhoComando > 0 || comandoMuitoLongo) &&
      (uint32_t)(agora - ultimoCaractereMs) >= TEMPO_CONFIRMAR_SERIAL_MS) {
    concluirComandoSerial();
  }
}

void atualizarMovimentos(uint32_t agora) {
  if (!atuadoresHabilitados || !pcaInicializada) return;
  if(unificadoPausado)return;
  if(unificadoAtivo){cuidarUnificado(agora);return;}
  if (sliderPcaAtivo) { cuidarSliderPca(agora); return; }
  // Dois cronometros independentes: nao aceleramos os outros servos.
  bool moverRosto = (uint32_t)(agora - ultimaAtualizacao) >= INTERVALO_MOVIMENTO_MS;
  bool moverPalpebras = (uint32_t)(agora - ultimaAtualizacaoPalpebras) >= INTERVALO_PALPEBRAS_MS;
  bool moverOlhosTracking = trackingArmado &&
      (uint32_t)(agora - ultimaAtualizacaoTracking) >= TRACKING_PASSO_MS;
  if (!moverRosto && !moverPalpebras && !moverOlhosTracking) return;

  if (moverRosto) ultimaAtualizacao = agora;
  if (moverPalpebras) ultimaAtualizacaoPalpebras = agora;
  if (moverOlhosTracking) ultimaAtualizacaoTracking = agora;

  for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) {
    const bool ehPalpebra =
        (i == PALP_SUP_ESQ || i == PALP_INF_ESQ ||
         i == PALP_SUP_DIR || i == PALP_INF_DIR);

    bool ehOlhoTracking = trackingArmado && (i == OLHO_DIR_H || i == OLHO_ESQ_H);
    if (!movimentoServoPermitido(ehOlhoTracking, ehPalpebra, moverOlhosTracking,
                                moverRosto, moverPalpebras)) continue;
    const int16_t passo = ehOlhoTracking ? 1 : (ehPalpebra ? PASSO_PALPEBRAS_GRAUS : PASSO_MAXIMO_GRAUS);

    int16_t atual = posicaoAtual[i];
    int16_t alvo = posicaoAlvo[i];
    if (atual == alvo) continue;

    if (atual < alvo) {
      int16_t proximo = atual + passo;
      atual = (proximo > alvo) ? alvo : proximo;
    } else {
      int16_t proximo = atual - passo;
      atual = (proximo < alvo) ? alvo : proximo;
    }
    escreverServo(i, atual);
    posicaoAtual[i] = atual;
  }
}

bool pressionado(Botao &b, uint32_t agora) {
  bool leitura = digitalRead(b.pino);
  if (leitura != b.leituraAnterior) b.ultimaMudanca = agora;
  b.leituraAnterior = leitura;
  if (agora - b.ultimaMudanca < DEBOUNCE_MS) return false;
  if (leitura == b.estadoEstavel) return false;
  b.estadoEstavel = leitura;
  return b.estadoEstavel == LOW;
}

#include "microfone_inmp441.h"

void configurarOTA() {
  ArduinoOTA.setHostname(OTA_NOME);
  ArduinoOTA.setPassword(OTA_SENHA);
  // Se habilitada nesta versao, tenta FULL-OFF e entra em manutencao.
  // Sem PCA acessivel o resultado continua desconhecido; nao e E-STOP.
  ArduinoOTA.onStart([]() {
    microfonePararOta();
    entrarManutencao("ota");
    otaEmAndamento = true;
    Serial.println("OTA iniciada em manutencao; conferir status PWM, sem corte de 5V");
  });
  ArduinoOTA.onEnd([]() {
    Serial.println("OTA concluida: reiniciando a ESP32");
  });
  ArduinoOTA.onError([](ota_error_t error) {
    Serial.print("Erro OTA, codigo: ");
    Serial.println((int)error);
    // Mantem manutencao mesmo se OTA falhar; nao retoma movimentos sozinho.
    otaEmAndamento = false;microfoneAposFalhaOta();
  });
}

void iniciarWiFi() {
  if (strcmp(WIFI_SENHA, "COLOQUE_A_SENHA_DO_WIFI_AQUI") == 0) {
    Serial.println("Wi-Fi nao configurado: edite WIFI_SENHA antes da gravacao USB.");
    return;
  }
  wifiHabilitado = true;
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(OTA_NOME);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_SENHA);
  ultimaTentativaWiFi = millis();
  Serial.print("Wi-Fi: conectando a ");
  Serial.println(WIFI_SSID);
}

void cuidarWiFiEOta(uint32_t agora) {
  if (!wifiHabilitado) return;
  if (WiFi.status() != WL_CONNECTED) {
    if (otaIniciado) {
      ArduinoOTA.end();
      otaIniciado = false;
      otaEmAndamento = false;  // cancela congelamento se a rede cair no OTA
      Serial.println("Wi-Fi desconectado. Botoes locais permanecem ativos.");
    }
    if ((uint32_t)(agora - ultimaTentativaWiFi) >= WIFI_TENTAR_NOVAMENTE_MS) {
      ultimaTentativaWiFi = agora;
      WiFi.reconnect();
      Serial.println("Tentando reconectar ao Wi-Fi...");
    }
    return;
  }

  if (!otaPermitido) return;

  if (!otaIniciado) {
    ArduinoOTA.begin();
    otaIniciado = true;
    Serial.print("OTA pronta | IP: ");
    Serial.println(WiFi.localIP());
    Serial.print("Nome: ");
    Serial.println(OTA_NOME);
  }

  if(!atuadoresHabilitados || otaEmAndamento)ArduinoOTA.handle();
}

void setup() {
  iniciarLedBoot();  // pisca 10 s no boot, sem bloquear
  Serial.begin(115200);
  // Botoes fisicos removidos: GPIO13/14/27 exclusivos do INMP441.
  // Somente referencias em RAM. Nenhum I2C/PWM ou primeiro attach no boot.
  for (uint8_t i = 0; i < TOTAL_SERVOS; ++i) {
    posicaoAtual[i] = limitarAngulo(i, servos[i].neutro);
    posicaoAlvo[i] = posicaoAtual[i];
  }
  entrarManutencao("boot_sem_atuadores");
  registrarEventoBancada("boot_manutencao");

  if (strcmp(OTA_SENHA, "TROQUE_POR_UMA_SENHA_OTA_FORTE") == 0 ||
      strlen(OTA_SENHA) < 12) {
    Serial.println("OTA DESATIVADA: defina uma senha OTA diferente e com 12+ caracteres.");
  } else {
    otaPermitido = true;
    configurarOTA();
  }
  configurarServidorControle();
  configurarMicrofoneHttp();
  iniciarWiFi();
  Serial.println("Robertao V5.30:18 eixos + INMP441; boot sem PWM e microfone desligado");
  imprimirMenuComandos();
  Serial.println("MANUTENCAO: PCA pode permanecer sem VCC e V+. Nenhum neutro foi enviado.");
}

void loop() {
  uint32_t agora = millis();

  cuidarSessaoPwm(agora);
  cuidarSliderPca(millis());
  cuidarUnificado(millis());
  cuidarExternoManual(millis());
  cuidarTrackingOlhos(agora);
  // Mantem a conexao OTA sem bloquear o controle local quando nao ha Wi-Fi.
  cuidarWiFiEOta(agora);
  cuidarServidorControle();  // Recebe comandos do navegador ou Python sem USB.

  if (otaEmAndamento) return;  // nao mover durante gravacao de firmware

  // Comandos manuais do Serial e botoes originais.
  lerComandoSerial(agora);
  if (!atuadoresHabilitados) return;

  // HTTP pode ter atualizado o instante de armamento depois de 'agora'.
  atualizarMovimentos(millis());
  atualizarPiscada(agora);
  atualizarServosExternos(agora);
}

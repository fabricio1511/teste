# INMP441 na ESP32 da cabeca — 23/11/2026

Estado: **V5.28-INMP441 instalada por OTA autorizada e verificada em3 leituras**, app1/0x150000/VALID, commit-fonte41fd2e9. Mesmo FastAPI/porta3000,314 testes offlinePASS. Transporte digital:47 blocos recebidos, sem erro/perda, todos zeros. O usuario esclareceu depois que o INMP441 ainda NAO esta conectado: captacao fisica de voz PENDENTE, sem diagnostico de defeito. Microfone parado ao final; cabeca em manutencao, PCA/atuadores inativos, comandos de servo0/sessao0. Nenhum movimento, acesso serial, Whisper/Qwen/TTS ou gravacao real de voz. Calibracao integral revisao21 preservada. Gate liberar_microfone=true somente apos verificar a instalacao.

## Hardware e pinagem

Fonte historica consultada: somente secaoESP-05 do Markdown indicado pelo usuario, firmwareINMP441_V4/PCM16 mono16kHz. Antigo ESP de audio separado .22 usavaBCLK26/WS25/SD33. Esses pinos hoje conflitam, respectivamente, com botao de piscar/testa direita/testa esquerda da cabeca. O responsavel escolheu integrar no mesmo ESP32 da cabeca .107/MACF4:2D:C9:71:87:5C.

| INMP441 | ESP32 cabeca |
| --- | --- |
| VDD/VCC |3V3 da ESP32, nunca5V/8V |
| GND | GND da ESP32 |
| SCK/BCLK |GPIO18 |
| WS/LRCLK |GPIO19 |
| SD |GPIO34, somente entrada |
| L/R |GND/canalLEFT |

GPIO18/19/34 nao sao utilizados pelos atuadores/botoes/PCA no firmware instaladoV5.27. PCA21/22, testaD25/testaE33, rotacaoH32 e verticalCH10 preservados. GPIO34 nao tem pull-up/pull-down interno. O fabricante recomenda100kohm SD->GND e desacoplamento100nF VDD->GND, caso o modulo nao os incorpore. CHIPEN, se exposto no modulo, deve ficar em3V3; nao confundir a pinagem do chip encapsulado com a serigrafia do breakout. Deixar o furo acustico livre e fios curtos.

Referencias primarias: [TDK INMP441](https://invensense.tdk.com/wp-content/uploads/2015/02/INMP441.pdf), [GPIO ESP32](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/peripherals/gpio.html). Sem alteracao de pinagem em bracos/tronco/camera.

## Captura e modos

DriverI2S standard da core3.3.12, I2S0/Philips/32bits estereo para garantir64BCLK por frame; extrai somenteLEFT, comL/R noGND. Preserva algoritmo historico: deslocamento16bits, filtroDC x-anteriorX+0.995*anteriorY, ganho2, saturacaoPCM16.1024 amostras mono por bloco, fila16,4 blocos/POST8192bytes (~256ms),16000Hz mono16bitLE no servidor.

Captura e HTTP em tarefas separadas, leituraI2S100ms, conexaoHTTP300ms/leitura600ms. A tarefa principal de servos nao faz POST de audio; fila limitada, contagem de perdas/erros e nenhum reenvio de bloco. Driver/task/fila sao criados somente ao iniciar audio explicitamente. FalhaI2S retorna erro, nao trava o boot ou OTA. Microfone OFF em todo boot; iniciar/consultar audio nao inicializa PCA nem habilita servo. OTA pausa captura, desabilitaI2S e nao retoma sozinha depois de falha.

- Diagnostico: envia para /audio_diagnostico, no mesmo FastAPI/porta3000. Token privado da cabeca+origem107+identificador boot:sessao, limite8192bytes e PCM par. RAM guarda somente ultimos10s; nao chamaWhisper/Qwen/Piper/TTS nem salva audio em disco. Encerrar invalida a sessao para blocos tardios; amostra fica emRAM ate novo teste/reinicio.
- Conversa: enviaPCM ao /audio_chunk ja existente. Segmentacao/Whisper/Qwen/vozPC/JBL e anti-loopTTS preservados, sem alterar o Python principal. Flags de comandos/trackingUDP permanecemFalse. Conversa somente por acao explicita; ouvir amostra de teste nao ativa conversa.
- Parar: encerra captura e invalida a geracao. Um POST/resposta de conversa ja iniciado pode terminar; nao significa cancelamento retroativo de audio ja recebido. Nao altera PWM nem sinais dos servos.

Endpoints ESP autenticados:GET/api/audio/status e POST/api/audio/controle. Boot/comando_id e sessao de audio independentes de pwmSessao/ultimo_comando dos servos. Backend validaMAC/versao/pinos/formato; ACK perdido cancela confirmacao e nao repete comandos automaticamente.

## Painel e seguranca

Dashboard:Consultar microfone,Testar captacao sem conversa,Ativar conversa,Parar microfone,Ouvir amostra. MostraRMS/pico/saturacao/capturados/POSTs/perdas e recepcao real do teste. WAV inline16kHz/mono16bit comCache-Control:no-store. Os botoes usam CSRF e cliente local; o receptor embarcado usa token/IP/sessao em vez doCSRF de navegador. Nao existe segundo servidor. Uma respostaI2S ou POST recebido nao prova microfone ligado corretamente; validar a voz gravada e variacao do nivel.

O limiar de fala existente continuaRMS3500, silencio final900ms, duracao minima700ms. Nao houve ajuste automatico de ganho/limiares. Amostra sintetica isolada confirmou RMS0 para silencio e4000 para alternancia+/-4000 sem enviar POST ao servidor real. A funcao RMS foi extraida porAST para nao importar o cerebro nem dispararWhisper/TTS no teste.

## Validacao

Baseline303PASS; final314PASS incluindo PCM/WAV, memoria limitada, nonce/geracao/blocos tardios, tipos/pinagem, autenticacao/CSRF/origem/tamanho, ausencia de comandos a servos/conversa no diagnostico e controle18eixos na nova versao. NavegadorV8 exercita botoes sem chamadas fisicas. CompilacaoArduino core3.3.12 e esptool image-infoPASS; cabe no slot1310720. RAM estatica73600bytes; consumo/estabilidade sob carga real ainda nao medidos.

Mesmo servidor recarregadoPID27336/0.0.0.0:3000. Health/painel/asset/OpenAPI/status HTTP200; WAV409 antes de receber dados, esperado. Audio real recebido0 nesta preparacao. Calibracao completa permanece identica/revisao21; principal robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py preserva SHA256 aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1. Backups de modulos/configuracao privada/SQLite em backups_locais/20261123_inmp441, ignoradosGit. Evidencia2026-11-23_microfone_inmp441_preparacao.json.

## Instalacao e teste pelo painel

OTA autorizada e concluida: app1/0x150000, substituiV5.26, preservaV5.27/app0 para retorno autorizado com a mesma ligacao dos servos; bootloader/tabela/NVS/SPIFFS e backups preservados. ESP alimentada por5V externos, semUSB; PCA inteira e todos os servos, inclusive fonte8V, desligados conforme confirmado. RetornoV5.27 deixa o microfone sem funcao. Manifesto e evidencia2026-11-23_microfone_v528_instalado_sem_modulo.json registram resultado. A evidencia de preparacao e historica.

Para montar, desligar tambem a ESP32 antes de conectar os fios; depois alimentar ESP e microfone3V3. No primeiro teste manter PCA inteira e todas as fontes de servos desligadas. Nao precisa habilitar a cabeca ou liberar servos para usar o audio.

1. Abrir http://127.0.0.1:3000/painel neste PC, com o PC na rede RoboSenai4AT e o mesmo servidor funcionando. Se os botoes nao aparecerem, Ctrl+F5.
2. Dashboard -> Microfone INMP441 na cabeca -> Consultar microfone.
3. Testar captacao sem conversa -> confirmar. Falar perto do modulo por alguns segundos; observar RMS/pico variando e POSTs OK crescendo. Esse teste nao aciona Whisper/Qwen/voz ou motores.
4. Parar microfone. O teste manual continua ate esse clique; nao ha parada automatica em15s no painel. O limite15s era da captura executada pelo agente.
5. Ouvir amostra de teste -> Play no reprodutor. Ficam os ultimos10s apenas emRAM; novo teste/reinicio do servidor substitui/apaga a amostra. A amostra atual e silencio do teste sem modulo: iniciar um novo teste apos montar.
6. Depois de ouvir voz inteligivel, opcionalmente Ativar conversa para enviar ao fluxo existente Whisper/Qwen/vozPC. Falar mais de700ms e fazer pausa; Parar microfone encerra captacao. Qwen/Ollama e saida de voz do PC precisam estar operacionais para responder; nao sao necessarios para o diagnostico de captacao.

Captacao real/inteligibilidade/reconhecimento de fala e coexistencia com servos energizados NAO TESTADOS. Transporte com zeros nao comprova microfone, nem indica defeito quando o modulo esta ausente. Nao houve ajuste de limiares/ganho ou novo teste apos o esclarecimento do usuario.

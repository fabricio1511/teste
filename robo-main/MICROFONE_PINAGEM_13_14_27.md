> INSTALADA E VERIFICADA: OTA V5.29 autorizada concluida, app0/0x10000 VALID em3 consultas; V5.28/app1 preservada. Mesmo FastAPI recarregadoPID30632, painel/health/asset/statusHTTP200. MicrofoneOFF/blocos0/comandos0; PCA/servos inativos. Principal Python preservado. Nenhuma escrita de calibracao pelo agente; SQLite atual revisao34 difere do backup historico21 nas rotacoes dos bracos, sem restauracao ou sobrescrita. Captacao real pendente: nao executada nesta instalacao. Notas de preparacao abaixo sao historicas.

# Microfone no lado13/12/14/26/27 da ESP32

Preparado em23/11/2026, NAO INSTALADO: V5.29-MIC131427-2026-11-23. Usuario confirmou que nao existem mais botoes fisicos e pediu mover a ligacao para esse lado da placa.

INMP441: VDD3V3, GND comum, SCK/BCLK GPIO13, WS GPIO14, SD GPIO27, L/R GND. GPIO12/26 nao usados pelo microfone. Desligar ESP32 antes de mudar fios. Nao alimentar microfone em5V/8V.

V5.28 usa18/19/34 e permanece instalada ate nova OTA autorizada. Nova versao remove configuracaoINPUT_PULLUP e polling dos quatro botoes antigos: pinos13/14/27 passam a ser exclusivos do I2S. Funcoes antigas de botoes permanecem inativas para preservar referencia; comandos seriais/HTTP continuam. Mapa/angulos dos18 servos, PCA, mandibula e velocidade preservados. DriverI2S, formatoPCM e fluxoWhisper/Qwen inalterados.

Backend aceita ambas versoes e exige pinagem correspondente a cada uma, impedindo misturar mapas. UI passa a mostrar pinagem retornada pelo dispositivo.316 testes offlinePASS, incluindo remocao do polling/setup dos botoes e rejeicao de pinagem incorreta. Captacao real pendente da montagem; usuario esclareceu que modulo ainda nao estava conectado no testeV5.28. Nao repetir captura automaticamente.

OTA planejada: somente cabeca192.168.3.107/MACF4:2D:C9:71:87:5C/3232; revalidar identidade/slot/hash. app0/0x10000 substituiV5.27, preservaV5.28/app1 e backups; bootloader/tabela/NVS/SPIFFS preservados, selecaoOTA atualizada. Reboot em manutencao/microfoneOFF/semPCA/attach. RetornoV5.28 exige restaurar pinagem18/19/34 para audio; servos nao mudam. Alimentacao ESP5V externos semUSB, PCA inteira e todos servos inclusive8V desligados. Nenhum upload, reset, captura ou comando de motor nesta preparacao. Recarregar mesmo FastAPI apos atualizacao autorizada, sem outro servidor.

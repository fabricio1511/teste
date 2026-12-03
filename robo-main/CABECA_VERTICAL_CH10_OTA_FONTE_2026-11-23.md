# Vertical CH10 e OTA pela fonte — 23/11/2026

Estado atual: **cabecaV5.27 e troncoV6.6 instalados por OTA autorizada, com ESP32 nos5V externos e semUSB, verificados em manutencao**.303 testes offline PASS da preparacao; nenhum movimento enviado pelo agente. BracosV7.3/V6.2 ja instalados suportam OTA/boot sem PCA; CAM esquerdaV4.1 tambem tem OTA e envio de imagens intacto. As secoes abaixo registram a preparacao anterior as autorizacoes; resultado completo ao final.

## Ligacao confirmada pelo responsavel

- Vertical da cabeca: somente sinal na PCA CH10, fonte propria **8V**, GND comum, isolada da barraV+ da PCA. Responsavel corrigiu9V para8V e confirmou o mesmo RDS5180 de80kg.
- Testa esquerda: sinalGPIO33, alimentacao pela PCA; CH10 deixa de comandar testa esquerda. GPIO33 fica reservado a essa testa, inclusive para qualquer integracao futura de audio.
- Testa direitaGPIO25, rotacao horizontalGPIO32, mandibulaCH13 e todos os demais canais/angulos/pulsos preservados. CH9 continua sem uso pelo vertical. Sinais anteriores do vertical e da testa no CH10 desconectados conforme confirmacao.

## Controle principal

Vertical passa a ser o18o eixo do controle unificado, indice17/pescoco_v, com0 cima/120 baixo/60 reta. Usa os sliders principais e a velocidade geral0-180 graus/s, sem nova bancada, amplitude, relogio ou controle de potencia proprio. Primeira habilitacao do usuario pode mover os18 eixos aos iniciais salvos; vertical inicial60. Tempos gerais existentes continuam governando a sessao; suspensao global sem prazo tambem funciona na nova versao. Nenhum temporizador novo ou alteracao da preferencia global pelo agente.

Pulsos nominais da cabeca544-2400us, PCA25MHz/50Hz mantidos; vertical0/60/120 corresponde nominalmente544/1162/1781us, sem alegar posicao fisica medida. Interpolacao mantem fracao por eixo, ate4 escritas/orcamento5ms e atendimento da rede. Biblioteca/poses no Python, somente estado/alvos temporarios na ESP32.

V5.27-VERTICAL10 anuncia unificado.api7 e mapa completo: testa_dGPIO25, testa_eGPIO33, pescoco_vPCA10/calibrado. Backend confere versao/mapa e usa18 eixos apenas nessa versao; versoes anteriores continuam com17 e rejeitam vertical antes dePOST. As rotas antigas e calibracoes historicas nao foram reescritas. DriversGPIO25/33 sao desanexados e deixadosLOW em manutencao; GPIO33 nao e usado como driver vertical pelo executor novo. Cancelar sinais tambem abrange o novo canal por FULL-OFF16 e a nova testa por detach/LOW.

Com ligacao nova confirmada, gates fisicos da cabeca foram bloqueados com backup local; flag de migracao impede habilitar versao antiga na pinagem nova. Restaurar os gates anteriores somente apos autorizar/instalar/verificarV5.27, sem enviar habilitacao ou alvos pelo agente. Retorno aV5.26 exige rever/restaurar a ligacaoCH10/testa esquerda antes de alimentar servos; a flag de migracao bloqueia a versao antiga.

Calibracao real: snapshot anterior revisao20; salva revisao21 com os quatro campos do vertical0/120/60/60. Comparacao integral: todos os outros39 servos identicos ao backup. Campos antigos nulos do vertical nao substituem a nova calibracao. Catalogo preserva hash historico para nao invalidar automaticamente sequencias salvas. Expressoes existentes permanecem com suas juntas atuais; nao foi adicionado movimento vertical automatico as expressoes.

## OTA sem USB

Os firmwares nao dependem deUSB para Wi-Fi/OTA: Serial nao bloqueia o boot, e a inicializacao de rede nao exige PCA. Bracos e tronco ja tem esse comportamento; nao precisam de novos binarios apenas por mudar a origem dos5V. CabecaV5.27 tambem so atende OTA sem sessao de atuadores habilitada. Nenhum canal de servos e ativado para descobrir/atualizar placas.

Procedimento solicitado: desligar fontes de **todos** os servos (inclusive8V separados do vertical) e PCA inteira(VCC e V+); alimentar somente a ESP32 pela fonte5V, semUSB simultaneo; iniciar/reiniciar a ESP32 nessas condicoes para boot em manutencao; consultar MAC/versao/slot e entao realizar OTA autenticada3232 apos autorizacao. Se uma sessao estava ativa e a PCA ja foi desligada, nao tratar falha de FULL-OFF como cancelamento confirmado; iniciar em manutencao antes da OTA. Nao se trata de corte de potencia por software e nao houve medicao de retorno/alimentacao nesta tarefa.

Nao houve tentativa deOTA, descoberta que inicie upload, acesso serial ou reset por ferramenta. Ultimas consultas dos membros ficaram indisponiveis; causa nao determinada. Validacao fisica da origem5V externa/boot/OTA fica pendente da preparacao do responsavel. A camera ja possui servicoOTA separado da captura, sem necessidade de alterar envioJPEG.

## Validacao e implantacao

Baseline294PASS. Final303PASS:17 eixos legados preservados,18 novas calibracoes/indice17, angulos0/60/120 e rejeicao121, velocidade compartilhada, lote atomico, mapa antigo rejeitado, gates de migracao, tempos globais, slider emV8, boot/manutencao/OTA semUSB inspecionados. CompilacaoArduino core3.3.12 e esptool image-info PASS. Testes com mocks/inspecao nao comprovam mecanica nem tensao.

Mesmo FastAPI recarregado, sem modificar o arquivo principal; painel/assets/joints/catalogo/health HTTP200. SHA256 do principal permanece aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1. Backups de configuracao privada/modulos/SQLite em backups_locais/20261123_vertical_ch10, ignoradosGit. Evidencias em2026-11-23_vertical_ch10_preparacao.json e2026-11-23_vertical_ch10_ota_auditoria.json. Nenhuma alteracao nas senhas ou protocolos dos outros membros.

Manifesto cabeca: firmware/cabeca/manifesto_v527_vertical10.json, com hash/tamanho/fontes. Planejado app0/0x10000 substituiV5.25; preservaV5.26/app1 e backups anteriores, bootloader/tabela/NVS/SPIFFS; selecaoOTA atualizada pelo SDK. Slot1310720 e identidade serao reconferidos antes de upload especificamente autorizado. TroncoV6.6 mantem hash aa441741ca5697b965ef8f2472d51aa053795e5a3aadbb75358c1ebdbc40fa04, destino planejado app1/0x150000 substituiV6.4 e preservaV6.5/app0, backups seletivos existentes (sem dump integral concluido). Nova condicao de energia para ambos: ESP somente5V externos, semUSB; fontes dos servos e PCA inteira desligadas.


## Resultado das OTAs pela fonte externa

O responsavel autorizou especificamente cabecaV5.27/hash709b4d841c853156ac6624c55f3e3e18bec0daca72a6229f5f8e83fd7f7325c5 e troncoV6.6/hashaa441741ca5697b965ef8f2472d51aa053795e5a3aadbb75358c1ebdbc40fa04. Confirmou cada ESP32 apenas nos5V externos, semUSB, PCA inteira e todas as fontes de servos desligadas, inclusive8V do vertical. Nao houve leitura eletrica pelo agente: origem/condicao da alimentacao confirmada pelo responsavel.

Antes de cada envio: hash/tamanho/fontes/token, MAC/versao anterior/slot/capacidades e manutencao sem PCA/atuadores/sessao/comandos reconferidos. Ambos responderam pela LAN192.168.3.10; espota oficial retornou0. Nao houve abertura de serial nem gravacaoUSB.

Cabeca:3paresGET confirmaramV5.27/app0 executado e selecionado/0x10000/SDK2VALID, unificadoAPI7/mapaGPIO25+GPIO33/verticalCH10,18 posicoes, vertical-1, manutencao/PCA nao inicializada/atuadoresOFF/comando0/sessao0/semfila. Referencias emRAM dos outros eixos nao comprovam posicao fisica. V5.26/app1 fica para retorno autorizado com revisao da ligacao.

Tronco:3GETs confirmaramV6.6/app1/0x150000/API4/modopadrao/limites_configuraveis_api1, sem PCA/armado/ativo/comando/sessao e seis eixos-1. Firmware inicia comOE bloqueado; nivel eletrico deOE nao foi medido nem e exposto no JSON. V6.5/app0 fica para retorno autorizado. Backups seletivos preservados, sem novo dump integral4MB.

ProcedimentoOTA escreve app inativo e selecao peloSDK; nao houve releitura independente de bootloader/tabela/NVS/SPIFFS/apps anteriores apos o envio. Nao executar rollback automaticamente.

Apos confirmar a nova cabeca, flags de liberacao fisica foram restauradas aos valores do backup, mantendo bloqueio_migracao_vertical_ch10=true para impedir versao antiga na ligacao nova. Apenas flags locais, sem habilitar servos. POSTs Conectar do painel, com sessao/CSRF, fizeram somente consultas: cabeca can_control_head_unified/can_disable_all_pwm=true/head_mapping_pending=false/18eixos; tronco can_control/standard_mode=true/velocidade0-180/limitesconfiguraveis1. Ambos ainda em manutencao/comando0. Calibracao integral permanece na revisao21, identica ao snapshot apos configurar o vertical. PrincipalPython no mesmoSHA256.

Nenhum alvo, habilitacao, neutro, expressao, pausa, cancelamentoPWM ou alteracao dos temporizadores enviado pelo agente. Teste fisico dos novos movimentos permanece para o operador. Atualizar paginaCtrl+F5, restaurar alimentacoes normais semUSB, Conectar/Liberar explicitamente; o primeiroLiberar pode mover os18 iniciais salvos, inclusivevertical60. Servo vertical fica somente com sinalCH10/GNDcomum e8V separado da barraPCA.

Evidencias:2026-11-23_cabeca_v527_instalacao.json,2026-11-23_tronco_v66_instalacao.json e2026-11-23_vertical_ch10_painel_instalado.json em evidencias_testes; manifestos atualizados. OTAs dos bracos pela fonte externa nao foram repetidas: suporte foi inspecionado no codigo e as versoes ja haviam sido instaladas porOTA anteriormente.

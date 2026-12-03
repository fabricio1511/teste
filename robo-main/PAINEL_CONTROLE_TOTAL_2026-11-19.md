# Controle normal e tempos gerais — 19/11/2026

## Interface

Retirada toda a interface de amplitude/eixo de bancada do tronco, inclusive desconectado. A conexão oferece Conectar tronco, Liberar os servos e Desligar sinais. Uma liberação atende aos seis canais; o editor mostra os sliders nos limites calibrados e velocidade própria 0–180 graus/s. 0 significa comando direto sem rampa, como na cabeça; não é uma velocidade física medida. Simular/carregar/salvar não envia movimento.

As calibrações foram agrupadas em Cabeça, Tronco, Braço esquerdo e Braço direito, com grupos expansíveis. Campos e banco anteriores preservados. Ângulos, canais, pulsos e osciladores não foram alterados. Tronco continua com CH0/1 120–180; CH2/3 90–180; CH4 105–150; CH5 0–180, centros180/180/180/180/129/95. Cabeça mantém mandíbulaCH13 e testaGPIO25/rotaçãoGPIO32; vertical não calibrado continua bloqueado.

## Tempos para todo o painel

Na aba com senha existem dois ajustes gerais: usar limite por falta de comunicação e usar prazo de habilitação dos servos. O primeiro controla tanto heartbeat quanto perda de Wi-Fi. O segundo controla a expiração da sessão PWM. Não alteram limites mecânicos, falhas PCA, autenticação, manutenção no boot, cancelamento de sinais ou parada manual.

Preferência versionada em SQLite, ao lado do banco existente (`*_tempos.sqlite3`), usando o mesmo FastAPI. Padrão inicial: os dois limites ativos. Salvar exige senha, CSRF, origem local e confirmação; grava a preferência e tenta aplicar uma vez por membro integrado, sem habilitar, retomar ou enviar ângulos. Cabeça e tronco recebem o mesmo conjunto de flags. Respostas parciais ficam visíveis por membro; não há afirmação de confirmação global se uma placa estiver desconectada ou incompatível. Braços ainda sem transporte físico aparecem como não integrados; a política compartilhada deve ser ligada ao futuro adaptador antes da liberação desses membros.

Não há renovação automática da preferência por heartbeat. No reinício da ESP32, os limites voltam ativos em manutenção. A preferência salva é reaplicada somente na próxima liberação explícita pelo usuário; a liberação falha se a política escolhida não puder ser confirmada. Sair da área restrita não restaura os tempos. Restaurar todos os tempos também informa membros pendentes; não consegue alterar remotamente uma placa inacessível. Nenhuma rotina habilita ou retoma servos por causa de salvar/restaurar configuração. A política não permite comandar uma placa sem rede nem esconder erros reais de transporte.

## Firmwares instalados apos autorizacao especifica

- Tronco V6.5-CONTROLE-TOTAL-2026-11-19: acrescenta velocidade0 direta. Demais faixas, protocolo e manutenção da V6.4 preservados. Destino planejado app0/0x10000, substituiV6.3; preservaV6.4/app1. V6.4 instalada continua permitindo controle conjunto1–180; escolher0 informa atualização necessária, sem converter silenciosamente para outra velocidade.
- Cabeça V5.26-TEMPOS-GLOBAIS-2026-11-19: acrescenta exceção explicitamente sem prazo e restauração; preserva exceções antigas15/30/60s. Destino planejado app1/0x150000, substituiV5.23; preservaV5.25/app0. V5.25 não é tratada como capaz de suspender indefinidamente os tempos. API unificada6/segurança2, identidade/mapa conferidos no Python.

Ambos compilados com core3.3.12 e slot1.310.720bytes. Manifestos contêm tamanho e SHA-256. As duas gravacoes foram autorizadas e concluidas; nenhum comando aos motores foi enviado. Upload exige aprovação específica, identificação/slot atual reconferidos e fontes/PCA inteira/servos desligados, placa alvo somente USB, sem fonte/USB simultâneos. Reboot em manutenção. Há backups anteriores e versões de retorno; tronco sem dump integral4MB concluído.

## Validação e retorno

Baseline238 testes. Suite atual246 testes Python/FastAPI/V8 passando: política compartilhada, opções independentes, senha/CSRF, ausência de autoativação, falha parcial, ACK perdido sem repetição, persistência/revisão, boot de placa, incompatibilidade de firmware, velocidade0 e agrupamento das calibrações. Testes antigos da interface de amplitude foram substituídos pelos requisitos atuais; regressão do backend de bancada legado permanece. Compilação real dos dois firmwares passou. Comportamento físico destas versões pendente de upload e validação supervisionada.

Branch `painel-controle-total`, referência anterior `5b4b63f`; cópia em `backups_locais/20261119_controle_total`. Servidor principal, Qwen, áudio e câmera intactos. Para reverter interface, usar arquivos versionados da referência, preservando bases locais; para firmware, selecionar a imagem anterior somente após conferir slot/identidade e desenergizar motores. Não executar rollback automático.

## Instalacao real em19/11/2026

Tronco V6.5 instalado porUSB na placa MAC28:05:A5:30:D1:34. Uma transferencia integral e um bloco posterior sofreram interrupcoes da serial. A selecao antiga permaneceu intacta durante a recuperacao: seis blocos128KiB verificados a115200 e os dois restantes a57600; depois o digest da imagem completa foi conferido no dispositivo. Somente entao foi escrito/verificado o setor0xE000/seq5, selecionando app0. V6.4/app1 e setor0xF000 tiveram digest reconferido apos a gravacao. Boot serial e API confirmaram manutencao, sessao0/comando0, seis canais sem alvos, nenhuma falha PCA travada e velocidade0-180 disponivel no painel. Evidencia: evidencias_testes/2026-11-19_tronco_v65_instalacao.json.

Cabeca identificada porUSB apos troca pelo cabo de dados do tronco; leitura doMAC e backup de particoes/NVS/otadata, sem gravacaoUSB. Boot restaurou a conexao a192.168.3.107; V5.25/app0 emmanutencao foi confirmada antes daOTA. V5.26 enviada pelo utilitario oficialArduinoOTA, retorno0. A primeira chamada do auxiliar parou antes de enviar o convite por falta de inicializacao da variavelTIMEOUT; a chamada corrigida usou os parametros oficiais. Apos boot: app1/0x150000, OTAestadoVALID2, APIunificada6, seguranca2, atuadoresdesabilitados, sessao0/comando0. Painel reconheceu os controles conjuntos e cancelamentoPWM. V5.25/app0 preservada. Evidencia: evidencias_testes/2026-11-19_cabeca_v526_instalacao.json.

Apos as duas instalacoes, todos os temporizadores estao ativos por padrao. Nao foram aplicadas excecoes, habilitacoes, alvos ou movimentos para testar. Fonte externa, PCAinteira e servos permaneceram desligados conforme confirmacao do responsavel. Para usar alimentacao normal, retirarUSB antes; atualizar o painel comCtrl+F5 e liberar manualmente. A primeira habilitacao pode mover aos iniciais configurados.

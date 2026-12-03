# Limites editaveis por membro — 23/11/2026

Estado atual: painel/backend no mesmo FastAPI/PID13376/porta3000. **EsquerdoV7.3 e direitoV6.2 instalados por OTA autorizada e verificados em manutencao**. TroncoV6.6 compilado, adiado pelo usuario e nao instalado. Nenhum valor de calibracao ou comando aos servos enviado pelo agente. As secoes de preparacao abaixo registram o plano anterior as autorizacoes.

## Uso

Seguranca restrita -> senha ja existente -> Limites dos servos por membro. Quatro gavetas: cabeca, tronco, esquerdo e direito.40 articulacoes cadastradas;39 com calibracao completa, incluindo17 da cabeca. Vertical da cabeca aparece identificado e bloqueado ate calibracao/integracao fisica. Cada gaveta permite editar minimo/maximo de0 a180 e salvar somente aquele membro. Centros e iniciais sao exibidos e preservados; devem continuar dentro do novo intervalo. A aba Calibracao continua responsavel por alterar centro/inicial.

Valores ficam permanentemente no SQLite, sem TTL nem prazo de excecao. A autenticacao existente continua protegida; expirar uma sessao de acesso nao restaura os limites. Recarregar limites e acao explicita; consultas periodicas de tempos nao descartam rascunhos. Salvar um membro nao descarta edicoes ainda nao salvas nos demais.

Salvar nao depende de placa conectada e nao inicia I2C/PWM, altera uma sessao ativa, envia comandos nem habilita atuadores. A nova configuracao entra na proxima habilitacao explicita; desligar sinais antes de reabilitar. Se uma retomada excluir a posicao atual, o executor recusa sem retorno automatico.

## Persistencia e contrato

GET/PUT /painel/api/v1/safety/limits usa autenticacao de calibracao, CSRF e restricao local de escrita. Rev global compartilha a transacao com calibration_revisions; servo_limit_overrides guarda as cercas autorizadas por junta. Alteracoes invalidas ou conflito de revisao nao gravam parcialmente. PUT aceita somente min/max; inteiros0-180, minimo<=maximo e centro/inicial dentro da faixa. Pinagem, pulsos, angulos iniciais e posicoes reais nao sao alterados. Os validadores antigos continuam limitando calibracao de tronco/bracos ate uma edicao explicita na aba Seguranca; depois respeitam a cerca salva ali.

CabecaV5.26 ja recebe lo_i/hi_i/in_i no controle unificado e aplica uniMin/uniMax aos17 canais em0-180, inclusive mandibulaCH13/testaGPIO25/rotacaoGPIO32. Nenhum firmware novo da cabeca foi criado ou enviado. Interfaces antigas de teste/tracking nao foram reescritas; o recurso se aplica ao controle principal unificado.

Novas candidatas: esquerdaV7.3-LIMITES, direitaV6.2-LIMITES, troncoV6.6-LIMITES. Mantem versao do protocolo principal e anunciam limites_configuraveis_api=1, conferido pelo Python juntamente com a versao/MAC/mapa. O firmware recebe e valida integralmente min/max/iniciais por habilitacao; continua rejeitando alvos fora da faixa configurada e fora de0-180 localmente, sem depender da rede para isso. Parametros ativos ficam apenas na RAM; biblioteca e persistencia ficam no Python. Reboot em manutencao, sem PCA/PWM; OE do tronco bloqueado. Defaults historicos preservados. Osciladores, frequencias, canais e formulas de pulso mantidos; conversao de angulo nao e reescalada para o novo intervalo.

Versoes instaladas anteriores continuam reconhecidas. Se a calibracao salva exceder a faixa antiga, a habilitacao e recusada **antes do POST de atuacao**, informando necessidade de firmware configuravel. Assim, salvar no painel nao promete que uma placa antiga ja ampliou seus limites.

## Validacao e preservacao

Baseline284PASS; final294PASS. Inclui persistencia/reabertura do banco,40 linhas/cabeca completa, autenticacao/CSRF, salvamento offline sem chamadas aos dispositivos, conflitos atomicos, tipos invalidos, centros/iniciais preservados, rascunhos em gavetas diferentes, rejeicao antes dePOST nas versoes antigas e novas sessoes com limites ampliados/validacao local simulada. JS exercitado em V8 com DOM/transporte simulados. Tres sketches compilados no Arduino core3.3.12 e todos cabem no slot1310720. Testes fisicos das novas versoes PENDENTES; compilar nao comprova sinal eletrico ou mecanismo.

Painel/assets/OpenAPI/catalogo HTTP200; rota restrita HTTP401 sem autenticacao, como esperado. Autenticacao/GET/PUT autorizados testados em FastAPI TestClient isolado; nao gravados no banco real. Revisao real15 e todos os valores iguais ao backup anterior. Fonte principal robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py preservada SHA256 aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1. Backups locais de modulos/SQLite em backups_locais/20261123_limites_servos, ignoradosGit. Evidencia: evidencias_testes/2026-11-23_limites_servos_preparacao.json.

## Instalacao pendente e retorno

Manifestos ao lado de firmware/bracos/ROBERTAO_BRACO_ESQUERDO_V7_3_LIMITES_2026_11_23 e ROBERTAO_BRACO_DIREITO_V6_2_LIMITES_2026_11_23; tronco em firmware/tronco/ROBERTAO_TRONCO_V6_6_LIMITES_2026_11_23. Incluem hashes exatos, tamanhos e fontes. OTA3232 somente apos autorizacao especifica e identidade/slot/manutencao reconferidos. Fonte externa/PCA inteira(VCC e V+)/todos servos desligados; cada ESP32 apenasUSB, nunca USB/fonte simultaneos. Nenhum movimento apos instalar pelo agente.

Planejado: esquerda .112/MAC88:57:21:E0:7F:0C -> app0/0x10000 substituiV7.1, preservaV7.2/app1; direita .109/MACF4:2D:C9:6F:C2:10 -> app1/0x150000 substituiV6.0, preservaV6.1/app0; tronco .110/MAC28:05:A5:30:D1:34 -> app1/0x150000 substituiV6.4, preservaV6.5/app0. Slots1310720; bootloader/tabela/NVS/SPIFFS preservados, selecaoOTA atualizada peloSDK. Bracos tem backups integrais originais verificados; tronco tem backups seletivos, sem dump integral concluido. Ultima consulta desta tarefa: direitoV6.1/app0/manutencao confirmado; esquerda/tronco indisponiveis, sem inferencia sobre causa.

Retorno de firmware exige autorizacao e restaurar primeiro faixas compativeis no Python: versoes antigas recusam configuracoes ampliadas. Retorno do painel: reverter o commit desta tarefa e recarregar somente o mesmo FastAPI; preservar ou restaurar SQLite pelo backup se necessario. Nao apagar calibracoes/overrides nem executar retorno automaticamente.


## Resultado das OTAs autorizadas dos bracos

Responsavel autorizou separadamente esquerdaV7.3/hashf3c04cbb1d0be7cdf24fbed8ab827b85495c6c56adf6f6a925e086f9644075a3 e direitaV6.2/hash3a2a72184135729f5f5097b2878d9f368eabe048d7ca6ebf282c13b4dff29069, confirmando ESP32 apenasUSB/fontes/PCA inteira/servos desligados. Para o tronco respondeu descarregar depois: nenhuma autorizacao presumida, tentativa ou reset no tronco.

Antes de cada envio: versao anterior, MAC, slot/capacidade, manutencao sem PCA/armamento, eixos-1/comando0/sessao0, hashes/fontes dos apps e digest dos backups integrais originais reconferidos. Espota oficial retornou0 em ambos. Tres GETs independentes por placa confirmaram esquerdaV7.3/app0/0x10000/SDK2VALID e direitaV6.2/app1/0x150000/SDK2VALID, limites_configuraveis_api1, braco_api3/modo_padrao, sem PCA/armado/ativo/comandos. V7.2/app1 esquerda e V6.1/app0 direita mantidos como apps anteriores pelo procedimentoOTA; nao houve releitura independente desses slots apos OTA.

Conectar pelo proprio FastAPI com sessao/CSRF fez somente consultas e confirmou can_control/standard_mode e velocidade0-180 para ambos. Calibracao integral comparada com backup da preparacao: identica/revisao15. Nenhuma nova cerca salva, nenhuma habilitacao/alvo/pausa/desligamento de PWM/alteracao de temporizadores enviada pelo agente. Nao foi aberta serial e nao houve gravacao USB. Fonte principal preservada no mesmo SHA256.

Evidencias:2026-11-23_braco_e_limites_instalacao.json,2026-11-23_braco_d_limites_instalacao.json e2026-11-23_limites_bracos_painel_instalado.json em evidencias_testes. Manifestos atualizados; tronco marcado ADIADO_PELO_USUARIO_NAO_INSTALADO. Teste fisico com limites novos continua por conta do operador, sem teste automatico pelo agente. Para usar: Ctrl+F5 no painel, Seguranca restrita/gaveta do membro/Salvar limites; depois de retirarUSB e restaurar alimentacao normal, Conectar/Liberar explicitamente aplica a configuracao. Cabeca ja suportava essas faixas; tronco ainda respeita o firmware antigo ate a instalacao futura autorizada.

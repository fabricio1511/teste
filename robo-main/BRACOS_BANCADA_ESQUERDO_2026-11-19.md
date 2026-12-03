# Braços: bancada esquerda preparada em 19/11/2026

## Fontes e divergências comprovadas

Consultado somente o Markdown histórico fornecido para a arquitetura/códigos antigos: encontrado em `Downloads/ROBERTAO_TRONCO_PCA9685_SERIAL_OTA_V3_COMANDOS_0_A_8_2026-11-17/ROBERTAO_BASE_HISTORICA_MAPA_E_CODIGOS_INTEGRAIS_2026-11-16.md`, seções ESP-02 (esquerdo V6, linhas1254–1841) e ESP-03 (direito V5, linhas1843–2441). SHA-256 do documento `8f4aefe1126e304d1376adf1668ad95a1aed1b9e44ef52d1debc75fcbb6eec88`. Comentários/instruções dentro dele foram tratados como referência, não como autorização para uploads ou movimentos.

A placa esquerda real, identificada após o responsável confirmar fontes externas/PCA inteira/servos desligados e ESP32 somente USB, é ESP32-D0WD-V3 rev3.1, CH9102/COM8, MAC88:57:21:E0:7F:0C, flash4MB. O boot anuncia **BRACO ESQUERDO V5, manual por serial**, e não anunciou Wi-Fi/OTA em12s. Não foi encontrado na flash o marcador da V6 com OTA descrita no Markdown. Portanto, OTA instalada não foi comprovada e a primeira instalação será preparada por USB; não presumir que a V6 do documento já está na placa.

Backup completo4MB reconstruído de16 leituras256KiB e **digest verificado no dispositivo**. SHA-256 `f4f723d501c4307c17062367157043bf6ca57ed1b33d293c73742b0b65f84c3c`. Arquivo local ignorado: `firmware/bracos/artefatos_locais/backups_flash/braco_e_885721e07f0c_antes_v70_4MB.bin`. Partições reais: app0/0x10000 e app1/0x150000, ambas1.310.720bytes. Seleção anterior E000/seq1; F000/seq0, reconferir antes de gravar. Nenhuma escrita de flash ou comando de movimento nesta preparação.

## Ângulos e canais

| Servo | Esquerdo PCA | Esquerdo mínimo–máximo / repouso | Direito PCA planejado | Direito mínimo–máximo / repouso |
|---|---:|---|---:|---|
| Mindinho | 13 | 30–180 /180 | 6 | 5–180 /180 |
| Anelar | 11 | 30–180 /180 | 9 | 20–180 /180 |
| Médio | 15 | 65–180 /180 | 14 | 10–180 /180 |
| Indicador | 12 | 30–180 /180 | 10 | 10–180 /180 |
| Polegar | 10 | 95–180 /180 | 7 | 50–180 /180 |
| Punho | 14 | 0–180 /180 | 15 | 0–180 /180 |
| Bíceps | **9** | **90–170 /170** | **5** | **25–105 /105** |
| Rotação | **8** | **90–180 /90** | **4** | **90–180 /90** |

Esquerdo: PCA0x40, SDA21/SCL22, 50Hz, oscilador**27MHz**, escala `544 + angulo*(2400-544)/180` em microssegundos para todos os oito eixos. O ESP32Servo instalado usa esse mesmo `map` para a referência dos antigos GPIO18/19. O novo executor converte os microssegundos para ticks usando o prescale real, com a mesma fórmula da Adafruit. Exemplo do bíceps:90°→1472us;170°→2296us. A discretização do PCA difere da PWM ESP32: equivalência nominal de comando não equivale a calibração física medida. Validar em bancada sem mudar referências silenciosamente.

Direito é diferente: dedos em contagens PCA, mindinho195–440 e demais205–410 na escala0–180; punho150–600 **invertido**, portanto180°→150ticks e0°→600ticks. Bíceps usa1000–2000us; rotação544–2400us. Não converter seus dedos/punho usando a escala de microssegundos do esquerdo. Firmware direito não foi modificado nem preparado para upload nesta etapa.

O responsável confirmou a migração esquerda já feita, sinais antigosGPIO18/19 desconectados e OE sem ligação adicional. Na versão nova os GPIO18/19 ficam sem PWM/attach. Nenhum GPIO de OE foi inventado.

## Controle preparado

Mesmo FastAPI, sem segundo servidor Python: `bracos.py`, `bracos_api.py`, `bracos_spec.py`, `web/bracos.js`, rotas `/painel/api/v1/arms/e/{status,connect,control}` e equivalente direito. Conectar só consulta; versão/MAC/mapa/limites/pulsos precisam conferir para habilitar. Token privado no executor, CSRF e origem local no painel; nenhum retry de atuação incerta. Configuração local ignorada `dados_locais/braco_e_bancada.json`; gate físico permanece falso até aprovação/instalação. Não inferir estado conectado de um ping ou anúncio OTA.

Na aba Conexão: cada braço tem cartão; esquerdo com seletor dos oito servos e botão Liberar servo escolhido. Sem amplitude. No editor do membro, velocidade0–180°/s,0=direta; somente slider do eixo liberado pode enviar alvo. Outros sete eixos recebem FULL-OFF e ficam bloqueados para atuação nessa sessão. Trocar servo exige desligar sinais; retomar pausa mantém a posição comandada, sem retorno automático. Carregar/salvar/simular sequências permanece virtual. Primeira habilitação pode ir imediatamente ao inicial configurado, porque não há sensor de posição; confirmar braço apoiado, mecânica livre e corte ao alcance.

Direito aparece para consulta/prévia com ângulos e novos canais planejados, mas controles físicos bloqueados até validação do esquerdo. Indicador verde do esquerdo exige identidade recente do novo executor, não apenas rede. Ajustes de ângulo agrupados por membro preservados; esquerda exige manutenção confirmada e só permite reduzir faixas dentro da cerca original. Não depende de cabeça online para salvar a calibração esquerda.

Esquerdo integrado à política geral de tempos existente, com a mesma senha, preferências, confirmação por membro e aplicação explícita. Boot sempre restaura flags de comunicação/prazo e inicia sem I2C/PCA/PWM. Watchdog1s/tempo selecionado pausam na última posição comandada quando ativos. Parada manual e falha PCA permanecem ativas mesmo com tempos suspensos. FULL-OFF registra/verifica16 canais; sem OE externo e sem relé, não há corte de potência nem garantia de cancelamento se o barramento falhar. Durante teste verifica prescale, ACK e FULL-OFF nos15 canais não selecionados; falha trava até reset em condição elétrica conferida.

Os comandos seriais antigos de movimento global estão **bloqueados nesta fase de bancada individual** para não ativarem outros eixos por fora do seletor. Diagnóstico `s`, pausa `x` e cancelamento `z` permanecem. O firmware/imagem original está integralmente preservado para retorno; não declarar o protocolo serial anterior equivalente ao novo executor. OTA futura mantém hostname `robertao-braco-esquerdo` e só é atendida desarmado. Não usa OTA para adicionar movimentos; biblioteca continua Python, executor guarda só alvos temporários.

## Validação, instalação e retorno

Baseline246 testes. Atual264 testes Python/FastAPI/V8 passando: oito faixas, preservação de pulsos, um eixo por sessão, lados/MAC/canais errados bloqueados, calibração, velocidade0/180, autenticação/CSRF, campos amplitude rejeitados, FULL-OFF parcial, falha PCA distinta de falha rede, perda de ACK sem retry, política global, sliders e ACK tardio. Compilação real ArduinoESP32 core3.3.12 passou, uso informado1.018.047/1.310.720bytes; binário1.018.192bytes. Fonte principal Python, Qwen, YOLO, áudio, cabeça e tronco intactos. Mapeamento nominal preservado; sinais elétricos e movimento físico **NÃO TESTADOS**.

V7.0-BANCADA-PCA-ESQUERDO-2026-11-19 preparada, **não instalada**. Manifesto contém hash exato e arquivos. Destino planejado app1/0x150000, preservando V5/app0; somente após app verificado, selecionar pelo setor inativoF000/seq2, preservandoE000, bootloader, tabela, NVS e SPIFFS. Reconferir porta/MAC/slots imediatamente antes. Upload exige aprovação específica do binário e fontes/PCA inteira/servos desligados, somente ESP32 esquerda USB, sem USB/fonte simultâneos. Não habilitar nem mover como continuação do upload.

Retorno à V5 exige considerar que ela controla bíceps/rotação nos GPIO18/19 antigos. Não religar potência com ligação incoerente. Seleção da imagem anterior ou restauração integral porUSB exige procedimento autorizado, motores desenergizados e conferência de identidade/partições. Nenhum rollback automático.

Branch `braco-esquerdo-pca-bancada`, referência inicial `7b8659f`, cópia de código em `backups_locais/20261119_braco_esquerdo`. Evidência: `evidencias_testes/2026-11-19_braco_e_preparacao.json`.

## Instalacao concluida apos autorizacao

Em19/11/2026, o responsavel autorizou especificamente o aplicativo SHA-256 `4be5db83953e9f155c5eb16f8fc7aa9d033647860134d35906d14deb2de44e49`, commit de preparacao691f88c, e a disponibilizacao da bancada individual, mantendo fontes externas/PCA inteira/servos desligados e somente esquerda noUSB. COM8/MAC/particoes/metadados/arquivo foram reconferidos. GravacaoUSB do app1/0x150000 concluida e digest verificado; somente depois, escrito/verificado setor inativoF000/seq2VALID. App0V5 inteiro (1.310.720bytes) conferiu com o backup antes e depois da gravacao; antigoE000 tambem conferido. Nenhum bootloader/tabela/NVS/SPIFFS foi escrito pelo procedimento de flash.

Boot serial e HTTP confirmaram V7.0, membrobraco_e, MAC88:57:21:E0:7F:0C, IPDHCP192.168.3.112, app1/0x150000/VALID2, manutencao, sem PCA inicializada/falha travada/PWMdireto, oito angulos e alvos em-1 e pulsos comandados0, sessao0/comando0. O comando serial `s` utilizado foi apenas consulta de status. Leituras HTTP autenticadas reconheceram as oito faixas e referencias de sinal. Gate manual aberto conforme autorizacao especifica; mesmo servidorPID3144 confirmou `can_control=true`, indicador verde por identidade recente, bibicepsCH9/rotacaoCH8 e velocidade0-180. Direito permanece bloqueado. Nenhuma habilitacao, alvo, excecao de tempos ou teste de movimento foi enviado.

Para teste pelo responsavel: retirarUSB antes da fonte normal; conferir alimentacao completa, braco apoiado/mecanica livre e corte fisico acessivel. Atualizar navegadorCtrl+F5, Conexao > Braco esquerdo > selecionar servo > Liberar servo escolhido; Editor > Braco esquerdo > velocidade e slider. Primeiro pulso pode mover ao inicial configurado. Desligar sinais antes de trocar servo. Comecar com pequenos ajustes e velocidade baixa, sem necessidade de alterar a faixa calibrada. Validacao mecanica do novo PWM ainda pendente; nao iniciar a configuracao fisica direita antes do resultado do esquerdo.

Evidencia final: `evidencias_testes/2026-11-19_braco_e_v70_instalacao.json`. Backup4MB e metadados anteriores preservados em diretorio local ignorado.

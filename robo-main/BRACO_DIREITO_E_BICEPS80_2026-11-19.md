# Braço direito e mínimo80 do bíceps esquerdo — preparação19/11/2026

O responsável informou que a bancada esquerda funcionou e solicitou: mudar apenas o mínimo do bíceps esquerdo90→80, sem mover o servo; iniciar o direito, com bícepsCH5 e rotaçãoCH4 na PCA. O resultado físico do esquerdo é relato do responsável, não movimento observado/executado pelo agente.

## Esquerdo: alteração somente do limite

V7.1-BICEPS80-ESQUERDO-2026-11-19 preparada a partir da V7.0 instalada. Diferença de firmware: identificação da versão e mínimo do bícepsCH9 de90 para80. Teto de firmware170, referência neutra170, pulsos544–2400us, canais, velocidades, watchdog, manutenção e demais código idênticos. Teste compara integralmente o arquivo com essas duas substituições e verifica ausência de alvos nos pedidos de habilitação. Não existe comando automático de80.

**A calibração salva atual difere da tabela estática:** revisão14, bíceps esquerdo mínimo90, máximo155, centro130, inicial155. Esses ajustes do operador serão preservados; após instalar/conferir a V7.1 em manutenção, mudar somente `min` para80 em nova revisão SQLite. Antes de salvar, reler a revisão e preservar todos os demais valores atuais. Backup do catálogo em `backups_locais/20261119_direito_biceps80/calibracao_antes_limite80.json`. Na preparação não foi alterada a base real nem enviado alvo.

O Python reconhece tanto V7.0/min90 quanto V7.1/min80 e exige o mapa correspondente. V7.0 permanece operacional, com janela mínima90; nunca recebe alvo80. Em retorno à V7.0, a janela configurada é intersectada com a cerca90 do firmware, sem mover para compensar. O painel mostra a faixa configurada ao liberar e a limitação de versão enquanto estiver na V7.0. O mínimo80 só fica físico após atualização aprovada e calibração correspondente. Reboot em manutenção, sem PCA/PWM; inicial salva155 permanece155 e só é enviada ao habilitar manualmente.

Destino OTA planejado: esquerda192.168.3.112, MAC88:57:21:E0:7F:0C, porta3232, app0/0x10000, slot1.310.720, preservando V7.0/app1. Substitui a V5 no app0; o backup integral original4MB verificado continua preservado. Reconferir slot e manutenção antes do upload.

## Direito: identidade e backup reais

ESP32-D0WD-V3 rev3.1, CP210x/COM3, MACF4:2D:C9:6F:C2:10, flash4MB. Responsável confirmou somente ESP32 noUSB, fonte externa/PCA inteira/servos desligados, CH5/CH4 ligados, GPIO18/19 desconectados, OE sem ligação adicional. Nenhuma escrita de flash nesta preparação. Backup4MB obtido em32 blocos128KiB e digest integral conferido no dispositivo. SHA-256 `144f75d9f948dc95c87c9907ed6e8a986c5d1d3a2da5f3cad5086c3efe77bc8d`, local ignorado `firmware/bracos/artefatos_locais/backups_flash/braco_d_f42dc96fc210_antes_v60_4MB.bin`.

Boot confirmou **BRACO DIREITO V5 - SERIAL + OTA**, OTA pronta em192.168.3.109, hostname `robertao-braco-direito`. Ausência da PCA no boot é compatível com a lógica desligada para manutenção e não prova defeito. Partições app0/0x10000 e app1/0x150000 com1.310.720bytes; seleção atualE000/seq1, F000/seq0. Fonte histórica consultada: somente Markdown fornecido, ESP-03 direito V5, linhas1917–2044 (mesmo documento já registrado na etapa esquerda).

## Direito: referência de sinal preservada

V6.0-BANCADA-PCA-DIREITO-2026-11-19 preparada pelo mesmo executor da bancada esquerda, com configuração específica do direito:

| Servo | PCA | Graus mínimo–máximo /inicial padrão | Escala de sinal0–180 |
|---|---:|---|---|
| Mindinho |6|5–180 /180|195–440ticks |
| Anelar |9|20–180 /180|205–410ticks |
| Médio |14|10–180 /180|205–410ticks |
| Indicador |10|10–180 /180|205–410ticks |
| Polegar |7|50–180 /180|205–410ticks |
| Punho |15|0–180 /180|**600→150ticks invertidos** |
| Bíceps |**5**|**25–105 /105**|**1000–2000us** |
| Rotação |**4**|**90–180 /90**|**544–2400us** |

PCA0x40, SDA21/SCL22,50Hz e oscilador27MHz preservados. Os seis primeiros eixos usam diretamente contagens PCA: não são convertidos para a escala de544–2400us da esquerda. O punho mantém180°→150ticks e0°→600ticks. Bíceps mantém25°→1138us e105°→1583us; rotação90°→1472us. A migração dos dois GPIOs para PCA preserva referências nominais e direção; quantização do PCA difere do PWM ESP32 e requer validação física. Nenhum PWM nosGPIO18/19, nenhum pinoOE inventado. Não há corte dos5V; desligamento por FULL-OFF confirmado nos16 canais.

Novo status `braco_api2` identifica unidade/escala/inversão por eixo. O backend confere firmware, membro, MAC, todos os canais, faixas e parâmetros de sinal antes de permitir atuação. Não mistura contrato esquerdo1 e direito2. Um servo por sessão, velocidade0direta/1–180graus/s, sem amplitude, troca somente após desligar sinais. Primeiro pulso pode mover ao inicial; braço precisa estar apoiado. Boot em manutenção sem I2C/PCA/attach/PWM, mesmas verificações de ACK/prescale e FULL-OFF dos15 canais não selecionados. Falha PCA trava, pausa/manual/cancelamento preservados; sem retry de atuação incerta.

O direito passa a integrar os controles gerais de tempo, indicadores de conexão e proteção da edição de ângulos por membro. Senha/CSRF/origem local mantidos. Gate físico direito continua falso até instalação/identidade conferidas e aprovação específica. A interface permite selecionar o eixo antes de liberar; ainda bloqueia a habilitação enquanto a versão nova não estiver disponível. Biblioteca/poses seguem no Python e sequências não são executadas automaticamente.

Destino USB preparado: direitaCOM3, MACF4:2D:C9:6F:C2:10, app1/0x150000; depois apenas setor inativoF000/4KiB/seq2, sempre reconferindo seleção. Preservar V5/app0, E000, bootloader/tabela/NVS/SPIFFS e backup integral. Retorno à V5 exige rever a ligação dosGPIO18/19 antes de religar potência; ela não controla os novosCH5/CH4. OTA instalada foi comprovada, mas a primeira gravação da nova bancada foi preparada por USB, já conectado para backup.

## Regressão e pendências

Baseline264 testes; **273 testes Python/FastAPI/V8 passando**, incluindo ambos os lados, sinais mistos/inversão, isolamento de eixo, limites80/79, compatibilidade V7.0, preservação dos ajustes155/130/155, nenhum envio de alvo ao mudar configuração, política global para direito e seleção/sliders. Os dois firmwares compilaram no ArduinoESP32 core3.3.12. Manifestos registram tamanho/hash e fontes; códigos completos versionados. Servidor principal/Qwen/YOLO/áudio/cabeça/tronco preservados.

Ambas imagens estão **preparadas, não instaladas**. Upload exige autorização específica do binário, rechecagem da identidade/slot e fontes externas/PCA inteira/todos os servos desligados, somente placa alvo alimentada porUSB, sem USB/fonte simultâneos. Não enviar habilitação nem ângulos como continuação. Mínimo80 físico e movimentos direitos permanecem **PENDENTES**. Nenhuma alteração dos temporizadores reais nem comandos aos motores durante a preparação.

Branch `braco-direito-bancada-biceps80`; referência anterior `aa32c7b`; código anterior em `backups_locais/20261119_direito_biceps80`. Evidência `evidencias_testes/2026-11-19_direito_biceps80_preparacao.json`.

## Progresso autorizado da instalacao

O responsavel autorizou ambos os binarios do commit130fbab e confirmou fontes/PCA inteira/servos desligados, ESP32s somenteUSB. DireitaV6.0 gravada e verificada no app1/0x150000; depois somenteF000/4KiB/seq2VALID. App0V5 completo e antigoE000 foram conferidos por digest antes/depois. Boot serial e primeira consultaHTTP autenticada confirmaram membrobraco_d, MAC correto, oito sinais/configuracoes preservados, semPWMdireto, app1VALID, manutencao e sessao0/comando0. Gate manual direito habilitado pela autorizacao. Nenhum alvo/habilitacao foi enviado.

A validacao final pelo painel e a OTA esquerda aguardam restabelecimento estavel da RoboSenai4AT: TP-Link registrou desconexao pelo driver; reconexao breve permitiu confirmar o direito, seguida de nova queda. O responsavel confirmou Huawei ligado e proximo. Solicitados reconexao da esquerda por caboUSB de dados e troca da portaUSB doTP-Link (ou Ethernet). Nao houve gravacao da esquerda nem alteracao da calibracao real90/155/130/155 ate este ponto. Evidencia direita: evidencias_testes/2026-11-19_direito_v60_instalacao.json.

## Conclusao das instalacoes autorizadas

Apos recolocar oTP-Link em outra portaUSB, RoboSenai4AT reconectada: roteador respondeu10/10pings sem perdas. EsquerdaV7.0 em192.168.3.112 foi reconferida noapp1, desarmada e sem sessao/ordens. OTAoficial3232 enviou exatamente a V7.1 autorizada, retorno0. Apos reboot, consulta autenticada confirmou V7.1/app0/0x10000/VALID2, minimo de firmware80, demais sinais iguais, todos os angulos/alvos em-1, pulsos comandados0, sessao0/comando0, semPWMdireto/PCA inicializada/falha. V7.0/app1 permanece para retorno; backup integralV5 original preservado.

Foi conferido que o banco local corresponde integralmente ao catalogo servido. Realizado backup SQLite imediatamente antes e alterado **somente braco_e.biceps.min de90 para80**, revisao14->15. Verificacao integral dos campos: max155/rest130/initial155 e todas as demais juntas iguais. Nenhum alvo, habilitacao, ajuste de posicao, excecao de tempos ou movimento foi enviado. A consulta final do painel confirmou esquerda conectada/can_control=true e configuracao80/155/130/155.

DireitaV6.0 permanece instalada, app1VALID, com app0V5 e antigoE000 preservados por digest e dump integral4MB. Sua configuracao inteira foi confirmada por HTTP autenticado antes da troca do cabo para a esquerda; gate manual direito esta habilitado. Na consulta final estava sem resposta apos a troca doUSB, portanto a verificacao ao vivo do botao direito ainda depende de alimenta-la e clicar Conectar. Nao presumir defeito ou repetir habilitacoes; o agente nao executou movimentos. Ao usar a fonte normal, retirarUSB antes e conferir braco apoiado/mecanica/corte ao alcance. Teste um servo por sessao pelo painel.

Evidencias finais: `evidencias_testes/2026-11-19_esquerdo_v71_instalacao.json` e `evidencias_testes/2026-11-19_direito_v60_instalacao.json`. A ausencia temporaria do direito nao impede a confirmacao da escrita/digest/boot/primeiraAPI; movimento fisico do novo firmware e a nova excursao80 continuam sem teste pelo agente.

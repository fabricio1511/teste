> INSTALADO18/11: V6.2 gravada por USB com autorizacao especifica. App1/0x150000 verificado por digest; depois somente setor inativo0xF000(4KB), sequencia2/VALID, tambem verificado. V6.1/app0 e setor0xE000 preservados/conferidos, demais particoes nao gravadas. Boot porUART e3 consultas HTTP confirmaram192.168.3.110/MAC28:05:A5:30:D1:34, manutencao, PCA/armamento/movimentos inativos, eixos todos-1, pulso0, comando0/sessao0. Botoes de bancada disponiveis; agente nao enviou habilitacao/alvo/parada/cancelamento. Teste fisico permanece PENDENTE. Retirar USB antes das fontes normais, apoiar estrutura e usar um eixo por vez conforme confirmacao do painel. Notas abaixo de preparacao/nao instalado sao historicas.

# Tronco no painel — bancada de18/11/2026

Implementacao no mesmo FastAPI/Python do Robertao; Qwen, camera, audio e cabeca preservados. Nao foi criado um segundo servidor. As instrucoes/comentarios do ZIP recebido foram tratados como referencia; os pedidos do responsavel definem o escopo.

## Calibracao preservada

| PCA | Servo | Minimo completo | Neutro | Maximo completo | Teste inicial |
|---|---|---:|---:|---:|---|
| CH0 | Lateral direito |120|180|180|178–180|
| CH1 | Lateral esquerdo |120|180|180|178–180|
| CH2 | Frontal direito |90|180|180|178–180|
| CH3 | Frontal esquerdo |90|180|180|178–180|
| CH4 | Inclinacao |105|129|150|127–131|
| CH5 | Rotacao |0|95|180|93–97|

Preservados PCA0x40, SDA21/SCL22, OE27,50Hz, oscilador nominal25MHz e conversao544–2400us, sem inversao PWM. O responsavel confirmou OE noGPIO27 e pull-up3V3. O relato no ZIP de validacao da V5 e de antigo mau contato nao equivale a observacao/medicao atual feita pelo agente.

## Operacao do painel

1. Aba **Conexao e habilitacao**, secao **Tronco**: conectar, selecionar o eixo e o prazo15/30/60s.
2. **Liberar somente eixo escolhido**: exige confirmacao de apoio/fixacao da estrutura, outros eixos em repouso, proximidade do neutro escolhido e corte fisico acessivel. O primeiro pulso envia esse neutro e pode causar salto: a pequena janela de comandos nao mede nem limita a distancia da posicao fisica inicial sem encoder.
3. Na bancada/editor, selecionar **Estomago/Tronco**. Os seis sliders mostram apenas as janelas pequenas. Com sessao fisica ativa, somente o eixo escolhido aceita ajuste; velocidade1–5 graus/s, inicialmente1. Sem liberacao, tudo e previa virtual.
4. Pausar mantem o PWM na ultima posicao comandada. **Desligar sinais do tronco** inibe OE e aplica FULL-OFF; pode soltar a carga, os5V nao sao cortados. Desligar sinais antes de trocar de eixo.

Biblioteca e keyframes permanecem no Python/SQLite. Carregar, editar, salvar ou simular nao executa uma pose automaticamente. O hash de calibracao legado foi preservado para nao invalidar as sequencias existentes; frontais e rotacao agora tem referencia completa fornecida pelo novo codigo. Ajustes da aba de calibracao nao ampliam esta bancada fisica: o executor usa as faixas fixas acima.

## Mesmo padrao de comunicacao da cabeca

- Token privado no backend e firmware, cabecalho `X-Robertao-Token`; nunca no navegador.
- Status em `/api/servos/status` e `/api/manutencao/status`.
- Comandos form-urlencoded em `/api/manual/controle`, com `acao`, `boot_id`, `sessao_pwm`, `comando_id` e alvos `t_0`…`t_5`.
- Acoes: habilitar, alvos, contato, parar e desabilitar_pwm. Adaptador do tronco valida seis eixos e permite um por sessao; nao reutiliza a tabela de17 canais da cabeca.
- Uma tentativa por comando. Boot/sessao/identidade/limites divergentes, timeout e ACK incerto bloqueiam continuidade; nenhum retry de movimento ou retomada automatica.
- Watchdog local1s, perdaWiFi e prazo da sessao pausam mantendo o ultimo PWM. A sessao nao e renovada por cliques. Limites completos e faixas pequenas sao checados no Python e tambem no ponto de escrita PWM da ESP32.

## Auditoria do codigo recebido e mudancas

O original V6.1 habilitava todos os seis neutros de uma vez e tinha atalhos para extremos. Nao oferecia alvo angular de slider, selecao individual de bancada ou identificadores de boot/sessao/sequencia. Dependia de configurar WiFi/OTA/token e inicializava a PCA durante o boot. Suas afirmacoes de compilacao eram com stubs, nao prova de compilacao na IDE real.

A V6.2 derivada preserva o mapa e as rotinas de referencia, mas bloqueia os antigos comandos amplos nesta fase. Serial s/m/w conserva diagnostico; x pausa e z cancela sinais. Boot em manutencao, OE HIGH, sem abrir I2C/inicializar PCA nem escrever angulos. Rede/OTA funcionam sem a PCA. Somente habilitar explicitamente um eixo inicializa o barramento, verifica FULL-OFF e prepara o neutro desse eixo com OE inibido. Os demais canais permanecem sem PWM. Falha PCA/prescale conserva o bloqueio local ate reinicio.

## Estado e regressao

- Fonte original preservada no ZIP e em `firmware/tronco/artefatos_locais/original_recebido_20261118`, fora do Git. SHA256 do ZIP: `9fe95c306e9f7b5d3e77b25331065b7496930909513fa21b6685384afc0e6c78`.
- Placa identificada por USB COM3: ESP32-D0WD-V3 rev3.1, MAC28:05:A5:30:D1:34, flash4MB. Fonte externa/PCA inteira/servos desligados confirmados antes da abertura da serial. Monitor Serial5456 foi encerrado para liberar a porta; IDE e servidor preservados.
- Ainda nao houve gravacao ou teste de movimento. A descoberta HTTP de leitura nao encontrou a placa na LAN. UART confirmou V6.1 instalada. Particoes reais app0/app1 de1310720 bytes; app0 selecionado pela sequencia1 valida em0xE000. App1 inteiro salvo em blocos e verificado por digest; tabela/otadata conferidos em segunda leitura. O dump integral4MB nao concluiu. Proposta: escrever somente app1/0x150000, verificar, depois setor inativo0xF000(4KB) com sequencia2 para selecionar app1. Preserva app0/V6.1, setor ativo0xE000, bootloader, tabela, NVS e SPIFFS. IP viaDHCP sera conferido apos boot, sem reservar enderecos por suposicao.
- 208 testes Python/contratos/V8 passaram, incluindo cabeca/camera preexistentes, seis calibracoes, limites de bancada, eixo exclusivo, velocidade/prazo, token/CSRF/identidade, ACK tardio/incerto, ausencia de envio em previa e roteamento do slider do tronco sem comandos para a cabeca.
- Compilacao ESP32 core3.3.12 real passou. Imagem e hash registrados no manifesto local da entrega. Testes fisicos, sustentacao, sentido e estabilidade eletrica permanecem pendentes.

## Proxima validacao em bancada

Identificacao e backup seletivo concluidos como acima; obter autorizacao especifica de upload com fonte externa/PCA/servos desligados e somente ESP32 no USB. Depois conferir boot sem PCA, MAC/IP/versao e estado inativo. Somente com preparo mecanico e confirmacao presencial, testar um canal por vez: conectar, liberar o neutro escolhido, deslocar1grau, retornar, pausar e cancelar PWM. Observar sentido, estabilidade e sustentacao. Aumentos de faixa e movimentos conjuntos ficam para uma etapa posterior.

Retorno: Git preserva a versao anterior do painel; nao reverte a placa. Restauracao da flash depende de backup verificado e autorizacao especifica. Nenhuma configuracao ou OTA da cabeca foi modificada nesta integracao.

Versao preparada, nao instalada: app1024416bytes; SHA256 `80e32c42b36f8ad49465a6ea1ae57fb6f9b98f1c2085e96e4be66f2b4279c64a`. Mesmo padrao de endpoints e token da cabeca; o POST legado n/cmd recebido no ZIP nao foi registrado na bancada.

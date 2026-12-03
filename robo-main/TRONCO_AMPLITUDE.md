> INSTALADO18/11: V6.3 gravada por USB com autorizacao especifica, app0/0x10000 e setor inativo0xE000(4KB), seq3/VALID, ambos verificados. V6.2/app1 e setor0xF000 conferidos/preservados; demais particoes nao gravadas. Tres GETs confirmaram IP192.168.3.110, MAC correto, API2, amplitudes padrao2, sem PCA/armamento/movimentos, eixos-1/pulsos0/comando0/sessao0. Painel confirmou controle e amplitude ajustavel disponiveis. Nenhuma habilitacao/alvo/parada/cancelamento pelo agente; fisico pendente. Retirar USB antes das fontes normais. As referencias abaixo a instalacao pendente sao historicas.

# Amplitude ajustavel do tronco — 18/11/2026

O numero **Amplitude a partir do neutro** escolhe quantos graus o eixo pode afastar do neutro, recortando sempre pelos limites calibrados. Esta disponivel na Conexao e no editor, com campos sincronizados. Preferencias por eixo ficam na memoria desta pagina; recarregar nao executa movimentos e a ESP32 inicia com2 graus.

| Canais | Neutro | Amplitude maxima | Faixa completa preservada |
|---|---:|---:|---|
|CH0/CH1 laterais|180|60|120–180|
|CH2/CH3 frontais|180|90|90–180|
|CH4 inclinacao|129|24|105–150|
|CH5 rotacao|95|95|0–180|

Exemplo: lateral com10 graus permite170–180. Inclinacao com10 permite119–139; com24 permite105–150. A janela nao ultrapassa a calibracao, mesmo quando o neutro nao esta no centro geometrico da faixa.

## Usar

Conectar o tronco, selecionar um eixo, escolher a amplitude e clicar **Liberar**. O slider usa a faixa confirmada pela ESP32. Escolher amplitude, carregar/salvar poses e desenhar a previa nao envia alvos.

Durante movimento, o seletor de amplitude fica bloqueado. Para alterar sem soltar a carga, usar **Pausar tronco mantendo PWM**, escolher a amplitude e clicar **Liberar** novamente. A retomada conserva a ultima posicao comandada, sem escrever outra pose. Se uma faixa menor excluir essa posicao, o Python e a ESP32 rejeitam a mudanca; nao fazem retorno automatico. Nesse caso, retomar a faixa anterior, retornar manualmente para dentro da faixa desejada, pausar e reduzir.

Um eixo por sessao; velocidade1–5graus/s, prazo15/30/60s e watchdog1s preservados. Os outros eixos continuam sem PWM. A primeira habilitacao ainda envia o neutro escolhido e pode causar salto sem encoder; apoio/fixacao e corte fisico continuam exigidos na confirmacao do painel.

## Compatibilidade e verificacao

V6.2 instalada continua compativel, mas so aceita amplitude2 fisica. O painel permite experimentar outras janelas virtualmente e informa a necessidade de V6.3 para aplica-las. Limites completos, centros, canais, pulsos e configuracao PCA permanecem identicos.

V6.3-AMPLITUDE-TRONCO-2026-11-18 preparada com API de bancada2. A amplitude e enviada somente na liberacao explicita de uma sessao; heartbeat e alvos nao podem muda-la. ESP32 valida a nova janela antes de alterar estado e antes de cada escrita PWM. Janelas ampliadas sao informadas no status e conferidas pelo Python; amplitude divergente no ACK invalida a sessao, sem retry.

221 testes passaram: todos os raios de cada eixo, recortes assimetricos, extremos calibrados, amplitudes invalidas, telemetria divergente, reducao excluindo posicao atual, retomada sem alvo automatico, previa sem POST e compatibilidade V6.2. Compilacao Arduino core3.3.12 e verificacao de imagem passaram. Nenhum movimento/teste fisico desta alteracao executado pelo agente.

Instalacao pendente de autorizacao especifica. Destino planejado app0/0x10000, slot1310720, substituindo V6.1. V6.2/app1 e backups anteriores preservados para retorno. Pela USB, atualizar apenas app0 e, apos verificar, setor inativo de selecao0xE000(4KB), sequencia3; preservar setor ativo0xF000, bootloader/tabela/NVS/SPIFFS. Revalidar identidade, particoes e selecao atuais antes de gravar. Fonte externa/PCA inteira/servos desligados e somente ESP32 USB, sem USB/fonte simultaneos. Boot em manutencao, sem abrir I2C, habilitar PCA ou enviar angulos.

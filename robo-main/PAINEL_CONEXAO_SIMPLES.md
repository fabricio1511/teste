> Atualizacao18/11: V5.25 instalada por OTA autorizada e confirmada em app0 VALID/manutencao. O painel reconhece a funcao de cancelar sinais; teste fisico nao executado pelo agente. V5.23/app1 preservada. Para teste manual, retirar USB antes da alimentacao normal completa. A camera permanece desligada enquanto a fonte compartilhada esta desligada para este procedimento. As referencias abaixo a instalacao pendente sao historicas.

# Conexao simples da cabeca e camera — 18/11/2026

Painel no PC: http://127.0.0.1:3000/painel ou http://192.168.3.10:3000/painel. Atualizar com Ctrl+F5.

Na aba **Conexao e habilitacao**:

1. **Conectar cabeca**: somente identifica e consulta o estado. Nao habilita nem move.
2. **Liberar servos e subprogramas**: confirmar a conferencia presencial. A mesma sessao libera os sliders e as expressoes. Primeira habilitacao envia os iniciais calibrados; uma retomada apos pausa conserva a ultima posicao comandada.
3. **Desligar servos (cancelar sinais)**: cancela PWM, sem enviar outra pose. Os 5 V permanecem presentes. Pode haver perda de sustentacao. Requer V5.25; fica indisponivel no firmware anterior para nao confundir pausa com cancelamento de sinal.

O tempo escolhido continua sendo o prazo da sessao, sem renovacao por cliques. Ocultar/fechar a pagina encerra o contato; reabrir nao retoma automaticamente. Trocar apenas o foco da janela nao divide mais os estados dos controles. Carregar uma expressao para editar nao executa sua pose nem desliga a liberacao; os proximos ajustes manuais usam a mesma sessao. Os botoes dizem **Executar** quando liberados e **Previa** no modo virtual. Salvar nao movimenta.

**Pausar e manter posicao**, na bancada, continua disponivel e mantem PWM. E diferente de cancelar os sinais.

## Causas encontradas no painel

- A edicao de expressoes desligava o seletor fisico, enquanto o contato da sessao podia continuar ativo.
- A perda de foco cancelava o envio unificado; marcar novamente o seletor nao reiniciava esse envio. Sliders podiam aceitar alvos sem contato ativo, enquanto os botoes de expressoes recusavam.
- Respostas tardias podiam atualizar a interface depois do cancelamento. Agora ha uma geracao local para descarta-las; nao ha repeticao automatica de comandos incertos.

As mudancas nao identificam a causa de uma queda de tensao ou de um reinicio durante movimento rapido.

## ESP32-CAM

A camera esquerda C8:85:41:E2:A7:24 respondeu em192.168.3.21 apos o usuario liga-la. Ela envia JPEG por POST para `http://192.168.3.10:3000/detect_raw`; nao e uma camera que o painel consulta diretamente por HTTP.

O Python estava escutando somente127.0.0.1, impedindo os POSTs da camera. O mesmo FastAPI foi recarregado na porta3000, escutando tambem a LAN; nao foi criado outro servidor nem alterado o firmware da camera. Depois disso, mais de100 quadros chegaram e foram processados, YOLO ativo e imagem JPEG do dashboard HTTP200. A previa abre automaticamente no dashboard e atualiza somente enquanto essa aba esta visivel; nao apresenta deliberadamente um quadro como recente sem o estado correspondente.

O Ethernet atual do PC tem endereco10.103.130.86. O acesso ao Huawei esta pelo TP-Link/RoboSenai4AT em192.168.3.10. Roteador192.168.3.100 respondeu sem perdas na amostra de2 pings; isso nao comprova estabilidade prolongada.

## Estado da entrega

189 testes passaram, incluindo execucao dos controladores JavaScript reais em V8 com DOM e transporte simulados. Foram verificados edicao de expressao mantendo a liberacao, filas compartilhadas, descarte de ACK tardio, perda de contato e bloqueio de cancelamento PWM em firmware antigo. Nenhum comando fisico foi enviado pelo agente.

V5.25 compilada e imagem validada; instalacao e teste fisico do cancelamento continuam pendentes de autorizacao. V5.23/app1 e a ultima instalada comprovada. A V5.25 incorpora as excecoes temporarias preparadas na V5.24, que tambem nao chegou a ser instalada. Limites, pinagem e biblioteca no Python preservados.

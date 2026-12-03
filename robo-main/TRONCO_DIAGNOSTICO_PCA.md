# Diagnostico de liberacao do tronco — 18/11/2026

A ESP32 V6.3 respondeu em192.168.3.110, MAC28:05:A5:30:D1:34. O contrato, os seis eixos e os limites estavam corretos. Estado inicial observado: `falha_pca_travada=true`, `pca_online=false`, armamento/movimentos inativos, comando0/sessao0, sem eixos com referencia PWM.

O responsavel confirmou VCC logico da PCA ligado ao3V3 e somente V+ desligado. A causa fisica da falha anterior nao foi comprovada: a telemetria existente nao discrimina ACK/I2C, inicializacao, verificacao FULL-OFF ou prescale. Nao afirmar que a PCA esta defeituosa ou que a rede caiu.

O responsavel pressionou EN/RESET mantendo a potencia desligada, conforme solicitado. Tres leituras seguintes confirmaram novo boot1013349446, falha travada=false, manutencao, comandos/sessao0, sem armamento. `pca_online=false` nesse estado e esperado: o boot nao abre I2C nem inicializa a PCA. Sua comunicacao sera verificada somente na liberacao explicita; ela nao foi testada pelo agente.

## Correcao do painel, sem novo firmware

O transporte tratava qualquer excecao do POST, inclusive uma resposta HTTP503 explicita da ESP32 recusando a PCA, como "sem confirmacao". Agora respostas negativas conhecidas da PCA sao identificadas por uma lista fechada de codigos, sem refletir corpo arbitrario ou token. O programa consulta apenas o status depois de uma recusa, sem repetir o comando.

Falha PCA travada mantem a rede como conectada, explica o motivo no painel e bloqueia Liberar antes de enviar outro POST. A previa continua disponivel. Um timeout real continua tratado como estado incerto, sem retry e sem retomada automatica. O botao atualiza o snapshot depois de uma liberacao recusada para nao continuar mostrando disponibilidade antiga.

229 testes passaram, incluindo distincao entre recusa HTTP e timeout, conteudo de erro nao confiavel, bloqueio sem POST e atualizacao da interface sem repetir movimento. Mesmo FastAPI recarregadoPID25536; consulta real final confirmou ESP32 conectada, manutencao sem falha travada e controle disponivel com conferencia presencial.

Nao houve OTA, gravacao, reset por ferramenta ou comandos de habilitacao/alvo/parada/cancelamento pelo agente nesta tarefa. Apenas leituras HTTP; reset foi feito pelo responsavel. Limites, amplitude, PWM, segurancas locais e binario V6.3 permanecem inalterados.

Se a falha voltar na proxima liberacao manual, nao concluir que e a rede nem repetir continuamente. Registrar o erro e conferir a resposta real da PCA no endereco0x40 e as ligacoes VCC/GND/SDA/SCL. O reset limpa a trava, mas nao corrige uma causa persistente de hardware ou comunicacao.

> INSTALADA em18/11/2026 por OTA especificamente autorizada. espota retornou0; tres consultas confirmaram app0/0x10000/VALID, manutencao e atuadores/PCA inativos, comando0/sessao0. APIs unificada5 e cancelamento1 reconhecidas pelo painel; protecoes padrao ativas. Limites PCA e mapa identicos aos anteriores. Nenhuma habilitacao/alvo/cancelamento fisico enviado pelo agente. Teste fisico do botao Desligar permanece pendente; V5.23/app1 e backups preservados. O procedimento abaixo registra a preparacao e os requisitos ja atendidos.

# V5.25-FLUXO-SIMPLES-2026-11-18 — preparada, NAO instalada

Base: V5.24 preparada, derivada da V5.23 instalada. API unificada5; cancelamento_pwm_api1. Mesmos17 eixos, pinagem, limites, velocidade geral e fila temporaria; nenhum movimento persistente adicionado ao firmware.

A nova acao autenticada `desabilitar_pwm` valida boot/sessao/sequencia, cancela a fila e os produtores, aplica FULL-OFF na PCA e confere os16 registradores. Desanexa os GPIOs de testa e rotacao e deixa25/32 emLOW. Nao escreve angulos nem abre um barramento I2C ausente. Falha na conferencia da PCA retorna erro; nao afirma sucesso parcial nem repete o comando. Novo habilitar continua explicitamente necessario.

O comando `parar` anterior continua sendo pausa com PWM mantido. Watchdogs padrao preservados; as excecoes autenticadas de15/30/60s da V5.24 sao restauradas por prazo local, boot e manutencao. Limites e parada manual nao podem ser desativados.

- App:1077728 bytes; SHA256 `a4ac8f312aa6ca861e50e78fa307349284530f8e3530456fdcfa6fa90f1f000b`.
- Binario: `artefatos_locais/v525_fluxo_simples/ROBERTAO_CABECA_V5_25_FLUXO_SIMPLES_2026_11_18.ino.bin`.
- Arduino core3.3.12/esp32:esp32:esp32: compilacao passou; checksum/hash esptool validos.
- Placa:192.168.3.107, MAC F4:2D:C9:71:87:5C, OTA3232. Ultima leitura: V5.23/app1 VALID/manutencao, sem atuadores.
- Destino planejado: app0/0x10000, slot1310720, substitui V5.22. Preserva V5.23/app1, bootloader/tabela e backups; atualiza selecao OTA. Revalidar identidade/slot/hash imediatamente antes de gravar.

Nao instalado nem testado fisicamente. Exige autorizacao especifica para upload com fonte externa/PCA inteira/todos os servos desligados e cabeca somenteUSB, sem USB/fonte simultaneos. Reboot em manutencao, sem PCA ou attach; agente nao enviara habilitacao/alvos. Retorno a V5.23 somente por procedimento autorizado e conferido; ha backup integral antigo verificado, nao um novo dump completo desta sessao.

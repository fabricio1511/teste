# Controle padrao dos dois bracos — 19/11/2026

Estado atual: **ambos os firmwares instalados por OTA autorizada e verificados em manutencao**, reconhecidos no mesmo FastAPI/PID16596. EsquerdoV7.2/app1/VALID; direitoV6.1/app0/VALID. O responsavel informou aprovacao dos testes fisicos das bancadas anteriores; o novo controle conjunto ainda nao foi movimentado pelo agente.

As secoes de preparacao abaixo registram o que foi construido antes da autorizacao.

## Comportamento entregue

- Conexao separada para cada membro inteiro: Conectar, Liberar os servos, Desligar sinais. Sem escolha de eixo e sem amplitude.
- Oito sliders disponiveis por braco liberado; velocidade independente de0 a180 graus/s em cada membro no editor principal.0 significa comando direto, sem rampa; nao significa velocidade mecanica medida.
- Sessao conjunta independente por placa, com nonce de boot/sessao/sequencia; alvos agrupados e validados integralmente antes do envio. Sem repeticao automatica apos confirmacao perdida, nem adocao de sessoes de outra pagina/processo.
- Primeira liberacao feita pelo usuario inicializa os oito canais nos **iniciais salvos**; retomada conserva as posicoes comandadas. Consultar, conectar, carregar e salvar calibracao nao habilitam nem enviam alvos.
- Pausa, prazo e perda de contato conservam a ultima posicao comandada com PWM; Desligar verifica FULL-OFF dos16 canais. Nao existe corte de5V por software/OE adicional nestes bracos.
- Tempos globais continuam respeitados. Cercas locais por eixo continuam obrigatorias, inclusive com temporizadores suspensos.

## Limites e sinais

Direito: somente cerca do biceps alterada de25–105 para20–120. Referencia neutra/inicial de firmware continua105; conversao1000–2000us preservada. SQLite real permanece revisao15, com biceps direito25–105, centro/inicial105. A faixa operacional pode ser ampliada na aba de calibracao apos instalar a nova versao; nenhum valor salvo foi mudado nesta tarefa. Esquerdo preserva cerca80–170 e ajustes salvos80–155, centro130/inicial155.

Todos os demais canais/limites/pulsos inalterados. Esquerdo:544–2400us. Direito: primeiros seis eixos com seus ticks originais, punho invertido; biceps1000–2000us e rotacao544–2400us. PCA0x40/50Hz/27MHz, SDA21/SCL22. Biceps/rotacao esquerda CH9/8; direita CH5/4. GPIO18/19 sem PWM e fios antigos desconectados conforme confirmacao anterior do responsavel. Nenhum OE de tronco foi copiado aos bracos.

## Contrato e implementacao

Novas V7.2-PADRAO-ESQUERDO e V6.1-PADRAO-DIREITO anunciam braco_api3/modo_padrao=true/eixo_ativo=-1. POST autenticado /api/manual/controle preserva boot_id/sessao_pwm/comando_id; habilitacao recebe lo_i/hi_i/in_i para cada eixo; movimento recebe t_i opcionais. Todos os limites sao conferidos tambem na ESP32. Fila permanente de movimentos continua no Python; firmware contem apenas pose atual/alvo temporarios.

Interpolacao cooperativa: periodo20ms, round-robin, ate4 escritas/5ms por passagem, com credito temporal por eixo. Nao aguarda conclusao de um percurso para responder a rede. Falha na PCA fica travada e tenta FULL-OFF; ausencia de confirmacao nao e sucesso. Boot permanece sem Wire/PCA/PWM/attach. Versoes de bancada anteriores continuam reconhecidas no backend para retorno, mas a interface conjunta exige firmware padrao.

## Validacao e evidencia

Baseline:273 testes, com uma falha anterior as alteracoes: teste da rota direita usava configuracao real local e recebia503 em vez409. Corrigido o isolamento do teste, sem mudar o comportamento de falha de rede.

Regressao final: **284 testes PASS**, incluindo navegador V8, ambos os bracos independentes, agrupamento atomico, limites salvos, novos extremos de firmware, perda de ACK, ausencia de repeticao, retomada, tempos globais e contratos HTTP estritos. Compilacao real dos dois sketches Arduino core3.3.12 e inspecao esptool5.3.1 PASS. Ambos cabem em1310720 bytes.

Servidor unico recarregado: PID16596/0.0.0.0:3000. Painel, assets, catalogo, OpenAPI e status dos dois bracos HTTP200. Fonte principal intacta SHA256 aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1. Nenhuma porta serial aberta, reset, upload, habilitacao, alvo ou desligamento enviado pelo agente. Consultas autenticadas de leitura aos bracos ficaram indisponiveis nesta rodada; causa nao determinada.

Manifestos com hashes/tamanhos/fontes: firmware/bracos/manifesto_e_padrao_2026_11_19.json e manifesto_d_padrao_2026_11_19.json. Evidencia: evidencias_testes/2026-11-19_bracos_padrao_preparacao.json. Backups dos modulos e SQLite: backups_locais/20261119_bracos_padrao, fora do Git; backups integrais originais de4MB verificados anteriormente preservados.

## Plano de instalacao aprovado (historico da preparacao)

OTA somente apos autorizacao especifica por binario, placa e condicao de energia. Planejado: esquerda .112/MAC88:57:21:E0:7F:0C, app1/0x150000 substituiV7.0 e preservaV7.1/app0; direita .109/MACF4:2D:C9:6F:C2:10, app0/0x10000 substituiV5 e preservaV6.0/app1. Slots1310720, porta3232. Identidade, manutencao e slot serao reconferidos antes do envio. Bootloader/tabela/NVS/SPIFFS preservados, selecao OTA atualizada pelo SDK.

Para cada alvo: fontes externas, PCA inteira(VCC e V+) e todos os servos desligados; ESP32 apenasUSB, sem fonte/USB simultaneos. Reboot em manutencao; nenhuma ativacao automatica. Confirmar firmware/MAC/slot/manutencao por GET apos instalar. Somente depois o responsavel testa uma liberacao do braco inteiro, iniciando com sliders pequenos e apoio da carga.

Retorno autorizado aos apps atuais usa o mesmo mapeamento PCA. Voltar aos firmwares historicosV5 requer rever/restaurar GPIO18/19 antes de energizar os servos. Retorno do painel exige reverter o commit desta tarefa e recarregar o mesmo FastAPI. Nenhum retorno sera executado automaticamente.


## Resultado da instalacao autorizada

O responsavel autorizou separadamente ambos os hashes e confirmou ESP32 apenasUSB/fontes/PCA inteira/servos desligados. Preflight autentico confirmou MAC, versao anterior, slot, capacidade1310720, manutencao, comando0/sessao0, eixos-1, hashes dos apps e dos backups integrais originais. Nao houve abertura de serial nem reset por ferramenta.

Esquerdo: espota0; V7.2 confirmada em3GETs no app1/0x150000, estadoSDK2VALID, sem PCA/armamento/PWM, comando0/sessao0. SubstituiV7.0 e preservaV7.1/app0. Direito: espota0; V6.1 confirmada em3GETs no app0/0x10000, estadoSDK2VALID, sem PCA/armamento/PWM, comando0/sessao0; bicepsmin20/max120/neutro105. SubstituiV5 e preservaV6.0/app1. OTA usa somente app inativo e selecao pelo SDK; nao foi realizada nova releitura independente das regioes preservadas.

Chamadas Conectar do proprio painel, com sessao/CSRF, fizeram apenas GETs aos dispositivos. Ambos can_control=true/standard_mode=true/one_axis_only=false/speed0-180. Comparacao integral da calibracao apos OTA com backup anterior: igualdade completa, revisao15. Biceps direito salvo continua25-105/centro105/inicial105; usuario pode ajustar limites operacionais dentro da cerca20-120 na aba protegida. Fonte do servidor principal mantem o mesmo SHA256.

Nenhuma habilitacao, alvo, pausa, desligamentoPWM ou alteracao de temporizadores enviada pelo agente. Testes de comunicacao/contrato/boot PASS; teste fisico conjunto novo PENDENTE pelo operador. Para testar: atualizar paginaCtrl+F5, retirarUSB antes de restaurar alimentacao externa normal, abrirConexao/Conectar/Liberar do membro desejado; no editor selecionar o braco, velocidade propria e sliders. Primeiro Liberar pode mover os oito canais aos iniciais salvos.

Evidencias:2026-11-19_esquerdo_v72_instalacao.json,2026-11-19_direito_v61_instalacao.json e2026-11-19_bracos_padrao_painel_instalado.json em evidencias_testes. Manifestos atualizados como instalados. Backups originais e anteriores apps mantidos; retorno exige autorizacao e nao foi executado.

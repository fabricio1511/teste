# Robertron Motion Control · comparação com o painel antigo

Legenda do resultado: **PASSOU** (teste automatizado ou no navegador com placas simuladas),
**NÃO TESTADO NO HARDWARE** (vale para todos os itens: nada foi executado no robô).

| Função (seção 4) | Painel antigo (`/painel`) | App novo (`/painel/app`) | Como foi comprovado | Resultado |
|---|---|---|---|---|
| Conectar por membro e em grupo | Aba Conexão (4 painéis) e "Consultar todos" | Início → 1. Conectar (os 4 juntos) | `sessao.test.ts` "conectar só consulta"; contrato `test_conectar_apenas_consulta`; navegador | PASSOU |
| Liberar por membro e em grupo | "Liberar os servos" por membro e "Conectar e liberar selecionados" | Início → 3. Liberar (escolha de membros, tempo, velocidade, confirmação) | `sessao.test.ts` corpo idêntico ao painel antigo; contrato `comandos.json`; navegador | PASSOU |
| Pausar por membro e em grupo | "Pausar e manter posição" / "Pausar grupo" | Barra fixa **Pausar** (grupo) e cartões do Início (membro) | `sessao.test.ts` "pausar envia parar"; navegador (4× `parar`) | PASSOU |
| Desligar sinais por membro e em grupo | "Desligar sinais" só por membro | Barra fixa **Desligar sinais** (grupo, com "estrutura apoiada") e cartões do Início | `sessao.test.ts`; navegador (4× `desabilitar_pwm`, botão bloqueado sem confirmação) | PASSOU (grupo é novo, usa os mesmos comandos) |
| 40 articulações, 0–180 °/s (0 = direta) | Editor e Controle geral | Controle: robô + lista do membro com mín., máx., neutro, comandado e alvo | `sessao.test.ts` limites; navegador (rotação 86→60° a 10 °/s) | PASSOU |
| 16 expressões: executar e editar | Botões "Movimentos históricos" + editor | Expressões: 16 cartões, executar, editar, testar no robô | Contrato `expressoes.json` (16 envios iguais); navegador (Piscar com retorno) | PASSOU |
| Poses e sequências (salvar, ordenar, executar) | Abas Subprogramas e Sequências | Poses e sequências | `sessao.test.ts` "sequência só avança quando confere"; `test_robot_control.py` | PASSOU |
| Excluir pose ou sequência | Não existia | Poses e sequências → Excluir (confirma; bloqueia pose em uso) | `test_correcoes_motion_control.py` Excluir | PASSOU (novo) |
| Biblioteca, linha do tempo, simulação, JSON, duplicar, revisões | Biblioteca + Programação de sequências | Biblioteca (faixa "SIMULAÇÃO") | `test_painel_simulacao.py`; navegador (Séria sinalizada) | PASSOU |
| Valor fora do limite na biblioteca | Não mostrava | Original × efetivo, sem alterar o dado | Navegador (Séria, Neutra, Espantada, Olhar cima/baixo) | PASSOU |
| Controle por webcam (MediaPipe local) | Aba Controle por câmera | Webcam (mesma geometria, arquivo copiado sem mudança) | `sessao.test.ts` câmera (cabeçalho de revisão, pausa em 400 ms); MediaPipe carregou | PASSOU; câmera real NÃO TESTADA |
| Calibração e limites por membro, com senha | Abas Calibração e Segurança | Segurança (senha, 10 min) | `test_unificado_calibracao.py`, `test_limites_servos.py` | PASSOU |
| Tempos gerais com senha e aviso de suspensão | Segurança; aviso só após senha ou conexão | Segurança + aviso sempre visível na barra (sem senha) | `test_correcoes_motion_control.py` tempo suspenso | PASSOU (aviso melhorado) |
| Microfone INMP441 | Dashboard | Diagnóstico | Contrato de rotas; tela | PASSOU (tela); hardware NÃO TESTADO |
| Prévia da câmera | Dashboard | Diagnóstico | Tela | PASSOU (tela); câmera NÃO TESTADA |
| Histórico da cabeça | Bancada (oculto) | Diagnóstico | Tela | PASSOU (tela) |
| Manutenção da cabeça | Conexão → avançado | Diagnóstico (exige "PCA e servos sem energia") | Mesmo comando `manutencao` | PASSOU (contrato) |
| Bancada antiga (passos ±1°, slider de um canal, externos) | Blocos ocultos | Não migrada (decisão G): continua em `/painel` | — | Mantida no painel antigo |
| Janela oculta/fechada pausa | Sim (pagehide sem garantia de entrega) | Sim, e o "parar" é entregue ao fechar | `sessao.test.ts` "fechar a janela"; navegador | PASSOU (melhorado) |
| Acompanhamento no celular | Não existia | `/painel/acompanhar` + APK | `test_motion_control_paginas.py` (sem escrita); `test_correcoes_motion_control.py` (8 celulares, sem tocar placas) | PASSOU (novo) |

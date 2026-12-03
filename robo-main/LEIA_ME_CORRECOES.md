# Robertron — revisão de câmera e estabilidade

## Abrir no Windows
1. Pare o servidor anterior. Faça backup do projeto e mantenha a pasta `dados_locais` original (calibração, modelos e configuração). O ZIP não contém essa pasta.
2. Extraia a revisão e copie os arquivos novos para o projeto, sem apagar `dados_locais` e sem atualizar o firmware das placas. Use o mesmo ambiente Python do projeto anterior.
3. Abra `INICIAR_COM_LOG.bat` ou execute `python -X faulthandler -u iniciar_servidor.py` no terminal da pasta.
4. Abra http://127.0.0.1:3000/painel/app/ no Chrome/Edge ou no painel Windows. Se faltar o MediaPipe, execute `python preparar_visao_camera.py` (requer internet). Use os modelos locais já instalados; o modelo de detecção de objetos também deve continuar na pasta de visão.
5. Teste primeiro apenas a prévia, depois com os servos sem carga, um membro por vez, velocidade inicial baixa (5–10 graus/s, ou mínimo permitido pela placa), espaço livre e corte de energia acessível. Não teste perto de pessoas até validar a montagem e os limites.

## Alterações
- Webcam solicita 640x480 e até 30 FPS, com fallback de restrições para dispositivos compatíveis com getUserMedia. A resolução de inferência é adaptativa (até 480 px, reduz sob carga e resultados atrasados são descartados).
- Motor de visão serializa operações, libera URL do Worker e ImageBitmaps, encerra solicitações travadas com timeout e mantém fallback GPU/CPU para erros de criação quando o Worker continua vivo.
- Prévia permanece em caso de erro de inferência; o controle pausa e pede nova confirmação antes de voltar a comandar. Desconexão real continua pausando e desligando a câmera.
- A visão dos dois olhos não acumula pedidos de inferência, usa imagens menores e descarta resultados antigos; a visualização continua recebendo JPEGs. O servidor principal e o firmware permanecem iguais, inclusive a pausa de ACK da CAM1, portanto a taxa física de captura da câmera embarcada não foi alterada.
- Alvos dos servos passam por limite de variação por quadro (1–6 graus, conforme intervalo e velocidade escolhida); mantidos limites de calibração, rampa do firmware, vigia de perda de vídeo e proteção por sessão. Isso limita mudanças do alvo, não é medição da velocidade real nem parada de emergência.
- Rejeita sinais não finitos e reduz troca acidental de pessoa distante enquanto a sessão está ativa. Não é identificação biométrica.
- Painel clássico também recebe limitação de alvos e tratamento de erro sem fechar prévia, mas ainda usa inferência síncrona; prefira o painel moderno.
- `INICIAR_COM_LOG.bat` grava o terminal em `dados_locais/servidor_debug.log` e mantém a janela aberta se o servidor terminar. Não faz reinício automático do robô.

## Validação e limitações
- 28 testes Python de câmera, orientação, limites e rastreamento passaram; 5 foram pulados. Uma execução adicional de segurança encontrou 33 aprovados, 5 pulados e 1 falha por arquivo de evidência ausente no ZIP original (`2026-11-13_servidor_baseline.json`).
- Verificação de sintaxe JavaScript dos arquivos distribuídos, e teste isolado com código TypeScript transpilado: convergência, reversão gradual, limite de passo, ausência de leitura, vigia de perda, rejeição de troca distante de pessoa e NaN.
- npm ci falhou por DNS indisponível no ambiente de revisão; o build Vite e a suíte Vitest completa não foram executados. Os bundles distribuídos foram ajustados diretamente de forma correspondente ao código-fonte e renomeados para invalidar cache. Para reconstruir no PC: `cd painel_app`, `npm ci`, `npm test`, `npm run build`.
- Sem câmera, GPU e placas físicas neste ambiente, não há FPS ou latência medidos, nem garantia para todo dispositivo. Não foi verificada a operação física. Não houve alterações de firmware nem envio de comandos reais.
- O histórico original `evidencias_testes/2026-11-26_bracos_resets_confirmados.json` registra resets 9 (brownout) e 6 (watchdog de tarefa). São evidências anteriores, não diagnóstico definitivo do problema atual. Se persistirem, verifique alimentação dos servos sob carga, conexões e log do ESP32 com a equipe responsável; não aumente tensão nem desative os limites para tentar resolver.

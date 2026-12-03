# Robertron Motion Control · lista de mudanças

Branch `robertron-motion-control`, a partir de `ae4f07a`. Firmwares, pinos, pulsos, limites,
cercas, bancos, áudio, câmeras, IA e o arquivo principal **não foram alterados** (hash conferido em teste).

## Backend do painel (mesmo processo e porta)
- `controlador.py`: único lugar que define quem pode comandar (próprio PC + IP exato, configurável em `dados_locais/controlador.json`). Substitui 14 cópias do IP fixo.
- Edições (calibração, expressões, poses, sequências, biblioteca) e as consultas às placas (`*/connect`) agora recusam outros aparelhos com 403. *Decisões A e B.*
- Biblioteca e simulação aceitam também a faixa da calibração salva (o que era aceito continua aceito). *Decisão C.*
- Duplicar expressão fora do limite: 409 com mensagem, em vez de erro 500.
- Excluir pose e sequência (`DELETE`, com `confirmed=true`; pose em uso é protegida).
- `GET /observe`: estado de acompanhamento sem contatar placas, sem MAC, boot ou sessão; estados desconectado, consultado, liberado, pausado, incerto e falha; aviso de tempo suspenso sem senha.
- Conectar a cabeça respeita a trava dos comandos; leitura publicada inteira; salvar calibração de braço/tronco não segura a cabeça.
- Mensagem de versão cita V5.23 a V5.30.
- Rotas novas `/painel/app` e `/painel/acompanhar` (páginas compiladas, mesma origem).

## Painel antigo (`/painel`)
- Acentos, "°" e setas restaurados; prévia abre no neutro salvo.

## Novos
- App Windows (React + TypeScript, Electron, instalador), com gerenciador de sessão de uma fila por membro.
- Página e APK de acompanhamento (somente leitura).
- `iniciar_servidor.py`: inicializador externo (127.0.0.1 + IP configurado).
- Testes: contratos congelados (64 rotas, comandos, 16 expressões, catálogo), correções, sessão, app Windows e celular; simulador das quatro placas (`testes/simulador_placas.py`, `testes/servidor_simulado.py`).

## Testes antigos ajustados
- `test_painel_simulacao.py` e `test_unificado_calibracao.py`: só o endereço do cliente de teste passou a ser o do PC (as verificações são as mesmas), por causa das decisões A e B.

## Pendências conhecidas
- 3 testes antigos não carregam neste PC: dois precisam do OpenCV e um precisa de um `.ino` de referência ausente.
- Sentidos a confirmar na ilustração: rotação horizontal da cabeça, rotação do tronco, rotação dos ombros, bíceps, punhos e quanto sobe a elevação frontal.
- A rotação da cabeça continua bloqueada na webcam (neutro 100 fora da cerca 20–90), como antes. *Decisão D.*
- Instalador e APK sem assinatura de produção.

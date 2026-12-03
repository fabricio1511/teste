# Robertron Motion Control · manual curto

*Controle de movimentos do robô Robertron.* O painel antigo continua em `/painel`.

## Antes de tudo
- A **parada de emergência é o corte físico de energia**. Nenhum botão do software substitui o corte.
- **Pausar** mantém a posição com sinal. **Desligar sinais** cancela o PWM e a carga pode cair.
- Os números mostrados são a **posição comandada** pelo firmware, não a posição medida.

## No PC do robô
1. Inicie o servidor como de costume. Opcional: `python iniciar_servidor.py` escuta também em `127.0.0.1`
   (útil para a webcam no navegador) e usa o IP de `dados_locais/controlador.json`, se existir.
2. Instale `Robertron Motion Control Setup 1.0.0.exe` (sem assinatura digital: o Windows pode avisar).
3. Na primeira abertura, informe o IP e a porta do servidor (ex.: `192.168.3.10:3000`), clique
   **Testar conexão** e depois **Salvar e abrir**.

## Uso
**Início → 1. Conectar → 2. Conferir → 3. Liberar → 4. Controlar.**
- *Conectar* só consulta. *Liberar* pode levar os servos às posições iniciais.
- A barra superior mostra o servidor, a sessão ("CONTROLE REAL"), o prazo e os botões **Pausar** e **Desligar sinais**.
- **Controle:** clique numa parte do robô para abrir os controles dela (e vice-versa). O contorno tracejado é o alvo.
- **Expressões, Poses e sequências, Biblioteca, Webcam:** executar exige membros liberados; salvar nunca move o robô.
- **Segurança:** senha (10 min) para limites, calibração e tempos. Se algum tempo estiver suspenso, a barra avisa.
- Fechar o app, minimizar, bloquear ou suspender o PC **pausa**. Nada retoma sozinho.

## No celular (só acompanhamento)
- Instale o APK no celular conectado ao Wi-Fi do robô. Ele abre `/painel/acompanhar` do servidor.
- Mostra o robô, os estados, os avisos e a biblioteca. **Não comanda nada** e não tem botão de parada.
- Se o IP do PC mudar, gere outro APK: `cd painel_app/celular && node gerar_apk.mjs NOVO_IP:3000`.

## Se algo der errado
- "Incerto": o comando pode ter chegado. Não é repetido. Clique **Conectar** e confira o robô.
- "Servidor sem resposta": confira o servidor; as placas pausam sozinhas sem contato.
- Voltar ao painel antigo: menu **Robertron → Abrir painel anterior**, ou o navegador em `/painel`.

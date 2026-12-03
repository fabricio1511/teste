# Executar o Robertron no Windows

- **ABRIR_TERMINAL.bat** abre o CMD na raiz do projeto.
- **INICIAR_ROBERTRON.bat** inicia o servidor na mesma janela e grava `dados_locais/servidor_debug.log`. Pressione `Ctrl+C` para encerrar.
- O painel do PC fica em `http://127.0.0.1:3000/painel/app/`. O painel do celular usa o IP do PC na rede do robô e o caminho `/painel/celular/`.

O inicializador usa o ambiente virtual ativo, `.venv` na raiz ou `python` do PATH. Para informar o ambiente original pelo terminal, execute:

```cmd
executavel\INICIAR_ROBERTRON.bat "C:\caminho\do\ambiente\Scripts\python.exe"
```

Copie do projeto original os arquivos da voz Piper em `vozes` e mantenha as configurações e calibrações de `dados_locais`. O inicializador lista os pacotes e arquivos ausentes. Para instalar ou conferir os modelos locais da webcam, rode `python preparar_visao_camera.py` a partir da raiz.

Se o log registrar bloqueio de uma DLL do PyAV ao importar o Whisper, a versão `av==16.1.0` foi validada neste Windows com Python 3.11. No ambiente `.venv`, instale com `.venv\Scripts\python.exe -m pip install av==16.1.0`.

## Conferir as câmeras

- **Webcam do PC**: abra a aba Webcam no painel local, ligue a prévia e autorize a câmera no navegador.
- **Frontal do Android**: use a aba Webcam no APK e autorize a câmera. Veja [LEIA_ME_MOBILE.md](../LEIA_ME_MOBILE.md) para gerar o APK.
- **Olhos do robô**: confira a prévia de cada lado no painel. Em `http://127.0.0.1:3000/health`, compare dois valores de `recebida` com alguns segundos de intervalo. Divida o aumento pelo intervalo para estimar os FPS recebidos por lado. `idade_jpeg_s` mostra há quanto tempo chegou o último quadro.

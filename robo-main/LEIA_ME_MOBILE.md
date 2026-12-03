# Robertron Mobile — teste pelo Android

Esta edição usa o projeto corrigido de câmera e estabilidade e a base móvel já existente. O computador continua executando o servidor Python e faz a ponte entre o celular e as placas. Nenhuma alteração de firmware ou calibração foi feita.

## 1. Teste pelo Chrome sem APK
1. Faça backup e copie a versão atualizada sem apagar `dados_locais`. Use o mesmo ambiente Python já instalado. Abra `INICIAR_COM_LOG.bat` no PC.
2. Conecte o celular ao Wi-Fi privado do robô. Confira o IP IPv4 do PC na rede do robô (`ipconfig`), que deve ser o IP de `dados_locais/controlador.json` ou o padrão `192.168.3.10`. Se mudou, configure esse arquivo antes de iniciar o servidor. Não use IP público nem encaminhamento de portas.
3. No PC, abra `http://127.0.0.1:3000/painel/app/` e vá à tela Celular.
4. No Chrome Android, abra `http://192.168.3.10:3000/painel/celular/` (troque o IP se necessário; mantenha a barra final). Solicite pareamento; confirme o código de seis dígitos no PC.
5. Teste primeiro a interface e a observação. Não habilite servos sem conferência física. Para visualizar sem poder comandar, use `/painel/acompanhar/`.

A câmera frontal geralmente não é liberada pelo Chrome em um endereço HTTP da LAN. O navegador avisa sobre isso. Acompanhar e usar expressões/poses existentes não depende dessa câmera. Se o endereço não abrir, verifique o IP, a rede e a regra de entrada do firewall para a porta 3000 apenas no perfil/rede privada do robô. O roteador não deve isolar o celular do PC.

## 2. Câmera frontal do celular (Android)
Abra `GERAR_APK_ANDROID.bat` no Windows. Requisitos: Node.js, JDK 21 (JAVA_HOME), Android SDK 35 (ANDROID_HOME), internet na primeira compilação. A compilação usa Capacitor e Gradle. Informe o IP:porta do PC. O APK de teste será gerado em `painel_app/celular/dist/`.

Transfira o APK que você gerou ao celular, instale e abra. Escolha Controlar pelo celular, faça o pareamento, vá à tela Webcam e permita a câmera. A aba usa o mesmo rastreamento adaptativo e a limitação dos alvos da revisão anterior. Se os modelos locais estiverem ausentes, execute `python preparar_visao_camera.py` no PC antes de testar (internet necessária). A conexão é local HTTP: use rede privada confiável, não exponha o servidor à internet. O aplicativo requer o PC ligado e não é um APK autônomo para os ESP32.

## 3. Segurança
A sessão física exige liberação explícita, um controlador por vez e permite ao PC retomar o controle. Pausar não é desligar a alimentação: mantenha acesso ao corte físico. Inicie sem carga, um membro por vez, na menor velocidade permitida e com espaço livre. Perda de rede e atraso não garantem parada instantânea; não use junto de pessoas durante a validação.

## 4. Validação desta edição
- 20 testes Python aprovados, 3 pulados, 1 falha de hash histórico do arquivo principal. O SHA-256 real `c840753c3237d259b757637de889e1ff0b53e5c646ec91d158cb7e6effc052fd` é idêntico no ZIP original, na revisão corrigida e nesta versão; não alteramos o arquivo principal nem a expectativa do teste.
- 5 testes Node da casca móvel aprovados. Sintaxe JS conferida.
- Pareamento de navegador LAN, aprovação exclusiva do PC, rejeição de comando sem token, revogação e controle simulado testados. Não houve envio de comandos físicos.
- Não há APK compilado neste ZIP: ambiente sem Android SDK/Gradle instalado e sem dependências completas. Testes de câmera, FPS, latência e servos no Android não executados. A versão anterior também não teve build Vite completo; os bundles corrigidos daquela versão foram preservados.

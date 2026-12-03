# Robertron Mobile — controle pareado e acompanhamento

O APK abre a interface atualizada do próprio servidor, em uma página local do Android que permite solicitar a câmera frontal. Não há controle direto dos ESP32: o PC continua como ponte. Controle exige pareamento aprovado no PC; acompanhamento não envia movimentos.

## Gerar APK no Windows
Na raiz do projeto, abra `GERAR_APK_ANDROID.bat` e informe o IP:porta do servidor (padrão 192.168.3.10:3000). Requer Node.js, JDK 21, Android SDK 35 e acesso às dependências na primeira compilação. Também é possível executar `npm ci` e `node gerar_apk.mjs 192.168.3.10:3000` nesta pasta.

Saída: `dist/Robertron-Mobile-<ip>.apk`. Instale apenas esse APK gerado por você. Assinatura local de teste; não é pacote de loja. Se o IP mudar, gere novamente. O APK baixa código do servidor por HTTP: use somente Wi-Fi privado confiável, sem redirecionamento de portas nem exposição pública. Não instale APK de origem desconhecida.

## Navegador
Com o servidor ligado, acesse `http://192.168.3.10:3000/painel/celular/` no celular; substitua pelo IP real configurado. O pareamento e os controles existentes funcionam sem APK em princípio; a câmera do celular normalmente é bloqueada em HTTP. Não desative as proteções do navegador para contornar isso. Para espelhamento, use o APK.

## Testes
`npm test` verifica configuração, permissões e restrições da casca. `testes/test_controle_remoto.py` testa a autorização no servidor com placas simuladas. A compilação Android e a câmera física precisam de validação no aparelho.

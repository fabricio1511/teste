# Robertron Motion Control · instalação passo a passo no PC do robô

Siga na ordem. **Instalar o app não basta**: o servidor precisa receber o código novo do painel,
porque é ele que serve `/painel/app` (app Windows) e `/painel/acompanhar` (celular).

Nada aqui movimenta o robô. Mesmo assim, mantenha o corte físico ao alcance.

---

## 1. Pare o servidor e faça backup

1. Feche o servidor do robô (a janela do Python).
2. Copie a pasta `robo_humanoide` inteira para outro lugar, com a data no nome.
   Exemplo: `robo_humanoide_backup_2026-11-25`. **Este backup é o caminho de volta.**
3. Confira se ninguém alterou o painel neste PC. Abra o PowerShell **dentro** de `robo_humanoide` e rode:

   ```powershell
   git status --short painel_robertao testes
   ```

   - Nenhuma linha começando com `M`: pode seguir.
   - Apareceu `M`: alguém mudou o painel neste PC. **Pare e avise** antes de copiar.

## 2. Atualize o código do painel

1. Extraia `Robertron_Motion_Control_v1.0.0.zip`.
2. Dentro dele, extraia `4_Codigo_fonte_robertron-motion-control.zip`. Sai uma pasta `robo_humanoide`.
3. Copie o **conteúdo** dessa pasta **por cima** da `robo_humanoide` do PC e aceite **substituir** os arquivos.

   Pelo PowerShell (troque os dois caminhos pelos seus):

   ```powershell
   robocopy "C:\caminho\extraido\robo_humanoide" "C:\caminho\do\robo\robo_humanoide" /E
   ```

   - **Não** use `/MIR` e **não** apague a pasta antiga.
   - O zip não traz `dados_locais`, `.env`, tokens, gravações, modelos nem firmwares.
     Copiando por cima, tudo isso continua no lugar.

O que muda: 18 arquivos do painel são substituídos (`painel_robertao`, alguns testes e três arquivos
do painel antigo) e entram arquivos novos (app compilado, testes, `iniciar_servidor.py`, documentos).
O arquivo principal do servidor, os firmwares e os bancos **não mudam**.

## 3. Só se o IP do PC não for 192.168.3.10

Crie o arquivo `dados_locais\controlador.json` com o IP real do PC na rede do robô
(rode dentro de `robo_humanoide`, trocando `XX`):

```powershell
Set-Content dados_locais\controlador.json '{"ip": "192.168.3.XX"}' -Encoding utf8
```

Nesse caso, o APK do celular precisa ser gerado de novo para esse IP
(`painel_app\celular\README.md`, comando `node gerar_apk.mjs IP:3000`).

## 4. Ligue o servidor

Do jeito de sempre:

```powershell
py -3.14 robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py
```

Ou pelo inicializador novo, que também escuta em `127.0.0.1` (ajuda a webcam no navegador):

```powershell
py -3.14 iniciar_servidor.py
```

No navegador **deste PC**, confira (troque `IP` pelo IP do PC):

| Endereço | Deve abrir |
|---|---|
| `http://IP:3000/painel/app` | o app novo |
| `http://IP:3000/painel` | o painel antigo, igual a antes |
| `http://IP:3000/painel/acompanhar` | a página do celular |

## 5. Instale o app Windows

1. Execute `1_Instalador_Windows\Robertron Motion Control Setup 1.0.0.exe`.
   O Windows avisa "editor desconhecido": clique em **Mais informações → Executar assim mesmo**.
2. Na primeira abertura, digite `IP:3000`, clique **Testar conexão** e depois **Salvar e abrir**.
3. O teste deve listar os quatro membros. Isso só lê o servidor; não envia nada ao robô.

## 6. Instale no celular (só acompanhamento)

1. Passe `2_Celular_APK\Robertron-Acompanhamento-192-168-3-10.apk` para o celular.
2. Permita instalar de **fontes desconhecidas** e instale.
3. O celular precisa estar no **mesmo Wi-Fi** do robô. Ele não comanda nada.

## 7. Teste físico

Siga `3_Documentos\ROTEIRO_TESTE_FISICO.md`: um membro por vez, a 10 °/s, com o corte físico
ao alcance. Anote os sentidos de movimento que não batem com a ilustração.

---

## Se algo der errado: voltar ao que era

1. Feche o servidor.
2. Apague a `robo_humanoide` atualizada.
3. Coloque o backup do passo 1 no lugar, com o nome `robo_humanoide`.
4. Ligue o servidor como antes. O painel antigo volta exatamente como estava.

## Dúvidas rápidas

- **"Incerto" num membro:** o comando pode ter chegado. Ele não é repetido. Clique **Conectar** e confira o robô.
- **"Servidor sem resposta" no app:** confira se o servidor está ligado. Sem contato, as placas pausam sozinhas.
- **Pausar × Desligar sinais:** Pausar mantém a posição com sinal; Desligar sinais solta os servos (a carga pode cair).
- **Parada de emergência:** é sempre o corte físico de energia.

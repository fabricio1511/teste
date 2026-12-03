# Painel Robertao e Git — 18/11/2026

## Acesso neste PC

Abra http://127.0.0.1:3000/painel e atualize com Ctrl+F5.
O painel pertence ao mesmo FastAPI do Robertao; nao existe um segundo servidor.
O Python do servidor e `C:/Users/flavi/AppData/Local/Programs/Python/Python314/python.exe`.
O comando `python` do terminal atualmente aponta para outro ambiente (3.15), sem as dependencias do projeto.

- **Conexao e habilitacao:** consultar a cabeca, conferir alimentacao, escolher o tempo, habilitar/retomar e entrar em manutencao.
- **Bancada e editor:** sliders, velocidade geral, expressoes, edicao supervisionada e parada. O desenho acompanha os angulos da previa ou os ultimos angulos comandados confirmados; nao representa uma medicao fisica.
- **Programacao de sequencias:** keyframes, verificacao e simulacao. Nao executa uma sequencia fisica automaticamente.
- **Seguranca restrita:** usa a mesma senha da calibracao, mostra a ultima falha e o motivo de parada informado pela placa.
- **Calibracao restrita:** limites e iniciais, aplicados na proxima habilitacao.

Selecionar cabeca, braco ou tronco aproxima o desenho daquele membro. Os membros ainda sem transporte fisico continuam apenas na previa. O eixo vertical da cabeca permanece bloqueado ate receber seus angulos.

## Diagnostico e protecoes temporarias

O painel continua compativel com a V5.23 instalada. Para alterar as tres protecoes abaixo, e necessaria a V5.24, preparada e compilada, **ainda nao instalada**:

1. Pausa por ausencia de contato do controle conjunto (1 segundo).
2. Pausa por desconexao Wi-Fi.
3. Pausa ao encerrar o prazo da habilitacao.

Na aba restrita, caixas marcadas mantem a protecao ativa. Uma excecao exige autenticacao e confirmacao presencial, dura 15, 30 ou 60 segundos e expira no relogio da ESP32, mesmo sem navegador ou Python. Contatos periodicos nao renovam esse prazo. Restaurar reativa todas; bloquear o acesso apenas encerra o login e nao cancela uma excecao em andamento. O aviso no topo informa a ultima leitura e nao confirma restauracao sem resposta da placa.

Isso vale para o controle conjunto de 17 canais. Limites calibrados, autenticacao, identidade/boot/sessao, parada manual e bloqueio de eixo nao calibrado permanecem ativos. Nao desativa brownout nem protecoes eletricas. Restaurar protecoes vencidas pode pausar imediatamente a sessao; nenhuma excecao habilita ou retoma motores automaticamente.

A causa da interrupcao em alta velocidade permanece **nao comprovada**. O painel registra boot, ultimo motivo de parada, velocidade e maior ciclo conhecido, para distinguir watchdog, prazo, reinicio e ausencia de resposta. Esses dados nao medem tensao. A ultima falha fica na memoria do Python e se perde no reinicio.

## Git local

Executavel: `C:/Program Files/Git/cmd/git.exe`. Nao foi configurado remoto nem realizado envio a internet.

O commit `e09927a`, identificado pela tag `baseline-v523`, preserva o ponto anterior a estas alteracoes. A branch `painel-v524` contem esta entrega. Use Git para comparar codigo; uma reversao de software nao regrava nem reverte o firmware instalado. Credenciais, SQLite, audios, dumps e binarios ficam fora do Git. Arquivos historicos nao revisados continuam fora do conjunto versionado.

No PowerShell:

```powershell
& 'C:/Program Files/Git/cmd/git.exe' log --oneline -5
& 'C:/Program Files/Git/cmd/git.exe' diff baseline-v523 -- painel_robertao
& 'C:/Users/flavi/AppData/Local/Programs/Python/Python314/python.exe' -B -m unittest discover -s testes -q
```

## Verificacao

179 testes Python passaram. Seis modulos JavaScript foram executados em V8 com DOM simulado: animacao da mandibula/dedos, zoom por membro, troca de aba e compatibilidade V5.23/V5.24 passaram, sem acesso a rede ou atuadores. A V5.24 compilou e a imagem passou na verificacao esptool. Nao foi realizado teste visual em navegador real nem teste fisico desta entrega.

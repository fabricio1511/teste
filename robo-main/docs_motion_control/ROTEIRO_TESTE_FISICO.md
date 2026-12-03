# Robertron Motion Control · roteiro de teste físico (para o responsável)

Executar com **supervisão presencial**, estrutura apoiada, espaço livre e **corte físico ao alcance**.
Anote PASSOU / FALHOU em cada item. Ao menor comportamento inesperado: **corte físico**, depois anote.

## 0. Preparação
- [ ] Backup dos três bancos em `dados_locais` (cópia com data).
- [ ] Servidor iniciado; painel antigo `/painel` abre (caminho de volta).
- [ ] App Windows instalado; primeira abertura com IP e porta; **Testar conexão** mostra os 4 membros.
- [ ] Barra superior sem "CONTROLE REAL". Se houver aviso de tempo suspenso, decidir antes de seguir.

## 1. Conectar (não deve mover nada)
- [ ] Início → Conectar. Os 4 membros aparecem como "Consultado" com o firmware esperado. **Nenhum movimento.**

## 2. Um membro por vez, velocidade baixa (10 °/s)
Para cada membro (cabeça, braço esquerdo, braço direito, tronco):
- [ ] Liberar só esse membro (tempo 60 s). Observar o movimento até as posições iniciais.
- [ ] Controle: mover **uma** articulação poucos graus. O sentido real bate com a ilustração? (anote os que não batem)
- [ ] **Pausar** na barra: a posição se mantém com força.
- [ ] Liberar de novo (retomar) e **Desligar sinais**, com a estrutura apoiada: os servos perdem a força.

## 3. Proteções
- [ ] Com um membro liberado, **fechar o app**: o aviso aparece; "Pausar e fechar" pausa o robô.
- [ ] Minimizar a janela com membro liberado: o robô pausa.
- [ ] Tirar o cabo de rede ou desligar o Wi-Fi do PC: o robô pausa sozinho em cerca de 1 s (sem retomar).
- [ ] Reiniciar uma placa com o membro liberado: o app pausa e pede nova consulta; nada é repetido.
- [ ] Esperar o prazo de liberação (se ativo): o membro pausa no tempo escolhido.

## 4. Funções
- [ ] Expressões: executar Neutra e Piscar com a cabeça liberada.
- [ ] Poses: salvar uma pose, executá-la; sequência de 2 poses com 500 ms.
- [ ] Webcam: prévia; iniciar com 5 °/s; sair do quadro → pausa em cerca de 0,4 s.
- [ ] Velocidade 0 (direta) **só** depois dos itens acima, com amplitude pequena.

## 5. Celular
- [ ] APK aberto no Wi-Fi do robô mostra os estados e o robô. Não há botões de comando.
- [ ] Bloquear, fechar ou tirar o Wi-Fi do celular durante um controle no PC: **nada muda** no robô.
- [ ] Outro aparelho tentando comandar é recusado (o app do celular nem oferece essa opção).

## 6. Fim
- [ ] Desligar sinais de todos; corte físico; comparar os bancos com o backup (devem ser iguais, salvo o que você salvou).

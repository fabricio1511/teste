# Tronco: modo padrão instalado em 19/11/2026

O usuário informou que todos os testes físicos da V6.3 passaram e escolheu liberar os seis canais juntos. Essa confirmação é do responsável; esta etapa foi validada offline, sem comandos aos servos.

## Controles

Na V6.4: Conexão → Conectar tronco → Liberar os seis servos. No editor, selecionar Tronco mostra os seis sliders e a velocidade própria de 1 a 180 graus/s, independente da cabeça. É velocidade de comando, não velocidade física máxima medida. Desligar cancela o PWM com OE e FULL-OFF, mantendo ESP32/rede e alimentação de potência ligados. A primeira liberação pode mover os seis servos aos iniciais configurados. Retomar conserva as posições comandadas.

| Canal PCA | Servo | Mínimo | Máximo | Centro/inicial padrão |
|---|---|---:|---:|---:|
| CH0 | Lateral direito | 120 | 180 | 180 |
| CH1 | Lateral esquerdo | 120 | 180 | 180 |
| CH2 | Frontal direito | 90 | 180 | 180 |
| CH3 | Frontal esquerdo | 90 | 180 | 180 |
| CH4 | Inclinação | 105 | 150 | 129 |
| CH5 | Rotação | 0 | 180 | 95 |

Os limites vêm do código V6.1 recebido. Foi removida a janela artificial de bancada, preservando esses limites mecânicos. PCA 0x40, SDA21/SCL22, OE GPIO27 com pull-up, 50 Hz, oscilador 25 MHz e pulsos 544–2400 us preservados. Limites por eixo não comprovam ausência de colisões entre membros.

## Edição e temporizadores

Na aba de ajuste de ângulos com senha, os seis servos permitem editar mínimo, máximo, centro e inicial dentro das cercas originais. Salvar não movimenta; exige tronco conectado e sinais desligados. A próxima liberação explícita envia a configuração ao firmware, somente em RAM. Revisões SQLite antigas recebem os novos eixos sem perder ajustes anteriores da cabeça.

Em Segurança, com a mesma autenticação, o botão específico do tronco suspende simultaneamente contato de 1 s, perda de Wi-Fi e prazo da sessão PWM. A suspensão dura até restaurar explicitamente ou reiniciar a ESP32; o banner informa a condição. Fechar o navegador ou sair da conta não restaura os tempos. A suspensão não habilita, não retoma e não envia ângulos. Proteções contra falha da PCA, limites mecânicos e parada manual continuam ativas. O boot restaura todos os temporizadores e inicia em manutenção, OE HIGH, sem inicializar PCA. Os ajustes temporários existentes da cabeça foram preservados.

## Compatibilidade e instalacao concluida

O mesmo FastAPI e banco são usados; o servidor principal, Qwen, áudio, câmera e firmware da cabeça não foram alterados. A V6.2/V6.3 continua com seu contrato de bancada. O painel só oferece liberação conjunta e maior velocidade física ao reconhecer a V6.4 exata, MAC e mapa corretos. Não tenta regravar firmware nem repetir comandos sem confirmação.

Nova versão: `firmware/tronco/ROBERTAO_TRONCO_V6_4_PADRAO_2026_11_19/`. Binário e credenciais permanecem nos diretórios locais ignorados. Destino planejado app1/0x150000, slot 1.310.720 bytes, preservando V6.3/app0 e o setor ativo de seleção; seleção real deve ser reconferida antes do upload. OTA é porta3232. Identidade esperada: MAC28:05:A5:30:D1:34, último DHCP192.168.3.110, COM3 prevista para USB.

Upload requer autorização específica e fonte externa/PCA inteira/todos os servos desligados, somente ESP32 no USB, sem USB e fonte simultâneos. Instalacao USB autorizada e concluida: V6.4/app1 em0x150000, seletor0xF000/seq4 verificado. V6.3/app0 e antigo setor0xE000 tiveram digest reconferido e estao preservados. Depois de instalar: consultar versão/boot/slot em manutenção sem habilitar. Teste físico somente pelo responsável. Para voltar, a V6.3/app0 e seus metadados devem ser reconferidos antes de selecionar a imagem antiga, com motores desenergizados; não há dump integral de 4 MB concluído. Há backups seletivos e versões compiladas anteriores.

## Verificações

Baseline: 229 testes passando. Regressão atual: 238 testes Python/FastAPI/V8 passando, incluindo seis canais, lote inválido sem envio parcial, ACK perdido sem repetição, autenticação/CSRF, velocidade independente, calibrações antigas e suspensão sem ativação automática. Arduino core3.3.12: compilação concluída, uso informado pelo compilador 1.027.547/1.310.720 bytes. Nenhuma validação elétrica, de PWM real ou movimento físico foi executada pelo agente nesta etapa. Fonte principal preservada: SHA-256 aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1.

Branch `tronco-padrao`; cópias anteriores em `backups_locais/20261119_tronco_padrao`. Para revisão dos arquivos e hashes do aplicativo, consultar o manifesto V6.4 e o diff V6.3→V6.4.

## Conferencia apos upload

Em19/11/2026 a V6.4 iniciou por USB, em manutencao. Serial e API confirmaram PWM desabilitado, todos os seis angulos comandados em-1, sessao0/comando0 e nenhuma falha PCA travada. O painel reconheceu firmware, MAC, app1 e modo padrao com velocidade1-180. A PCA permanece sem inicializar, como esperado com VCC/V+ desligados. Nenhum comando de habilitacao, alvo ou movimento foi enviado.

O TP-Link havia sido removido; apos o usuario recolocar, reconectado ao perfil RoboSenai4AT: PC192.168.3.10 e tronco192.168.3.110. Mesmo servidor PID17024 na porta3000, pagina e rotas funcionais. Atualizar o navegador com Ctrl+F5. Para usar pela fonte, retirar o USB antes; depois seguir Conexao > Conectar tronco > Liberar os seis servos > Editor/Tronco. O primeiro habilitar pode mover todos aos iniciais configurados. Evidencia: evidencias_testes/2026-11-19_tronco_v64_apos_usb.json. Validacao fisica da nova versao nao executada pelo agente.

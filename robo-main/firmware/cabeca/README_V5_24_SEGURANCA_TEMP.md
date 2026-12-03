# V5.24-SEGURANCA-TEMP-2026-11-18 — preparada, NAO instalada

Derivada da V5.23, preserva os angulos, pinagem, interpolador e fila temporaria. A API unificada passa de 3 para 4; a nova API de seguranca e 1. Permite excecoes autenticadas de 15/30/60 segundos para contato, Wi-Fi e prazo da sessao. Restauracao local por millis(), sem renovacao pelo heartbeat; padroes reativados no boot, manutencao e expiracao. Limites e parada manual permanecem ativos. A acao de configuracao nao habilita motores, nao muda velocidade e nao envia alvos.

Imagem local: `artefatos_locais/v524_seguranca_temp/ROBERTAO_CABECA_V5_24_SEGURANCA_TEMP_2026_11_18.ino.bin`.

- Bytes: 1077440; slot real conhecido: 1310720.
- SHA-256: `dec28741b82f596ee3accb3b921bd70607c96e7ca46d37a2ef06316135311b31`.
- Compilacao ESP32 core3.3.12: passou; checksum e hash internos esptool: validos.
- Destino planejado: cabeca192.168.3.107, MAC F4:2D:C9:71:87:5C, OTA3232; app0/0x10000, substituindo V5.22. Confirmar novamente identidade, slot e versao antes de qualquer envio.
- Preservar V5.23/app1, bootloader, tabela e backups; atualizar selecao OTA apenas pelo procedimento autorizado.

Nao houve upload nem comando fisico. Precisa de autorizacao especifica, com fonte externa/PCA inteira/todos os servos desligados e cabeca somente USB, sem USB/fonte simultaneos. Reboot em manutencao, sem inicializar PCA nem anexar servos. Retorno a V5.23 somente por procedimento autorizado; codigo versionado nao equivale a rollback da placa.

O timeout de alta velocidade ainda nao teve causa comprovada. Esta versao permite diagnostico supervisionado; nao comprova correcao eletrica nem elimina reinicios por alimentacao.

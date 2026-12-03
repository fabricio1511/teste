# Revisão de latência V3

A webcam do painel moderno (desktop e celular) solicita 60 FPS quando disponível, começa com largura de inferência de 384 px (antes 480), reduz adaptativamente até 256 px sob carga e sobe de qualidade gradualmente após pelo menos 5 segundos com processamento rápido. O descarte de resultado antigo passou de 350 para 250 ms. O indicador Visão inclui captura do bitmap, ida e volta do Worker e leitura dos resultados; não mede atraso do sensor, rede ou servo. A câmera continua com apenas um quadro em análise por vez.

Preservados: firmware, calibração, limites, confirmação física, filtros e cadência de comunicação de 180 ms. O painel legado não foi alterado. Os bundles web existentes foram atualizados diretamente junto do TypeScript; não foi executado build Vite completo. Não há APK novo.

Validação: node --check nos dois bundles alterados; testes Python camera_control (3 aprovados, 3 pulados) e limites_servos (8 aprovados, 2 pulados). Não houve teste físico, câmera real, Android nem medição antes/depois.

Faça backup, preserve dados_locais e execute INICIAR_COM_LOG.bat. Abra /painel/app/ no PC ou siga LEIA_ME_MOBILE.md no celular. Atualize a página sem cache (Ctrl+F5 no PC). Teste primeiro a prévia sem habilitar servos, compare qps e ms, confira precisão e perda de rastreamento; depois, somente com espaço livre, corte físico acessível, velocidade baixa e um membro por vez. Se piorar, retorne à versão anterior.

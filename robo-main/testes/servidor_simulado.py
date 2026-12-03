"""Servidor de desenvolvimento: o MESMO painel com as quatro placas SIMULADAS.

Nao importa o arquivo principal, nao carrega IA e nunca abre conexao com placas reais.
Escuta somente em 127.0.0.1. Usa copias temporarias dos bancos; os originais nao mudam.
Senha da area restrita, so neste simulador: definida em SENHA_SIMULADOR abaixo.

    python testes/servidor_simulado.py [porta]
"""
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "testes")]

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from painel_robertao.api import registrar_painel  # noqa: E402
from painel_robertao.calibracao import Calibration  # noqa: E402
from simulador_placas import Robo  # noqa: E402

SENHA_SIMULADOR = "simulador-local"


def criar_app(pasta):
    pasta = Path(pasta)
    for nome in ("painel_simulacao.sqlite3", "painel_simulacao_calibracoes.sqlite3", "painel_simulacao_tempos.sqlite3"):
        origem = RAIZ / "dados_locais" / nome
        if origem.is_file():
            shutil.copy2(origem, pasta / nome)
    sal = secrets.token_bytes(16)
    (pasta / "auth.json").write_text(json.dumps(dict(
        salt=sal.hex(), iterations=200000,
        hash=hashlib.pbkdf2_hmac("sha256", SENHA_SIMULADOR.encode(), sal, 200000).hex())))
    app = FastAPI(title="Robertron - painel com placas simuladas")
    saude = lambda: {"health": {"status": "ok", "uptime_s": 1, "cameras": {"esquerda": {"conectada": False, "idade_jpeg_s": None}}}}
    with patch("painel_robertao.extras_api.Calibration", lambda caminho, _auth: Calibration(caminho, pasta / "auth.json")):
        servicos = registrar_painel(app, saude, pasta / "painel_simulacao.sqlite3")
    robo = Robo(pasta).ligar(servicos)

    @app.get("/simulador/comandos", include_in_schema=False)
    def comandos():
        return robo.comandos()

    @app.post("/simulador/falha/{membro}/{tipo}", include_in_schema=False)
    def falha(membro: str, tipo: str):
        """Injeta falhas nas placas SIMULADAS (Wi-Fi, reinicio, queda de tensao) para testar o app."""
        if membro not in robo.placas:
            return {"erro": "membro"}
        robo.falha(membro, tipo)
        return {"ok": True, "membro": membro, "tipo": tipo}

    return app, robo


if __name__ == "__main__":
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 3100
    with tempfile.TemporaryDirectory() as pasta:
        app, _ = criar_app(pasta)
        print(f"SIMULADOR: http://127.0.0.1:{porta}/painel/app  (placas simuladas; nada real)")
        # ROBERTRON_SIM_HOST: só para testar o celular simulado por outro endereço (placas continuam simuladas).
        uvicorn.run(app, host=os.environ.get("ROBERTRON_SIM_HOST", "127.0.0.1"), port=porta, log_level="warning")

"""Inicializador externo do servidor do Robertron (nao altera o arquivo principal).

Carrega o MESMO app FastAPI de robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py, no MESMO
processo e porta 3000, e escuta em dois enderecos ao mesmo tempo:
  - 127.0.0.1: a webcam do painel exige origem local/segura no navegador;
  - o IP do PC na rede do robo (dados_locais/controlador.json ou o padrao de sempre).
Nao abre para a internet nem para toda a rede (0.0.0.0). Quem pode comandar continua
definido em painel_robertao/controlador.py.

    python iniciar_servidor.py
"""
import asyncio
import importlib
import socket
import sys
from pathlib import Path

import uvicorn

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from painel_robertao.controlador import PERMITIDOS  # noqa: E402

PORTA = 3000
MODULO = "robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC"


def enderecos():
    """127.0.0.1 e o IPv4 configurado do PC (nunca curinga)."""
    return ["127.0.0.1"] + sorted(h for h in PERMITIDOS if h not in {"127.0.0.1", "::1"})


def abrir(host, porta):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if hasattr(socket, "SO_EXCLUSIVEADDRUSE") else socket.SO_REUSEADDR, 1)
    s.bind((host, porta))
    return s


def iniciar(modulo=MODULO, porta=PORTA):
    soquetes = []
    for host in enderecos():
        try:
            soquetes.append(abrir(host, porta))
            print(f"[INICIALIZADOR] escutando em http://{host}:{porta}", flush=True)
        except OSError as erro:
            # IP da rede ausente neste momento (ex.: Wi-Fi caiu): segue so com o local.
            print(f"[INICIALIZADOR] nao foi possivel usar {host}:{porta} ({erro.strerror or erro}).", flush=True)
    if not soquetes:
        raise SystemExit("Nenhum endereco disponivel; o servidor nao foi iniciado.")
    app = importlib.import_module(modulo).app  # executa o arquivo principal como modulo
    servidor = uvicorn.Server(uvicorn.Config(app, access_log=False))
    asyncio.run(servidor.serve(sockets=soquetes))


if __name__ == "__main__":
    iniciar(*(sys.argv[1:2] or [MODULO]))

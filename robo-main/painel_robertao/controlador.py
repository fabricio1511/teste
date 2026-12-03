"""Unico lugar que define quem pode comandar: o proprio PC e um IP exato configurado.

`dados_locais/controlador.json` (ignorado pelo Git) pode trocar o IP, ex. {"ip": "192.168.3.10"}.
Sem arquivo, vale o endereco usado ate hoje. Arquivo invalido restringe ao proprio PC;
nunca aceita faixa, curinga, nome de host ou endereco publico. Lido uma vez, ao iniciar.
"""
import ipaddress
import json
from pathlib import Path

from fastapi import HTTPException

PADRAO = "192.168.3.10"
LOCAIS = frozenset({"127.0.0.1", "::1"})
ARQUIVO = Path(__file__).resolve().parents[1] / "dados_locais" / "controlador.json"


def carregar(arquivo=ARQUIVO):
    try:
        texto = Path(arquivo).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return LOCAIS | {PADRAO}
    except OSError:
        return LOCAIS
    try:
        valor = json.loads(texto).get("ip")
        ip = ipaddress.IPv4Address(valor) if isinstance(valor, str) else None
    except (ValueError, AttributeError):
        ip = None
    if ip is None or not ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_multicast \
            or ip.is_link_local or ip.packed[-1] in (0, 255):
        return LOCAIS
    return LOCAIS | {str(ip)}


PERMITIDOS = carregar()


def autorizado(request):
    return bool(request.client) and request.client.host in PERMITIDOS


def exigir(request, mensagem=None):
    if not autorizado(request):
        raise HTTPException(403, mensagem) if mensagem else HTTPException(403)

"""Versoes LEDBOOT (27/11/2026): mesmo protocolo das versoes instaladas antes, so com o LED da placa
piscando 10 s no boot (diagnostico de reinicio). O transporte de cada placa troca o nome pelo da
versao equivalente, para que todas as conferencias existentes (contratos, mapas, limites) continuem
valendo sem alteracao; o nome real fica em 'firmware_instalado' (exibido no monitoramento)."""

EQUIVALENTES = {
    "V5.31-LEDBOOT-2026-11-27": "V5.30-HORIZONTAL9-2026-11-24",
    "V6.8-LEDBOOT-TRONCO-2026-11-27": "V6.7-DIAGNOSTICO-TRONCO-2026-11-26",
    "V7.5-LEDBOOT-ESQUERDO-2026-11-27": "V7.4-DIAGNOSTICO-ESQUERDO-2026-11-26",
    "V6.5-LEDBOOT-DIREITO-2026-11-27": "V6.4-DIAGNOSTICO-LIMITES-DIREITO-2026-11-26",
}


def normalizar(resposta):
    """Resposta da placa com o nome da versao equivalente (o real fica em 'firmware_instalado')."""
    if isinstance(resposta, dict) and resposta.get("firmware") in EQUIVALENTES:
        return {**resposta, "firmware_instalado": resposta["firmware"], "firmware": EQUIVALENTES[resposta["firmware"]]}
    return resposta

"""Primeira bancada fisica: horizontais em centro +/-2, um passo por clique."""
import json
from .catalogo import BY_ID


def step_eye(hardware, joint, step):
    if joint not in {"olho_d_h", "olho_e_h"} or type(step) is not int or step not in {-1, 1}:
        raise ValueError("Somente horizontais dos olhos, passo inteiro -1 ou +1.")
    with hardware.control_lock:
        if not hardware.locally_approved("liberar_bancada_olhos_h"):
            raise ValueError("Bancada horizontal ainda nao liberada.")
        result = hardware.refresh()
        h = result["head"]
        if not result.get("can_control_head_manual_h"):
            raise ValueError("Exige V5.12, PWM habilitado, tracking desarmado e liberacao especifica.")
        if h.get("manual_eixo") not in {"nenhum", joint}:
            raise ValueError("Sessao reservada a outro eixo. Desabilite PWM e inicie nova sessao.")
        current = h.get("posicoes_comandadas", {}).get(joint)
        target = h.get("alvos", {}).get(joint)
        center = BY_ID["cabeca." + joint]["rest"]
        if type(current) is not int or current != target or not center - 2 <= current + step <= center + 2:
            raise ValueError("Alvo pendente ou passo fora do envelope de bancada.")
        if any(type(h.get(k)) is not int for k in ["boot_id", "ultimo_comando", "sessao_pwm"]) or h["sessao_pwm"] < 1:
            raise ValueError("Sessao ou sequencia invalida.")
        config = json.loads(hardware.config_path.read_text(encoding="utf-8-sig"))
        try:
            hardware.transport(config, "/api/bancada/h/alvo", {
                "eixo": joint, "angulo": current + step, "boot_id": h["boot_id"],
                "sessao_pwm": h["sessao_pwm"], "comando_id": h["ultimo_comando"] + 1,
                "confirmacao": "BANCADA_H_UM_EIXO"})
        except Exception:
            hardware.observation = {"state": "unavailable", "observed_at": None}
            raise ValueError("Resposta perdida; nao houve repeticao ou nova habilitacao. Consulte o estado.") from None
        return hardware.refresh()

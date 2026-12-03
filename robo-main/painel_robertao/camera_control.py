"""Limites e arquivos locais do modo camera. Nenhuma inferencia atua diretamente."""
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

from .bracos_spec import AXES as ARM_AXES
from .catalogo import BY_ID
from .tronco_spec import AXES as TRUNK_AXES

ROOT = Path(__file__).resolve().parents[1] / "dados_locais" / "vision"
ASSETS = {
    "vision_bundle.mjs", "vision_wasm_internal.js", "vision_wasm_internal.wasm",
    "vision_wasm_nosimd_internal.js", "vision_wasm_nosimd_internal.wasm",
    "face_landmarker.task", "hand_landmarker.task", "pose_landmarker_lite.task",
    # Visão do robô: detector de pessoas e objetos (80 classes COCO), roda no aparelho que olha.
    "efficientdet_lite0.tflite",
}
# Rotacao do ombro e rotacao do tronco nao foram solicitadas para este modo.
# Olhos de volta (01/12): replica da cabeca pela webcam e "seguir com o olhar" a pessoa marcada.
# Na visao do robo eles continuam opcionais na replica (movem a propria camera).
AXES = {key for key in BY_ID if key.startswith("cabeca.")}
AXES.update(axis["joint"] for arm in ARM_AXES.values() for axis in arm if axis["id"] != 7)
AXES.update(axis["joint"] for axis in TRUNK_AXES if axis["id"] != 5)

TRANSPORT_AXES = {
    "/painel/api/v1/hardware/head/unified": {k.split(".")[1]:k for k in AXES if k.startswith("cabeca.")},
    "/painel/api/v1/trunk/control": {str(a["id"]):a["joint"] for a in TRUNK_AXES if a["joint"] in AXES},
    **{f"/painel/api/v1/arms/{side}/control": {str(a["id"]):a["joint"] for a in rows if a["joint"] in AXES}
       for side, rows in ARM_AXES.items()},
}


def camera_limits(calibration):
    snapshot = calibration.read()
    approved = calibration.approved_bounds()
    result = {}
    blocked = {}
    for key in sorted(AXES):
        saved = snapshot["joints"][key]
        fence = approved.get(key, BY_ID[key])
        if any(type(saved.get(k)) is not int for k in ("min", "max", "rest")):
            blocked[key] = dict(name=BY_ID[key]["name"], reason="Calibracao incompleta")
            continue
        low, high = max(saved["min"], fence["min"]), min(saved["max"], fence["max"])
        if low <= saved["rest"] <= high:
            result[key] = dict(name=BY_ID[key]["name"], min=low, max=high, rest=saved["rest"])
        else:
            blocked[key] = dict(name=BY_ID[key]["name"],
                                reason="Neutro salvo fora da cerca efetiva",
                                saved_rest=saved["rest"], min=low, max=high)
    return dict(revision=snapshot["revision"], axes=result, blocked=blocked)


def validate_camera_command(calibration, path, revision, payload):
    """Rele a cerca salva para cada comando gerado pela camera."""
    if not isinstance(payload, dict):
        raise HTTPException(422, "Comando da camera invalido.")
    limits = camera_limits(calibration)
    if str(limits["revision"]) != revision:
        raise HTTPException(409, "Calibracao alterada. Encerre o teste e consulte novamente.")
    speed = payload.get("speed")
    targets = payload.get("targets")
    if payload.get("resume_command") is not None:
        action = "retomar" if path.endswith("/head/unified") else "habilitar"
        if (path not in TRANSPORT_AXES or payload.get("action") != action or
                payload.get("confirmed") is not True or targets or
                type(payload["resume_command"]) is not int or payload["resume_command"] < 0 or
                type(speed) is not int or not 0 <= speed <= 180):
            raise HTTPException(422, "Retomada da camera invalida.")
        return
    if (path not in TRANSPORT_AXES or payload.get("action") != "alvos" or
            type(speed) is not int or not 0 <= speed <= 180 or
            not isinstance(targets, dict) or not targets):
        raise HTTPException(422, "Comando de camera aceita alvos do membro e velocidade de 0 a 180 graus/s.")
    for axis, angle in targets.items():
        bounds = limits["axes"].get(TRANSPORT_AXES[path].get(axis))
        if bounds is None or type(angle) is not int or not bounds["min"] <= angle <= bounds["max"]:
            raise HTTPException(409, "Alvo da camera fora dos limites atuais.")


def register_camera_control(router, calibration):
    @router.get("/painel/api/v1/camera-control/limits")
    def limits():
        return camera_limits(calibration)

    @router.get("/painel/vision/{filename}", include_in_schema=False)
    def vision_asset(filename: str):
        if filename not in ASSETS or not (ROOT / filename).is_file():
            raise HTTPException(404, "Arquivos locais do MediaPipe indisponiveis.")
        mime = {
            ".js":"text/javascript", ".mjs":"text/javascript",
            ".wasm":"application/wasm", ".task":"application/octet-stream",
            ".tflite":"application/octet-stream",
        }
        return FileResponse(ROOT / filename, media_type=mime[Path(filename).suffix])

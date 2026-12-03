"""Validacao e interpolacao puras. Nao importa sockets, Serial ou adaptadores reais."""
import math
from contextvars import ContextVar
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .catalogo import BY_ID, CALIBRATION_REVISION


FAIXAS_CALIBRADAS = ContextVar("faixas_calibradas", default=None)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Keyframe(StrictModel):
    time_ms: int = Field(ge=0, le=120000, strict=True)
    targets: dict[str, float] = Field(min_length=1, max_length=40)


class Movement(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    profile: Literal["linear", "smooth"] = "smooth"
    calibration_revision: str = CALIBRATION_REVISION
    keyframes: list[Keyframe] = Field(min_length=2, max_length=200)

    @model_validator(mode="after")
    def validate_path(self):
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Nome vazio.")
        if self.calibration_revision != CALIBRATION_REVISION:
            raise ValueError("Referencia de calibracao diferente; revisar antes de importar.")
        first = self.keyframes[0]
        if first.time_ms != 0:
            raise ValueError("O primeiro keyframe deve estar em 0 ms.")
        keys = set(first.targets)
        previous = -1
        calibradas = None
        for frame in self.keyframes:
            if frame.time_ms <= previous:
                raise ValueError("Tempos devem ser estritamente crescentes.")
            previous = frame.time_ms
            if set(frame.targets) != keys:
                raise ValueError("Todos os keyframes devem conter as mesmas juntas.")
            for id, angle in frame.targets.items():
                joint = BY_ID.get(id)
                if not joint or not joint["simulation_enabled"]:
                    raise ValueError("Junta desconhecida ou sem calibracao para simulacao: " + id)
                if not math.isfinite(angle):
                    raise ValueError("Angulo fora dos limites de referencia: " + id)
                if joint["min"] <= angle <= joint["max"]:
                    continue
                # Fora da referencia antiga: aceita se estiver na faixa salva da
                # calibracao em uso (somente dentro de uma requisicao do painel).
                if calibradas is None:
                    leitor = FAIXAS_CALIBRADAS.get()
                    calibradas = leitor() if leitor else {}
                faixa = calibradas.get(id) or {}
                if not (type(faixa.get("min")) is int and type(faixa.get("max")) is int
                        and faixa["min"] <= angle <= faixa["max"]):
                    raise ValueError("Angulo fora dos limites de referencia: " + id)
        return self


class SaveRequest(StrictModel):
    movement: Movement
    expected_revision: int | None = Field(default=None, ge=1)


class SimulationRequest(StrictModel):
    movement: Movement
    execution: Literal["simulation"] = "simulation"


class ImportRequest(StrictModel):
    schema_version: Literal[1]
    movement: Movement
    checksum: str


def pose_at(movement: Movement, time_ms: float):
    frames = movement.keyframes
    if time_ms <= 0:
        return dict(frames[0].targets)
    for a, b in zip(frames, frames[1:]):
        if time_ms <= b.time_ms:
            u = (time_ms - a.time_ms) / (b.time_ms - a.time_ms)
            if movement.profile == "smooth":
                u = u * u * (3 - 2 * u)
            return {id: round(angle + (b.targets[id] - angle) * u, 3)
                    for id, angle in a.targets.items()}
    return dict(frames[-1].targets)


def trajectory_report(movement: Movement):
    peaks = {id: {"velocity_deg_s": 0.0, "acceleration_deg_s2": 0.0}
             for id in movement.keyframes[0].targets}
    for a, b in zip(movement.keyframes, movement.keyframes[1:]):
        duration = (b.time_ms - a.time_ms) / 1000
        for id, angle in a.targets.items():
            delta = abs(b.targets[id] - angle)
            metrics = peaks[id]
            metrics["velocity_deg_s"] = max(metrics["velocity_deg_s"], delta / duration * (1.5 if movement.profile == "smooth" else 1))
            metrics["acceleration_deg_s2"] = max(metrics["acceleration_deg_s2"], 6 * delta / duration ** 2) if movement.profile == "smooth" else None
    return {"duration_ms": movement.keyframes[-1].time_ms, "peaks": peaks,
            "quality": "simulated", "physical_approved": False,
            "warnings": ["Limites dinamicos e colisoes mecanicas ainda nao validados.",
                         "Perfil linear tem mudancas instantaneas de velocidade; aceleracao nao limitada."] if movement.profile == "linear" else
                        ["Limites dinamicos e colisoes mecanicas ainda nao validados."]}

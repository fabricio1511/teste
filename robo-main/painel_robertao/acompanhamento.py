"""Leitura de acompanhamento: somente o que o servidor ja sabe, sem contatar placas.

Nao toca nas travas dos membros, nao renova sessao e nao expoe MAC, boot, sessao,
token nem enderecos. As posicoes sao as COMANDADAS pelo firmware, nunca medidas.
"""
import threading
import time

from .bracos_spec import axes_for
from .catalogo import JOINTS
from .tronco_spec import AXES as TRUNK_AXES

NOMES = {"cabeca": "Cabeça", "braco_e": "Braço esquerdo", "braco_d": "Braço direito", "estomago": "Tronco"}
RECENTE_S = 5.0
CACHE_S = 0.5


def _idade(obs, agora):
    t = obs.get("observed_at")
    return round(agora - t, 1) if isinstance(t, (int, float)) else None


def _estado(obs, ativo, pausado, falha_hw):
    situacao = obs.get("state")
    if situacao in (None, "not_checked", "not_configured"):
        return "desconectado"
    if situacao != "connected":
        return "incerto" if obs.get("incerto") else "falha"
    if falha_hw:
        return "falha"
    if ativo:
        return "liberado"
    if pausado:
        return "pausado"
    return "consultado"


class Acompanhamento:
    def __init__(self, hardware, trunk, arms, calibration, timing, snapshot_provider=None):
        self.hardware, self.trunk, self.arms = hardware, trunk, arms
        self.calibration, self.timing, self.snapshot_provider = calibration, timing, snapshot_provider
        self.trava = threading.Lock()
        self.cache = (0.0, None)

    def ler(self):
        with self.trava:
            momento, valor = self.cache
            if valor is None or time.monotonic() - momento >= CACHE_S:
                valor = self._montar()
                self.cache = (time.monotonic(), valor)
            return valor

    def _montar(self):
        agora = time.time()
        calibracao = self.calibration.read()
        politica = self.timing.read()
        faixas = calibracao["joints"]
        membros = [self._cabeca(agora, faixas), self._braco("e", agora, faixas),
                   self._braco("d", agora, faixas), self._tronco(agora, faixas)]
        cameras = {}
        if self.snapshot_provider:
            try:
                saude = (self.snapshot_provider() or {}).get("health") or {}
                for lado, c in (saude.get("cameras") or {}).items():
                    cameras[lado] = dict(connected=c.get("conectada") is True, age_s=c.get("idade_jpeg_s"))
            except Exception:
                cameras = {}
        return dict(
            schema_version=1, server_time=agora, commanded_only=True,
            notice="Posição comandada pelo firmware; não é posição medida.",
            calibration_revision=calibracao["revision"],
            timing=dict(connection_timeout=politica["connection_timeout"] is True,
                        pwm_timeout=politica["pwm_timeout"] is True,
                        suspended=not (politica["connection_timeout"] is True and politica["pwm_timeout"] is True)),
            members=membros, cameras=cameras)

    @staticmethod
    def _junta(faixas, junta, comandado, alvo):
        f = faixas.get(junta, {})
        valido = lambda v: v if type(v) is int and v >= 0 else None
        return dict(min=f.get("min"), max=f.get("max"), rest=f.get("rest"),
                    commanded=valido(comandado), target=valido(alvo))

    @staticmethod
    def _resumo(membro, obs, agora, estado, juntas):
        idade = _idade(obs, agora)
        return dict(id=membro, name=NOMES[membro], state=estado, age_s=idade,
                    stale=idade is None or idade > RECENTE_S, observed_at=obs.get("observed_at"),
                    firmware=obs.get("firmware") if obs.get("state") == "connected" else None,
                    reason=obs.get("motivo") or (obs.get("mandibula_protecao") or {}).get("motivo"),
                    joints=juntas)

    def _cabeca(self, agora, faixas):
        obs = dict(self.hardware.observation)
        u = obs.get("unificado") or {}
        energizado = obs.get("state") == "connected" and obs.get("atuadores_habilitados") is True
        juntas = {}
        for j in JOINTS:
            if j["device"] != "cabeca":
                continue
            curto = j["id"].split(".", 1)[1]
            juntas[j["id"]] = self._junta(faixas, j["id"],
                                          (u.get("posicoes") or {}).get(curto) if energizado else None,
                                          (u.get("alvos") or {}).get(curto) if energizado else None)
        obs.setdefault("motivo", (obs.get("mandibula_protecao") or {}).get("motivo"))
        estado = _estado(obs, u.get("ativo") is True, u.get("pausado") is True, False)
        return self._resumo("cabeca", obs, agora, estado, juntas)

    def _eixos(self, membro, obs, eixos, faixas):
        linhas = obs.get("eixos") if obs.get("state") == "connected" else None
        juntas = {}
        for a in eixos:
            linha = (linhas or [None] * len(eixos))[a["id"]] or {}
            juntas[a["joint"]] = self._junta(faixas, a["joint"], linha.get("atual_comandado"), linha.get("destino"))
        return juntas

    def _tronco(self, agora, faixas):
        obs = dict(self.trunk.observation)
        juntas = self._eixos("estomago", obs, TRUNK_AXES, faixas)
        estado = _estado(obs, obs.get("ativa") is True, obs.get("pausada") is True, obs.get("falha_pca_travada") is True)
        return self._resumo("estomago", obs, agora, estado, juntas)

    def _braco(self, lado, agora, faixas):
        obs = dict(self.arms[lado].observation)
        juntas = self._eixos("braco_" + lado, obs, axes_for(lado, obs.get("firmware")), faixas)
        estado = _estado(obs, obs.get("ativa") is True, obs.get("pausada") is True, obs.get("falha_pca_travada") is True)
        return self._resumo("braco_" + lado, obs, agora, estado, juntas)

"""Indicadores por evidencia recente; ausencia de API nunca significa conectado."""
def connections(head,observed,trunk=None,arms=None):
    recent=head.get('age_s') is not None and head['age_s']<=5
    health=observed.get('health') or {};cameras=health.get('cameras') or {}
    def row(id,name,connected,reason):return dict(id=id,name=name,connected=bool(connected),reason=reason)
    return [row('servidor','Servidor',True,'Servidor respondeu a esta consulta'),
            row('cabeca','Cabeca',head.get('state')=='connected' and recent,'Identidade HTTP recente; nao indica alimentacao dos servos'),
            row('camera_e','Camera E',(cameras.get('esquerda') or {}).get('conectada') is True,'Recebimento de JPEG recente'),
            row('camera_d','Camera D',(cameras.get('direita') or {}).get('conectada') is True,'Recebimento de JPEG recente'),
            row('braco_e','Braco E',bool(arms and (arms.get('e') or {}).get('state')=='connected' and (arms['e'].get('age_s') or 0)<=5),'Executor de bancada identificado; nao confirma potencia nem posicao real'),
            row('braco_d','Braco D',bool(arms and (arms.get('d') or {}).get('state')=='connected' and (arms['d'].get('age_s') or 0)<=5),'Executor direito identificado; nao confirma potencia nem posicao real'),
            row('estomago','Tronco',bool(trunk and trunk.get('state')=='connected' and trunk.get('age_s') is not None and trunk['age_s']<=5),'Identidade/firmware recente; nao confirma posicao nem potencia')]


from collections import deque
from threading import Lock
import time

# Limiar de destaque na interface, sem efeito na habilitacao de servos.
SUPPLY_DROP_STEP_MV = 200

def supply_measurement(raw):
    """Accept measured values only when the firmware declares the sensor ready."""
    measurement = raw.get("alimentacao")
    if raw.get("state") != "connected" or not isinstance(measurement, dict):
        return None
    if measurement.get("api") != 1 or measurement.get("valida") is not True:
        return None
    rail = measurement.get("linha")
    current, minimum = (measurement.get(key) for key in ("atual_mv", "minimo_boot_mv"))
    if rail not in ("5v", "3v3") or any(type(v) is not int for v in (current, minimum)):
        return None
    if type(raw.get("boot_id")) is not int or not 0 <= minimum <= current <= 6000:
        return None
    return dict(rail=rail, current_mv=current, boot_min_mv=minimum, boot_id=raw.get("boot_id"))


class DeviceMonitor:
    """Correlaciona respostas existentes sem criar consultas extras aos ESPs."""

    def __init__(self):
        self.lock = Lock()
        self.current = {}
        self.last_boot = {}
        self.supply_mark = {}
        self.events = deque(maxlen=160)

    def observe(self, devices):
        with self.lock:
            for member, raw in devices.items():
                t = raw.get("observed_at")
                previous = self.current.get(member)
                if t is None or previous and t <= previous["observed_at"]:
                    continue
                mode = raw.get("unificado") or {}
                supply = supply_measurement(raw)
                last_supply = (previous or {}).get("supply") or (previous or {}).get("last_supply")
                prior_supply = (previous or {}).get("previous_boot_supply")
                if last_supply and type(raw.get("boot_id")) is int and last_supply["boot_id"] != raw["boot_id"]:
                    prior_supply = last_supply
                has_trace = raw.get("diagnostico_api")==1 and isinstance(raw.get("eventos"),list)
                prior_trace = previous if previous and (
                    raw.get("boot_id") is None or previous.get("events_boot")==raw["boot_id"]
                ) else {}
                state = {
                    "state": raw.get("state"), "firmware": raw.get("firmware_instalado") or raw.get("firmware"),
                    "boot_id": raw.get("boot_id"), "reset_reason": raw.get("reset_reason"),
                    "uptime_ms": raw.get("uptime_ms"), "rssi": mode.get("rssi_dbm",raw.get("rssi_dbm")),
                    "active": raw.get("ativa",mode.get("ativo")),
                    "paused": raw.get("pausada",mode.get("pausado")),
                    "reason": raw.get("motivo") or (raw.get("mandibula_protecao") or {}).get("motivo"),
                    "command": raw.get("ultimo_comando"),
                    "session": raw.get("sessao",raw.get("sessao_pwm")),
                    "pca_fault": raw.get("falha_pca_travada"),
                    "pca_online": raw.get("pca_online",raw.get("pca_inicializada")),
                    "observed_at": t,
                    "supply": supply,
                    "last_supply": supply or last_supply,
                    "previous_boot_supply": prior_supply,
                    "events_in_device": raw["eventos"][-16:] if has_trace else prior_trace.get("events_in_device",[]),
                    "events_boot": raw.get("boot_id") if has_trace else prior_trace.get("events_boot"),
                }
                self.current[member] = state
                def event(kind, **detail):
                    self.events.append(dict(at=t, member=member, kind=kind, **detail))
                if not previous or previous["state"] != state["state"]:
                    event("connection", value=state["state"])
                boot = state["boot_id"]
                if type(boot) is int and state["state"] == "connected":
                    old_boot = self.last_boot.get(member)
                    if old_boot is not None and old_boot != boot:
                        before_reset = prior_supply if prior_supply and prior_supply["boot_id"] == old_boot else None
                        event("reboot", old=old_boot, new=boot, reset_reason=state["reset_reason"],
                              previous_supply=before_reset)
                    self.last_boot[member] = boot
                if supply:
                    baseline = self.supply_mark.get(member)
                    if baseline is None or (baseline["boot_id"], baseline["rail"]) != (boot, supply["rail"]):
                        baseline = {**supply, "boot_min_mv": supply["current_mv"]}
                        self.supply_mark[member] = baseline
                    change = baseline["boot_min_mv"] - supply["boot_min_mv"]
                    if change >= SUPPLY_DROP_STEP_MV:
                        event("supply_drop", millivolts=change, **supply)
                        self.supply_mark[member] = supply
                if state["state"] == "connected" and (
                    not previous or any(state[k]!=previous[k] for k in ("active","paused","reason","pca_fault"))
                ):
                    event("control", active=state["active"], paused=state["paused"],
                          reason=state["reason"], pca_fault=state["pca_fault"])

    def snapshot(self):
        with self.lock:
            return {"now":time.time(),"devices":dict(self.current),"events":list(self.events)}

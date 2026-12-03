"""Painel integrado: editor simulado e bancada fisica com liberacoes especificas."""
from .controlador import autorizado
import asyncio
from contextlib import AsyncExitStack
import ipaddress
import os
from pathlib import Path
import secrets
import time
from urllib.parse import urlsplit
import uuid

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import FileResponse, JSONResponse
from starlette.requests import HTTPConnection
from .catalogo import JOINTS, CALIBRATION_REVISION
import re
from .dominio import Movement, SaveRequest, SimulationRequest, ImportRequest, pose_at, trajectory_report, FAIXAS_CALIBRADAS

# Escritas que alteram o que o robo executa e consultas que falam com as placas.
SOMENTE_PC = re.compile(r"^/painel/api/v1/(?:movements(?:/[^/]+(?:/duplicate)?)?|import|presets/[^/]+"
                        r"|robot-programs/(?:poses|sequences)(?:/[^/]+)?|calibration"
                        r"|hardware/connect|trunk/connect|arms/[^/]+/connect)$")
ESPERA_CONECTAR_S = 2.0
from .persistencia import Library, Conflict, checksum
from .hardware import HardwareDiagnostic
from .dominio import StrictModel
from typing import Literal
from pydantic import Field, field_validator
from .bancada_h import step_eye
from .bancada_pca import step_pca, PCA_JOINT_IDS
from .slider_pca import target_slider
from .externos_manuais import control_external


class HeadPWMRequest(StrictModel):
    action: Literal["habilitar", "desabilitar_pwm"]
    confirmation: Literal["PCA_E_MANDIBULA_CONFERIDAS"]
    duration_s: int = Field(default=60,strict=True)

    @field_validator('duration_s')
    @classmethod
    def allowed_duration(cls,value):
        if value not in {15,30,60,120,300}:raise ValueError('Duracao fora das opcoes permitidas.')
        return value


class EyeStepRequest(StrictModel):
    joint: Literal["olho_d_h", "olho_e_h"]
    step: int = Field(strict=True)
    confirmation: Literal["BANCADA_H_UM_EIXO"]

    @field_validator("step")
    @classmethod
    def single_step(cls, value):
        if value not in {-1, 1}:
            raise ValueError("Passo deve ser -1 ou +1 grau.")
        return value

class PCAStepRequest(EyeStepRequest):
    joint: str = Field(min_length=1,max_length=40)
    confirmation: Literal["BANCADA_PCA_UM_EIXO"]

    @field_validator('joint')
    @classmethod
    def pca_only(cls,value):
        if value not in PCA_JOINT_IDS:raise ValueError('Mandibula, pescoco e juntas desconhecidas bloqueados.')
        return value

class PCASliderRequest(StrictModel):
    joint: str = Field(min_length=1,max_length=40)
    angle: int = Field(strict=True,ge=0,le=180)
    boot_id: int = Field(strict=True,ge=0,le=4294967295)
    session: int = Field(strict=True,ge=1,le=4294967295)
    confirmation: Literal['SLIDER_PCA_LIMITES_CODIGO']
    speed: int = Field(default=10,strict=True,ge=1,le=10)
    source: Literal['bancada','editor'] = 'bancada'

    @field_validator('joint')
    @classmethod
    def pca_only(cls,value):
        if value not in PCA_JOINT_IDS:raise ValueError('Canal externo ou desconhecido bloqueado.')
        return value

class FastSliderRequest(PCASliderRequest):
    speed: int = Field(default=10,strict=True,ge=0,le=180)

WEB = Path(__file__).parent / "web"
WEB_APP = Path(__file__).parent / "web_app"
WEB_ACOMPANHAR = Path(__file__).parent / "web_acompanhar"
WEB_CELULAR = Path(__file__).parent / "web_celular"
# Consultas às placas que um celular pareado também pode fazer (só leitura de estado).
CONEXOES = re.compile(r"^/painel/api/v1/(?:hardware/connect|trunk/connect|arms/[^/]+/connect)$")
# Pedido de pareamento: único POST aceito do app do celular sem token.
PAREAMENTO_PUBLICO = "/painel/api/v1/remote/pair/request"
RECURSO = re.compile(r"[A-Za-z0-9_-]+\.(?:js|css)")
CABECALHOS_PAGINA = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                     "X-Frame-Options": "DENY", "Permissions-Policy": "geolocation=(), microphone=()"}

class ExternalManualRequest(StrictModel):
    axis: Literal['mandibula','pescoco_h']
    action: Literal['habilitar','alvo','desabilitar','retomar','liberar_pwm']
    angle: int = Field(strict=True,ge=0,le=180)
    boot_id: int = Field(strict=True,ge=0,le=4294967295)
    session: int = Field(strict=True,ge=0,le=4294967295)
    speed: int = Field(default=5,strict=True,ge=0,le=180)
    duration_s: int = Field(default=60,strict=True)
    confirmation: Literal['EXTERNO_INICIAL_CONFERIDO','EXTERNO_MANUAL_UM_EIXO','POTENCIA_EXTERNA_DESLIGADA']
    power_off: bool = Field(default=False,strict=True)

    @field_validator('duration_s')
    @classmethod
    def duration_known(cls,value):
        if value not in {15,30,60,120,300}:raise ValueError('Duracao invalida.')
        return value


class PanelRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validated_handler(request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                # Nao devolver input/context: NaN/Inf nao podem ser serializados
                # e conteudo importado nao deve ser refletido no erro.
                return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
                                               for e in error.errors()]}, status_code=422)

        return validated_handler


class LimitPanelBody:
    """Limita o corpo antes da decodificacao JSON, apenas nas rotas novas."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/painel/") or scope["method"] in {"GET", "HEAD"}:
            return await self.app(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > 262144:
                return await JSONResponse({"detail": "Corpo acima de 256 KiB."}, status_code=413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        consumed = False

        async def bounded_receive():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, send)


def local_host(host):
    if host in {"localhost", "testserver"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private and not ip.is_unspecified
    except ValueError:
        return False


class Simulation:
    """Um unico timeline virtual ativo. Estado derivado de relogio monotonic."""
    def __init__(self):
        self.active = None
        self.generation = 0

    def snapshot(self):
        if not self.active:
            return {"state": "idle", "quality": "simulated", "physical_enabled": False}
        job = self.active
        elapsed = min((time.monotonic() - job["start"]) * 1000, job["duration"])
        state = "cancelled" if job["cancelled"] else "completed" if elapsed >= job["duration"] else "running"
        if job["cancelled"]:
            elapsed = job["cancelled_at"]
        return {"id": job["id"], "state": state, "quality": "simulated", "physical_enabled": False,
                "elapsed_ms": round(elapsed), "duration_ms": job["duration"],
                "positions": pose_at(job["movement"], elapsed), "generation": self.generation}

    def start(self, movement):
        if self.snapshot()["state"] == "running":
            raise Conflict("Ja existe uma simulacao em curso; cancele antes de iniciar outra.")
        self.generation += 1
        self.active = dict(id=str(uuid.uuid4()), start=time.monotonic(), movement=movement,
                           duration=movement.keyframes[-1].time_ms, cancelled=False)
        return self.snapshot()

    def cancel(self, id):
        if not self.active or self.active["id"] != id:
            raise KeyError(id)
        current = self.snapshot()
        if current["state"] == "running":
            self.active.update(cancelled=True, cancelled_at=current["elapsed_ms"])
        return self.snapshot()


def registrar_painel(app, snapshot_provider=None, db_path=None):
    library = Library(db_path or os.environ.get("ROBERTAO_PAINEL_DB") or
                      Path(__file__).resolve().parents[1] / "dados_locais" / "painel_simulacao.sqlite3")
    simulation = Simulation()
    hardware = HardwareDiagnostic(Path(__file__).resolve().parents[1] / "cabeca_tracking_local.json")
    csrf = secrets.token_urlsafe(32)
    from .controle_remoto import CABECALHO, ORIGEM_APP, configurar, remoto
    configurar(Path(library.path).with_name("aparelhos_remotos.json"))
    # Origens do app do celular. ROBERTRON_ORIGENS_EXTRA só no servidor simulado (testes no navegador).
    origens_app = {ORIGEM_APP, *filter(None, os.environ.get("ROBERTRON_ORIGENS_EXTRA", "").split(","))}
    from .camera_control import TRANSPORT_AXES, validate_camera_command
    camera_command_locks = {path: asyncio.Lock() for path in sorted(TRANSPORT_AXES)}

    async def guard(request: HTTPConnection):
        if request.scope["type"] == "websocket":
            yield  # Autenticacao de origem/cookie feita antes do accept.
            return
        if not local_host(request.url.hostname or ""):
            raise HTTPException(403, "Painel restrito a endereco local/LAN.")
        method = request.scope["method"]
        if method not in {"GET", "HEAD"}:
            origin = request.headers.get("origin")
            token_apresentado = bool(request.headers.get(CABECALHO))
            aparelho = remoto().aparelho(request) if token_apresentado else None
            mesma_origem = bool(origin) and origin.rstrip("/") == str(request.base_url).rstrip("/")
            pedido_navegador = request.url.path == PAREAMENTO_PUBLICO and mesma_origem
            if token_apresentado or origin in origens_app or pedido_navegador:
                # Navegador LAN: somente o pedido de pareamento é público na mesma origem.
                # Token inválido nunca cai para a sessão do PC. A aprovação segue exclusiva do PC.
                if not aparelho and request.url.path != PAREAMENTO_PUBLICO:
                    raise HTTPException(403, "Celular não pareado. Peça o pareamento no app e aprove no PC.")
            else:
                if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
                    raise HTTPException(403, "Origem invalida.")
                if not secrets.compare_digest(request.headers.get("x-painel-csrf", ""), csrf):
                    raise HTTPException(403, "Reabra o painel para renovar a sessao.")
            if SOMENTE_PC.match(request.url.path) and not autorizado(request) and not (aparelho and CONEXOES.match(request.url.path)):
                raise HTTPException(403, "Edicoes e consultas as placas somente no PC do robo.")
        # Faixas salvas valem tambem na biblioteca e na simulacao (lidas so se houver movimento).
        FAIXAS_CALIBRADAS.set(lambda: extras["calibration"].read()["joints"])

        revision = request.headers.get("x-robertao-camera-revision") if method == "POST" else None
        edits_limits = method == "PUT" and request.url.path in {
            "/painel/api/v1/calibration", "/painel/api/v1/safety/limits"
        }
        if revision is None and not edits_limits:
            yield
            return
        # Cada placa executa comandos independentemente. Edicoes adquirem todos
        # os locks em ordem fixa para manter a revisao ate o fim do envio.
        path = request.url.path
        if revision is not None and path not in camera_command_locks:
            raise HTTPException(422, "Rota invalida para comando da camera.")
        locks = camera_command_locks.values() if edits_limits else [camera_command_locks[path]]
        async with AsyncExitStack() as stack:
            for lock in locks:
                await stack.enter_async_context(lock)
            if revision is not None:
                try:
                    payload = await request.json()
                except (ValueError, TypeError):
                    raise HTTPException(422, "Comando da camera invalido.") from None
                await asyncio.to_thread(validate_camera_command, extras["calibration"],
                                        request.url.path, revision, payload)
            yield

    router = APIRouter(dependencies=[Depends(guard)], route_class=PanelRoute)
    api = "/painel/api/v1"
    from .tronco_api import register_trunk
    trunk=register_trunk(router)
    from .bracos_api import register_arms
    arms=register_arms(router)

    def call(function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Conflict as error:
            raise HTTPException(409, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "Movimento ou simulacao nao encontrado.") from error

    @router.get("/painel", include_in_schema=False)
    @router.get("/painel/", include_in_schema=False)
    def page():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    @router.get("/painel/assets/{filename}", include_in_schema=False)
    def asset(filename: str):
        if filename not in {"app.js", "style.css", "bancada_h.js", "slider_pca.js", "externos.js", "unificado.js", "visual_controle.js", "tronco.js", "bracos.js", "microfone.js", "robot_control.js", "camera_tracking.js", "camera_mode.js", "device_monitor.js"}:
            raise HTTPException(404)
        return FileResponse(WEB / filename)

    # Robertron Motion Control: paginas compiladas, mesma origem e mesmo cookie /painel.
    def pagina(pasta, indice):
        arquivo = pasta / indice
        if not arquivo.is_file():
            raise HTTPException(404, "Pagina ainda nao compilada neste servidor.")
        return FileResponse(arquivo, headers={"Cache-Control": "no-store", **CABECALHOS_PAGINA})

    def recurso(pasta, nome):
        if not RECURSO.fullmatch(nome) or not (pasta / "assets" / nome).is_file():
            raise HTTPException(404)
        return FileResponse(pasta / "assets" / nome, headers={"Cache-Control": "public, max-age=31536000, immutable",
                                                             "X-Content-Type-Options": "nosniff"})

    @router.get("/painel/app", include_in_schema=False)
    @router.get("/painel/app/", include_in_schema=False)
    def app_windows():
        return pagina(WEB_APP, "index.html")

    @router.get("/painel/app/assets/{nome}", include_in_schema=False)
    def app_recurso(nome: str):
        return recurso(WEB_APP, nome)

    @router.get("/painel/celular", include_in_schema=False)
    @router.get("/painel/celular/", include_in_schema=False)
    def celular():
        return pagina(WEB_CELULAR, "celular.html")

    @router.get("/painel/celular/assets/{nome}", include_in_schema=False)
    def celular_recurso(nome: str):
        return recurso(WEB_CELULAR, nome)

    # ------------------------------------------------ controle pelo celular
    class PedidoPareamento(StrictModel):
        nome: str = Field(min_length=1, max_length=40)

    class RespostaPareamento(StrictModel):
        pedido: str = Field(min_length=1, max_length=40)
        codigo: str = Field(default="", max_length=6)

    def so_pc(request):
        if not autorizado(request):
            raise HTTPException(403, "Somente no PC do robo.")

    @router.post(api + "/remote/pair/request")
    def pareamento_pedir(body: PedidoPareamento, request: HTTPConnection):
        return remoto().pedir(body.nome, request.client.host if request.client else "")

    @router.get(api + "/remote/pair/status")
    def pareamento_estado(pedido: str):
        return remoto().estado_pedido(pedido)

    @router.get(api + "/remote/pair/pending")
    def pareamento_pendentes(request: HTTPConnection):
        so_pc(request); return remoto().pendentes()

    @router.post(api + "/remote/pair/approve")
    def pareamento_aprovar(body: RespostaPareamento, request: HTTPConnection):
        so_pc(request); return remoto().aprovar(body.pedido, body.codigo)

    @router.post(api + "/remote/pair/deny")
    def pareamento_negar(body: RespostaPareamento, request: HTTPConnection):
        so_pc(request); return remoto().negar(body.pedido)

    @router.get(api + "/remote/devices")
    def aparelhos(request: HTTPConnection):
        so_pc(request); return remoto().listar()

    @router.post(api + "/remote/devices/{ident}/revoke")
    def aparelho_revogar(ident: str, request: HTTPConnection):
        so_pc(request); return remoto().revogar(ident)

    @router.get(api + "/vision/cameras")
    def visao_cameras():
        """Rotação configurada e estado dos olhos-câmera (só leitura) para a tela Visão do robô."""
        try:
            from orientacao_camera import CAMERA_ROTACAO_GRAUS
        except Exception:
            CAMERA_ROTACAO_GRAUS = {}
        saude = ((snapshot_provider() if snapshot_provider else {}) or {}).get("health") or {}
        cams = saude.get("cameras") or {}
        return {lado: {"rotacao": int(CAMERA_ROTACAO_GRAUS.get(lado, 0) or 0),
                       "conectada": (cams.get(lado) or {}).get("conectada") is True,
                       "idade_s": (cams.get(lado) or {}).get("idade_jpeg_s")} for lado in ("esquerda", "direita")}

    @router.get(api + "/remote/status")
    def controle_status(request: HTTPConnection):
        return remoto().status(request)

    @router.post(api + "/remote/lease/take")
    def controle_tomar(request: HTTPConnection):
        return remoto().tomar(request)

    @router.get("/painel/acompanhar", include_in_schema=False)
    @router.get("/painel/acompanhar/", include_in_schema=False)
    def acompanhar():
        return pagina(WEB_ACOMPANHAR, "acompanhar.html")

    @router.get("/painel/acompanhar/assets/{nome}", include_in_schema=False)
    def acompanhar_recurso(nome: str):
        return recurso(WEB_ACOMPANHAR, nome)

    @router.get(api + "/session")
    def session():
        response = JSONResponse({"csrf": csrf, "execution": "simulation", "physical_enabled": False},
                                headers={"Cache-Control": "no-store"})
        response.set_cookie("robertao_painel_sim", csrf, httponly=True, samesite="strict", path="/painel")
        return response

    @router.get(api + "/joints")
    def joints():
        return {"calibration_revision": CALIBRATION_REVISION, "joints": JOINTS}

    @router.get(api + "/status")
    def status():
        observed = snapshot_provider() if snapshot_provider else {}
        return {"execution": "simulation", "physical_enabled": False,
                "operator_authentication": False, "database_location": "local_ao_backend",
                "observed": observed, "simulation": simulation.snapshot(),
                "devices": [{"id": device, "status": "nao_consultado", "quality": "unknown",
                             "physical_enabled": False} for device in ["cabeca", "braco_e", "braco_d", "estomago"]]}

    @router.get(api + "/movements")
    def movements():
        return call(library.list)

    @router.get(api + "/observe")
    def observe():
        return acompanhamento.ler()

    @router.get(api + "/hardware")
    def hardware_status():
        return hardware.snapshot()

    from .conexoes import DeviceMonitor
    monitor=DeviceMonitor()

    @router.get(api + '/device-monitor')
    def device_monitor():
        return monitor.snapshot()

    @router.get(api + '/connections')
    async def member_connections():
        from .conexoes import connections
        def head_status():
            current=hardware.snapshot()
            age=current['head'].get('age_s')
            if (age is None or age>2) and hardware.control_lock.acquire(blocking=False):
                try:return hardware.refresh()
                finally:hardware.control_lock.release()
            return current

        def member_status(device,key):
            state=device.snapshot()[key]
            age=state.get('age_s')
            return device.refresh(blocking=False)[key] if age is None or age>2 else state

        current,t,*arm_statuses=await asyncio.gather(
            asyncio.to_thread(head_status),
            asyncio.to_thread(member_status,trunk,'trunk'),
            *(asyncio.to_thread(member_status,arm,'arm') for arm in arms.values()),
        )
        observed_arms=dict(zip(arms,arm_statuses))
        monitor.observe({'cabeca':current['head'],'tronco':t,
                         **{'braco_'+side:data for side,data in observed_arms.items()}})
        return {'devices':connections(current['head'],snapshot_provider() if snapshot_provider else {},t,observed_arms)}

    @router.post(api + "/hardware/connect")
    def hardware_connect():
        # Mesma trava dos comandos: uma consulta nao sobrescreve o estado de um
        # comando em curso. Ocupada alem do prazo, devolve a ultima leitura.
        if not hardware.control_lock.acquire(timeout=ESPERA_CONECTAR_S):
            return hardware.snapshot()
        try:
            return hardware.refresh()
        finally:
            hardware.control_lock.release()

    @router.post(api + "/hardware/servos")
    def hardware_servos():
        # Nao encaminhar nem mesmo pedidos diretos/forjados enquanto nao ha
        # contrato de desligamento validado em todos os executores.
        raise HTTPException(409, hardware.snapshot()["reason"])

    @router.post(api + "/hardware/head/pwm")
    def head_pwm(body: HeadPWMRequest, request: HTTPConnection):
        if not autorizado(request):
            raise HTTPException(403, "Bancada fisica restrita ao computador controlador.")
        try:
            return hardware.control_head(body.action, body.confirmation, body.duration_s)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None

    @router.post(api + "/hardware/head/eyes/step")
    def eye_step(body: EyeStepRequest, request: HTTPConnection):
        if not autorizado(request):
            raise HTTPException(403, "Bancada restrita ao computador controlador.")
        try:
            return step_eye(hardware, body.joint, body.step)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None

    @router.post(api + "/movements", status_code=201)
    def create(body: SaveRequest):
        if body.expected_revision is not None:
            raise HTTPException(422, "Movimento novo nao possui revisao anterior.")
        return call(library.save, body.movement)

    @router.post(api + "/hardware/head/pca/step")
    def pca_step(body: PCAStepRequest, request: HTTPConnection):
        if not autorizado(request):
            raise HTTPException(403,"Bancada restrita ao computador controlador.")
        try:return step_pca(hardware,body.joint,body.step)
        except ValueError as error:raise HTTPException(409,str(error)) from None

    @router.post(api + "/hardware/head/manual-pca")
    def fast_pca(body: FastSliderRequest,request: HTTPConnection):
        if not autorizado(request):raise HTTPException(403)
        try:return target_slider(hardware,body.joint,body.angle,body.boot_id,body.session,body.speed,body.source,extended=True)
        except ValueError as error:raise HTTPException(409,str(error)) from None

    @router.get(api + "/hardware/head/events")
    def head_events():
        try:return hardware.read_events()
        except ValueError as error:raise HTTPException(409,str(error)) from None

    @router.post(api + "/hardware/head/external")
    def head_external(body: ExternalManualRequest,request: HTTPConnection):
        if not autorizado(request):
            raise HTTPException(403,'Controle externo restrito ao computador controlador.')
        try:return control_external(hardware,body.axis,body.action,body.angle,body.boot_id,body.session,body.speed,body.duration_s,body.confirmation,body.power_off)
        except ValueError as error:raise HTTPException(409,str(error)) from None

    @router.post(api + "/hardware/head/pca/slider")
    def pca_slider(body: PCASliderRequest, request: HTTPConnection):
        if not autorizado(request):
            raise HTTPException(403,"Bancada restrita ao computador controlador.")
        try:return target_slider(hardware,body.joint,body.angle,body.boot_id,body.session,body.speed,body.source)
        except ValueError as error:raise HTTPException(409,str(error)) from None

    @router.get(api + "/movements/{id}")
    def get(id: str, revision: int | None = None):
        return call(library.get, id, revision)

    @router.put(api + "/movements/{id}")
    def save(id: str, body: SaveRequest):
        if id.startswith('historico-v56-'):
            raise HTTPException(409,'Use Editar expressao para substituir a pose diretamente, sem revisoes.')
        return call(library.save, body.movement, id, body.expected_revision)

    @router.get(api + "/movements/{id}/revisions")
    def history(id: str):
        return call(library.history, id)

    @router.post(api + "/movements/{id}/duplicate", status_code=201)
    def duplicate(id: str):
        record = call(library.get, id)
        data = record["movement"]
        data["name"] = data["name"][:90] + " (copia)"
        try:
            copia = Movement.model_validate(data)
        except ValueError:
            raise HTTPException(409, "Copia fora dos limites de referencia e da calibracao salva; "
                                     "ajuste a expressao antes de duplicar.") from None
        return call(library.save, copia)

    @router.get(api + "/movements/{id}/export")
    def export(id: str, revision: int | None = None):
        record = call(library.get, id, revision)
        return JSONResponse({"schema_version": 1, "movement": record["movement"], "checksum": record["checksum"]},
                            headers={"Content-Disposition": 'attachment; filename="movimento.json"', "Cache-Control": "no-store"})

    @router.post(api + "/import", status_code=201)
    def import_movement(body: ImportRequest):
        if checksum(body.movement.model_dump()) != body.checksum:
            raise HTTPException(422, "Checksum do arquivo difere do conteudo.")
        return call(library.save, body.movement)

    @router.post(api + "/simulations/validate")
    def validate(body: SimulationRequest):
        return trajectory_report(body.movement)

    @router.post(api + "/simulations", status_code=201)
    async def start(body: SimulationRequest):
        return call(simulation.start, body.movement)

    @router.post(api + "/simulations/{id}/cancel")
    async def cancel(id: str):
        return call(simulation.cancel, id)

    @router.websocket("/painel/ws/v1")
    async def websocket(ws: WebSocket):
        origin = urlsplit(ws.headers.get("origin", ""))
        expected_scheme = "https" if ws.url.scheme == "wss" else "http"
        if (origin.scheme != expected_scheme or origin.netloc != ws.headers.get("host")
                or not local_host(origin.hostname or "")
                or not secrets.compare_digest(ws.cookies.get("robertao_painel_sim", ""), csrf)):
            await ws.close(code=1008)
            return
        await ws.accept()
        # Snapshot somente de saida: mensagens do navegador nunca sao comandos.
        try:
            for sequence in range(18000):
                await ws.send_json({"schema_version": 1, "event_id": sequence,
                                    "server_timestamp": time.time(), "quality": "simulated",
                                    "payload": simulation.snapshot()})
                await asyncio.sleep(0.1)
        except (WebSocketDisconnect, OSError, RuntimeError):
            pass
        finally:
            try:
                await ws.close()
            except (WebSocketDisconnect, OSError, RuntimeError):
                pass

    from .extras_api import register_extras
    extras=register_extras(router,hardware,library)
    trunk.calibration=extras['calibration']
    trunk.timing_policy=extras['timing']
    extras['trunk_binding']['device']=trunk
    extras['trunk_binding']['arms']=arms
    for side,arm in arms.items():arm.calibration=extras['calibration'];arm.timing_policy=extras['timing']
    for side,arm in arms.items():extras['timing'].register_member('braco_'+side,arm)
    from .microfone import register_microphone
    microphone=register_microphone(app,router,hardware)
    from .camera_control import register_camera_control
    register_camera_control(router,extras["calibration"])
    from .robot_programs import register_robot_programs
    register_robot_programs(router,library)
    from .acompanhamento import Acompanhamento
    acompanhamento = Acompanhamento(hardware, trunk, arms, extras["calibration"], extras["timing"],
                                    snapshot_provider)
    app.include_router(router)
    app.add_middleware(LimitPanelBody)
    # CORS só para o app do celular (http://localhost no Capacitor); comandos ainda exigem token.
    from starlette.middleware.cors import CORSMiddleware
    app.add_middleware(CORSMiddleware, allow_origins=sorted(origens_app), allow_methods=["GET", "POST"],
                       allow_headers=["content-type", CABECALHO, "x-robertao-camera-revision"], max_age=600)
    return {"library": library, "simulation": simulation, "hardware": hardware,"trunk":trunk,"arms":arms,"microphone":microphone,
            "timing": extras["timing"], "calibration": extras["calibration"], "acompanhamento": acompanhamento}

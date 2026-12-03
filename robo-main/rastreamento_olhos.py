"""Adaptador opt-in do mesmo FastAPI para os dois olhos horizontais da cabeca."""
import asyncio
import json
import math
import secrets
import time
import urllib.parse
import urllib.request
from pathlib import Path

from firmware_equivalente import normalizar


def preparar_tracking_legado(alvo, inverter=False):
    erro = float(alvo["erro_x"])
    tracking_id = alvo.get("tracking_id")
    comando = alvo.get("comando_cabeca")
    if not math.isfinite(erro) or abs(erro) > 640:
        raise ValueError("Coordenada de tracking invalida")
    if type(tracking_id) is not int or not 0 <= tracking_id <= 4294967295:
        raise ValueError("Identificador YOLO invalido")
    esperado = "manter" if abs(erro) <= 35 else ("direita" if erro < 0 else "esquerda")
    if comando != esperado:
        raise ValueError("Comando diverge do contrato original de tracking")
    if inverter:
        erro = -erro
        comando = {"direita": "esquerda", "esquerda": "direita", "manter": "manter"}[comando]
    return {"tracking_id": tracking_id, "comando": comando, "erro_x": f"{erro:.1f}"}


def consultar_cabeca(config, caminho, dados=None):
    # Endpoint fixo na LAN, sem proxy ou URL fornecida pelo chamador HTTP.
    if config.get("url") != "http://192.168.3.107":
        raise ValueError("Endereco da cabeca diverge do dispositivo reservado")
    headers = {"X-Robertao-Token": config["token"]}
    corpo = None
    if dados is not None:
        corpo = urllib.parse.urlencode(dados).encode("ascii")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(config["url"] + caminho, data=corpo, headers=headers)
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(req, timeout=0.8) as resposta:
        return normalizar(json.load(resposta))


class ControleTrackingOlhos:
    def __init__(self, fonte, arquivo_config, transporte=consultar_cabeca, relogio=time.time):
        self.fonte = fonte
        self.arquivo_config = Path(arquivo_config)
        self.transporte = transporte
        self.relogio = relogio
        self.tarefa = None
        self.config = None
        self.sessao = None
        self.parada = asyncio.Event()
        self.estado = {"ativo": False, "motivo": "desativado", "envios": 0,
                       "escopo": "horizontal CH8/CH4; teste de ate 20s, janela +/-2 graus"}
        self.lock = asyncio.Lock()

    def carregar_config(self):
        config = json.loads(self.arquivo_config.read_text(encoding="utf-8-sig"))
        if len(config.get("token", "")) < 24:
            raise ValueError("Token local ausente")
        if type(config.get("inverter_h", False)) is not bool:
            raise ValueError("Inversao horizontal local deve ser booleana")
        if config.get("firmware_esperado", "V5.9-MANUTENCAO-2026-11-16") not in {
                "V5.9-MANUTENCAO-2026-11-16", "V5.10-DIAGNOSTICO-2026-11-16"}:
            raise ValueError("Firmware esperado nao esta entre as versoes de tracking conhecidas")
        return config

    def snapshot(self):
        return dict(self.estado)

    def alvo_recente(self):
        alvo = self.fonte()
        idade = self.relogio() - float(alvo.get("timestamp", 0))
        if not alvo.get("pessoa_detectada") or not 0 <= idade <= 0.75:
            raise ValueError("Pessoa ausente ou deteccao YOLO sem imagem recente")
        return alvo

    async def iniciar(self, duracao_s=20, inverter=None):
        if type(duracao_s) is not int or not 1 <= duracao_s <= 20:
            raise ValueError("Duracao deve ser inteira entre 1 e 20 segundos")
        if inverter is not None and type(inverter) is not bool:
            raise ValueError("Inversao deve ser booleana")
        async with self.lock:
            if self.tarefa is not None and not self.tarefa.done():
                raise ValueError("Teste de tracking ja ativo")
            config = self.carregar_config()
            if config.get("liberar_teste_fisico") is not True:
                raise ValueError("Teste fisico ainda bloqueado na configuracao local")
            alvo = self.alvo_recente()
            preparar_tracking_legado(alvo)
            info = await asyncio.to_thread(self.transporte, config, "/api/olhos/status")
            if (info.get("mac", "").upper() != config["mac"].upper()
                    or info.get("firmware") != config.get("firmware_esperado", "V5.9-MANUTENCAO-2026-11-16")):
                raise ValueError("Identidade/firmware da cabeca nao corresponde ao preparado")
            if info.get("atuadores_habilitados") is not True or info.get("manutencao") is not False:
                raise ValueError("Cabeca em manutencao; ativacao dos atuadores exige conferencia separada")
            if info.get("armado"):
                raise ValueError("Cabeca ja armada; interrompa o teste anterior")
            preparar_tracking_legado(self.alvo_recente())  # Revalidar apos a consulta de rede.
            sessao = secrets.randbelow(2147483646) + 1
            try:
                resposta = await asyncio.to_thread(self.transporte, config, "/api/olhos/controle",
                                                   {"acao": "armar", "sessao": sessao, "janela": 2})
                if resposta.get("ok") is not True or resposta.get("armado") is not True:
                    raise ValueError("Cabeca nao confirmou armamento")
            except Exception:
                # A resposta pode ter se perdido depois do armamento. Parada e
                # especifica desta sessao; watchdog local continua independente.
                try:
                    await asyncio.to_thread(self.transporte, config, "/api/olhos/controle",
                                             {"acao": "parar", "sessao": sessao})
                except Exception:
                    pass
                raise
            self.config, self.sessao = config, sessao
            self.parada = asyncio.Event()
            self.estado.update(ativo=True, motivo="teste_horizontal", envios=0,
                               duracao_s=duracao_s, janela_graus=2)
            inversao = config.get("inverter_h", False) if inverter is None else inverter
            self.tarefa = asyncio.create_task(self._acompanhar(duracao_s, inversao))
            return self.snapshot()

    async def _acompanhar(self, duracao_s, inverter):
        limite = asyncio.get_running_loop().time() + duracao_s
        sequencia = 0
        ultimo_fonte_id = None
        motivo = "tempo_encerrado"
        try:
            while not self.parada.is_set() and asyncio.get_running_loop().time() < limite:
                try:
                    alvo = self.alvo_recente()
                except ValueError:
                    motivo = "alvo_ausente_ou_antigo"
                    break
                dados = preparar_tracking_legado(alvo, inverter)
                fonte_id = dados["tracking_id"]
                if ultimo_fonte_id is not None and fonte_id < ultimo_fonte_id:
                    raise ValueError("Identificador YOLO retrocedeu")
                if fonte_id != ultimo_fonte_id:
                    sequencia += 1
                    resposta = await asyncio.to_thread(self.transporte, self.config, "/api/olhos/alvo",
                                                       {"sessao": self.sessao, "id": sequencia, **dados})
                    if resposta.get("ok") is not True:
                        raise ValueError("Cabeca rejeitou o alvo")
                    ultimo_fonte_id = fonte_id
                    self.estado.update(envios=sequencia, **dados)
                try:
                    await asyncio.wait_for(self.parada.wait(), timeout=0.14)
                except TimeoutError:
                    pass
            if self.parada.is_set():
                motivo = "parada_solicitada"
        except asyncio.CancelledError:
            motivo = "parada_solicitada"
        except Exception as erro:
            # Nao divulgar excecoes de transporte: podem conter cabecalhos.
            motivo = ("alvo_invalido_ou_rejeitado" if isinstance(erro, ValueError)
                      else "falha_de_comunicacao")
        finally:
            try:
                await asyncio.to_thread(self.transporte, self.config, "/api/olhos/controle",
                                         {"acao": "parar", "sessao": self.sessao})
            except Exception:
                motivo += "; parada_remota_nao_confirmada_watchdog_local"
            self.estado.update(ativo=False, motivo=motivo)

    async def parar(self):
        async with self.lock:
            if self.tarefa is not None and not self.tarefa.done():
                # Nao cancelar uma escrita HTTP em thread e enviar STOP em
                # paralelo: isso poderia inverter a ordem ALVO/STOP na rede.
                self.parada.set()
                await self.tarefa
            return self.snapshot()


def registrar_rotas(app, fonte, arquivo_config):
    from fastapi import HTTPException, Request
    controle = ControleTrackingOlhos(fonte, arquivo_config)

    def autorizar(request):
        if request.client is None or request.client.host not in {"127.0.0.1", "192.168.3.10"}:
            raise HTTPException(403, "Controle restrito ao PC do robo")
        try:
            esperado = controle.carregar_config()["token"]
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Configuracao local indisponivel")
        recebido = request.headers.get("X-Robertao-Token", "")
        if not secrets.compare_digest(recebido, esperado):
            raise HTTPException(401, "Nao autorizado")

    @app.get("/tracking_olhos/status")
    def status_tracking_olhos():
        return controle.snapshot()

    @app.post("/tracking_olhos/iniciar")
    async def iniciar_tracking_olhos(request: Request):
        autorizar(request)
        try:
            dados = await request.json()
            return await controle.iniciar(dados.get("duracao_s", 20), dados.get("inverter_h"))
        except ValueError as erro:
            raise HTTPException(409, str(erro))
        except Exception:
            raise HTTPException(502, "Nao foi possivel preparar a cabeca")

    @app.post("/tracking_olhos/parar")
    async def parar_tracking_olhos(request: Request):
        autorizar(request)
        return await controle.parar()

    @app.on_event("shutdown")
    async def encerrar_tracking_olhos():
        await controle.parar()

    return controle

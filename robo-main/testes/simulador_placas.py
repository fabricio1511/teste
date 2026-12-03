"""Placas simuladas com o contrato HTTP dos firmwares V5.30, V6.6, V7.3 e V6.2.

Nao abre rede. Serve aos testes de contrato e ao servidor de desenvolvimento.
Um resultado aqui NAO comprova comportamento no hardware.
"""
import copy
import json
import threading
import time
from pathlib import Path

from painel_robertao.bracos_spec import LEFT_LIMITS_FIRMWARE, RIGHT_LIMITS_FIRMWARE, axes_for
from painel_robertao.tronco_normal import LIMIT_FIRMWARE
from painel_robertao.tronco_spec import AXES as TRUNK_AXES
from painel_robertao.unificado import HORIZONTAL_PCA_VERSION, head_ids, head_mapping

CABECA_URL = "http://192.168.3.107"  # exigida pelo adaptador; nunca contatada aqui
MACS = {"cabeca": "F4:2D:C9:71:87:5C", "estomago": "02:00:00:00:00:01",
        "braco_e": "02:00:00:00:00:02", "braco_d": "02:00:00:00:00:03"}


class Rejeitado(Exception):
    """Resposta HTTP de erro da placa simulada."""


class Placa:
    def __init__(self, membro, relogio=time.monotonic):
        self.membro, self.relogio = membro, relogio
        self.trava = threading.RLock()
        self.consultas, self.comandos = [], []
        self.atraso_s = 0.0
        self.offline = False
        self.perder_confirmacao = False  # aplica o comando e perde a resposta
        if membro == "cabeca":
            self.ids = list(head_ids(HORIZONTAL_PCA_VERSION))
        elif membro == "estomago":
            self.eixos = [dict(a) for a in TRUNK_AXES]
            self.ids = [a["joint"] for a in self.eixos]
        else:
            lado = membro[-1]
            self.firmware = LEFT_LIMITS_FIRMWARE if lado == "e" else RIGHT_LIMITS_FIRMWARE
            self.eixos = axes_for(lado, self.firmware)
            self.ids = [a["joint"] for a in self.eixos]
        self.boot = 41
        self.reset_reason = 1
        # Telemetria simulada (igual aos firmwares de diagnostico): Wi-Fi e alimentacao de 5 V.
        self.rssi = {"cabeca": -50, "estomago": -58, "braco_e": -54, "braco_d": -61}[membro]
        self.queda_mv, self.queda_em = 0, 0.0
        self.reiniciar()

    def reiniciar(self, motivo=1):
        self.boot += 1
        self.reset_reason = motivo
        self.ligada_em = self.relogio()
        self.mv_min = None
        self.sessao = self.comando = 0
        self.armado = self.ativa = self.pausada = self.falha_pca = False
        self.motivo = "manutencao"
        self.velocidade = 10
        self.duracao = 60
        self.off = 0
        self.seg = dict(contato=True, wifi=True, prazo=True)
        self.sem_prazo = False
        n = len(self.ids)
        self.atual, self.alvo = [-1] * n, [-1] * n
        self.lo, self.hi = [0] * n, [180] * n
        self.contato = self.inicio = self.passo = self.relogio()
        self.retorno = {}
        self.audio = dict(modo="off", ultimo_comando=0, sessao=0)

    # --- tempo -----------------------------------------------------------
    def avancar(self):
        agora = self.relogio()
        if not self.ativa:
            self.passo = agora
            return
        limites = [agora]
        if self.seg["contato"]:
            limites.append(self.contato + 1.0)
        if self.seg["prazo"]:
            limites.append(self.inicio + self.duracao)
        ate = min(limites)
        dt = max(0.0, ate - self.passo)
        passos = 180 if self.velocidade == 0 else int(dt * self.velocidade + 1e-9)
        if passos:
            self.passo = ate
            for i, alvo in enumerate(self.alvo):
                d = alvo - self.atual[i]
                self.atual[i] += max(-passos, min(passos, d))
            if self.retorno and all(self.atual[i] == self.alvo[i] for i in self.retorno):
                for i, v in self.retorno.items():
                    self.alvo[i] = v
                self.retorno = {}
        if self.seg["contato"] and agora - self.contato >= 1.0:
            self.pausar("perda_contato_unificado" if self.membro == "cabeca" else "perda_contato")
        elif self.seg["prazo"] and agora - self.inicio >= self.duracao:
            self.pausar("prazo_sessao")

    def pausar(self, motivo):
        if not self.armado:
            return
        self.alvo = list(self.atual)
        self.retorno = {}
        self.ativa, self.pausada, self.motivo = False, True, motivo

    def desligar(self):
        self.armado = self.ativa = self.pausada = False
        self.off, self.motivo = 16, "cancelamento_manual"
        if self.membro != "cabeca":
            self.atual = [-1] * len(self.ids)
            self.alvo = list(self.atual)

    # --- transporte ------------------------------------------------------
    def tx(self, cfg, caminho, dados=None):
        if self.atraso_s:
            time.sleep(self.atraso_s)
        with self.trava:
            if self.offline:
                raise TimeoutError("placa simulada sem resposta")
            self.avancar()
            if caminho.startswith("/api/audio/"):
                return self.tx_audio(caminho, dados)
            if dados is None:
                self.consultas.append(caminho)
            else:
                self.comandos.append((caminho, copy.deepcopy(dados)))
                self.receber(caminho, dados)
                if self.perder_confirmacao:
                    self.perder_confirmacao = False
                    raise TimeoutError("confirmacao perdida")
            if caminho == "/api/bancada/eventos":
                return dict(eventos=[dict(ms=0, evento="boot_simulado")])
            return json.loads(json.dumps(self.estado()))

    def tx_audio(self, caminho, dados):
        a = self.audio
        if dados is not None:
            self.comandos.append((caminho, copy.deepcopy(dados)))
            if dados["boot_id"] != self.boot or dados["comando_id"] <= a["ultimo_comando"]:
                raise Rejeitado("audio")
            a.update(ultimo_comando=dados["comando_id"], sessao=a["sessao"] + 1,
                     modo="off" if dados["acao"] == "parar" else dados["acao"])
        else:
            self.consultas.append(caminho)
        return dict(firmware=HORIZONTAL_PCA_VERSION, mac=MACS["cabeca"], mic_api=1,
                    frequencia_hz=16000, canais=1, bits_pcm=16, bclk_gpio=13, ws_gpio=14,
                    sd_gpio=27, canal_i2s="left", boot_id=self.boot, ativo=a["modo"] != "off",
                    inicializado=a["modo"] != "off", rms=0, pico=0, **a)

    def receber(self, caminho, d):
        if caminho != "/api/manual/controle":
            raise Rejeitado("rota")
        if d["boot_id"] != self.boot or d["sessao_pwm"] != self.sessao or d["comando_id"] <= self.comando:
            raise Rejeitado("sessao_invalida")
        acao = d["acao"]
        if acao == "seguranca":
            self.seg = {k: bool(d["seg_" + k]) for k in ("contato", "wifi", "prazo")}
            self.sem_prazo = d.get("excecao_s") == 4294967295 and not all(self.seg.values())
        elif acao == "parar":
            self.pausar("parada_manual")
        elif acao in ("desabilitar_pwm", "manutencao"):
            self.desligar()
        elif acao in ("habilitar", "retomar"):
            retoma = self.armado
            if (acao == "retomar" and not self.pausada) or (acao == "habilitar" and self.armado and
                    (self.membro == "cabeca" or not self.pausada)):
                raise Rejeitado("habilitacao_bloqueada")
            n = range(len(self.ids))
            lo, hi, ini = ([d[f"{p}_{i}"] for i in n] for p in ("lo", "hi", "in"))
            if any(not 0 <= lo[i] <= ini[i] <= hi[i] <= 180 for i in n):
                raise Rejeitado("calibracao_invalida")
            self.lo, self.hi = lo, hi
            if not retoma:
                self.atual = list(ini)
            self.alvo = list(self.atual)
            self.armado, self.ativa, self.pausada = True, True, False
            self.sessao += 1
            self.velocidade, self.duracao, self.motivo = d["velocidade"], d["duracao_s"], "nenhum"
            self.contato = self.inicio = self.passo = self.relogio()
        elif acao in ("alvos", "contato"):
            if not self.ativa:
                raise Rejeitado("controle_inativo")
            alvos = {int(k[2:]): v for k, v in d.items() if k.startswith("t_")}
            if acao == "contato" and alvos:
                raise Rejeitado("contato_sem_alvos")
            if any(not self.lo[i] <= v <= self.hi[i] for i, v in alvos.items()):
                raise Rejeitado("alvo_invalido")
            self.velocidade = d["velocidade"]
            if acao == "alvos":
                self.retorno = {int(k[2:]): v for k, v in d.items() if k.startswith("r_")}
            for i, v in alvos.items():
                self.alvo[i] = v
            self.contato = self.relogio()
            if self.velocidade == 0:
                self.atual = list(self.alvo)
        else:
            raise Rejeitado(acao)
        self.comando = d["comando_id"]

    # --- telemetria simulada ----------------------------------------------
    def alimentacao(self):
        agora = self.relogio()
        movendo = sum(1 for a, b in zip(self.atual, self.alvo) if self.ativa and a != b)
        queda = self.queda_mv * max(0.0, 1 - (agora - self.queda_em) / 5)
        mv = int(5050 - 70 * movendo - queda - 6 * ((int(agora * 7) % 3) - 1))
        self.mv_min = mv if self.mv_min is None else min(self.mv_min, mv)
        return dict(api=1, valida=True, linha="5v", atual_mv=mv, minimo_boot_mv=self.mv_min)

    def telemetria(self):
        agora = self.relogio()
        return dict(rssi_dbm=self.rssi + (int(agora * 3) % 5) - 2, reset_reason=self.reset_reason,
                    uptime_ms=int((agora - self.ligada_em) * 1000), alimentacao=self.alimentacao())

    def falha(self, tipo):
        """Injecao de falhas, so no simulador: wifi | voltar | reset | tensao | sinal_fraco | sinal_bom."""
        with self.trava:
            if tipo == "wifi":
                self.offline = True
            elif tipo == "voltar":
                self.offline = False
            elif tipo == "reset":
                self.offline = False
                self.reiniciar(9)
            elif tipo == "tensao":
                self.queda_mv, self.queda_em = 700, self.relogio()
            elif tipo == "sinal_fraco":
                self.rssi = -79
            elif tipo == "sinal_bom":
                self.rssi = -52
            else:
                raise ValueError(tipo)

    # --- estado ----------------------------------------------------------
    def estado(self):
        tel = self.telemetria()
        if self.membro == "cabeca":
            nomes = [i.split(".")[-1] for i in self.ids]
            return dict(
                firmware=HORIZONTAL_PCA_VERSION, mac=MACS["cabeca"], boot_id=self.boot,
                sessao_pwm=self.sessao, ultimo_comando=self.comando, manutencao=not self.armado,
                atuadores_habilitados=self.armado, pca_inicializada=self.armado, armado=False,
                uptime_ms=tel["uptime_ms"], reset_reason=tel["reset_reason"], alimentacao=tel["alimentacao"],
                pwm_api=2, manual_api=5, slider_api=3, mandibula_bloqueada=True,
                estado_pwm="habilitado" if self.armado else "off_registradores_confirmados",
                canais_off_ultima_conferencia=self.off, sessao_max_ms=self.duracao * 1000,
                duracoes_permitidas_s=[15, 30, 60, 120, 300], velocidade_min=1, velocidade_max=10,
                externo_manual="nenhum", externos={},
                mandibula_protecao=dict(ativa=False, angulo=160, motivo=self.motivo),
                unificado=dict(api=7, cancelamento_pwm_api=1, fila_temporaria_api=1,
                               ativo=self.ativa, pausado=self.pausada, velocidade=self.velocidade,
                               posicoes=dict(zip(nomes, self.atual)), alvos=dict(zip(nomes, self.alvo)),
                               proxima_pose_pendente=bool(self.retorno), ciclo_max_us=900, rssi_dbm=tel["rssi_dbm"],
                               mapa=head_mapping(HORIZONTAL_PCA_VERSION)),
                seguranca=dict(api=2, excecao_ativa=not all(self.seg.values()),
                               sem_prazo=self.sem_prazo, **self.seg))
        base = dict(mac=MACS[self.membro], boot_id=self.boot, sessao=self.sessao,
                    sessao_pwm=self.sessao, ultimo_comando=self.comando, eixo_ativo=-1,
                    armado=self.armado, ativa=self.ativa, pausada=self.pausada,
                    falha_pca_travada=self.falha_pca, pwm_off_confirmados=self.off,
                    motivo=self.motivo, velocidade=self.velocidade, modo_padrao=True,
                    limites_configuraveis_api=1, seguranca=dict(api=1, **self.seg), eixos=[],
                    pca_online=self.armado, **tel)
        for i, a in enumerate(self.eixos):
            lo, hi = (self.lo[i], self.hi[i]) if self.armado else (a["min"], a["max"])
            linha = dict(id=i, nome=a["firmware_name"], canal=a["channel"], min=a["min"], max=a["max"],
                         neutro=a["rest"], atual_comandado=self.atual[i], destino=self.alvo[i])
            if self.membro == "estomago":
                linha.update(teste_min=lo, teste_max=hi)
            else:
                linha.update(limite_min=lo, limite_max=hi)
                if self.membro == "braco_e":
                    linha.update(pulso_min_us=544, pulso_max_us=2400)
                else:
                    linha.update(pulso_unidade=a["pulse_unit"], pulso_min=a["pulse_min"],
                                 pulso_max=a["pulse_max"], pulso_invertido=a["inverted"])
            base["eixos"].append(linha)
        if self.membro == "estomago":
            base.update(firmware=LIMIT_FIRMWARE, bancada_api=4, somente_bancada=False)
        else:
            base.update(firmware=self.firmware, membro=self.membro, braco_api=3, pca_endereco=64,
                        frequencia_hz=50, oscilador_hz=27000000, pwm_direto=False)
        return base


class Robo:
    """Quatro placas simuladas ligadas aos adaptadores reais do painel."""

    def __init__(self, pasta, relogio=time.monotonic):
        self.pasta = Path(pasta)
        self.placas = {m: Placa(m, relogio) for m in MACS}

    def ligar(self, servicos):
        token = "token-simulado-" * 4

        def grava(nome, **dados):
            destino = self.pasta / nome
            destino.write_text(json.dumps(dict(token=token, **dados)), encoding="utf-8")
            return destino

        hw = servicos["hardware"]
        hw.config_path = grava("cabeca.json", url=CABECA_URL, liberar_pwm_cabeca=True,
                               liberar_controle_unificado=True, liberar_microfone=True,
                               bloqueio_migracao_vertical_ch10=True)
        hw.transport = self.placas["cabeca"].tx
        tronco = servicos["trunk"]
        tronco.path = grava("tronco.json", url="http://192.168.3.120", mac=MACS["estomago"],
                            liberar_bancada=True, oe_gpio27_confirmado=True)
        tronco.tx = self.placas["estomago"].tx
        for lado, braco in servicos["arms"].items():
            membro = "braco_" + lado
            braco.path = grava(membro + ".json", url="http://192.168.3.12" + ("1" if lado == "e" else "2"),
                               mac=MACS[membro], liberar_bancada=True, sinais_pca_confirmados=True)
            braco.tx = self.placas[membro].tx
        return self

    def comandos(self):
        return {m: [d for _, d in p.comandos] for m, p in self.placas.items() if p.comandos}

    def falha(self, membro, tipo):
        self.placas[membro].falha(tipo)

    def consultas(self):
        return sum(len(p.consultas) for p in self.placas.values())

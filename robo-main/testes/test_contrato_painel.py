"""Congela o contrato existente: rotas, corpos, recusas e comandos enviados as placas.

Rotas novas sao permitidas. As registradas em contratos/*.json nao podem mudar.
Para regravar conscientemente: python testes/test_contrato_painel.py --gravar
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.testclient import TestClient

from painel_robertao.api import registrar_painel
from simulador_placas import Robo

PASTA = Path(__file__).parent / "contratos"
API = "/painel/api/v1"
MEMBROS = {"cabeca": ("/hardware/connect", "/hardware/head/unified", "head"),
           "estomago": ("/trunk/connect", "/trunk/control", "trunk"),
           "braco_e": ("/arms/e/connect", "/arms/e/control", "arm"),
           "braco_d": ("/arms/d/connect", "/arms/d/control", "arm")}


class Relogio:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Bancada:
    """Painel real com placas simuladas e relogio controlado."""

    def __init__(self, pasta, host="127.0.0.1"):
        self.relogio = Relogio()
        self.app = FastAPI()
        self.servicos = registrar_painel(self.app, db_path=Path(pasta) / "biblioteca.sqlite3")
        self.robo = Robo(pasta, self.relogio).ligar(self.servicos)
        self.cliente = TestClient(self.app, client=(host, 5000))
        self.csrf = {"X-Painel-CSRF": self.cliente.get(API + "/session").json()["csrf"]}
        self.ultimo = {}

    def post(self, rota, corpo=None):
        return self.cliente.post(API + rota, json={} if corpo is None else corpo, headers=self.csrf)

    def conectar_todos(self):
        self.ultimo = {m: self.post(r).json()[k] for m, (r, _, k) in MEMBROS.items()}

    def comando(self, membro, acao, **extra):
        _, rota, chave = MEMBROS[membro]
        s = self.ultimo[membro]
        sessao = s.get("sessao_pwm" if chave == "head" else "sessao")
        r = self.post(rota, dict(action=acao, boot=s["boot_id"], session=sessao, speed=10, duration=60, **extra))
        if r.status_code == 200:
            self.ultimo[membro] = r.json()[chave]
        return r


def rotas(app):
    def percorrer(lista):
        for rota in lista:
            if isinstance(rota, (APIRoute, APIWebSocketRoute)):
                yield rota
            elif hasattr(rota, "original_router"):  # FastAPI recente inclui routers sem achatar
                yield from percorrer(rota.original_router.routes)

    saida = {}
    for rota in percorrer(app.routes):
        if isinstance(rota, APIWebSocketRoute):
            saida["WS " + rota.path] = {}
            continue
        campo = rota.body_field
        modelo = None
        if campo is not None:
            tipo = campo.field_info.annotation
            modelo = tipo.model_json_schema() if hasattr(tipo, "model_json_schema") else str(tipo)
        for metodo in sorted(rota.methods):
            saida[metodo + " " + rota.path] = dict(
                status=rota.status_code or 200, corpo=modelo,
                consulta=sorted(p.name for p in rota.dependant.query_params),
                caminho=sorted(p.name for p in rota.dependant.path_params))
    return saida


def roteiro(b):
    """Mesmas acoes do painel antigo, uma vez por membro."""
    b.conectar_todos()
    alvos = {"cabeca": {"olho_d_h": 90}, "estomago": {"5": 100}, "braco_e": {"0": 100}, "braco_d": {"7": 100}}
    for m in MEMBROS:
        for acao, extra in [("habilitar", dict(confirmed=True)), ("contato", {}),
                            ("alvos", dict(targets=alvos[m])), ("parar", {}),
                            ("retomar" if m == "cabeca" else "habilitar", dict(confirmed=True)),
                            ("desabilitar_pwm", dict(confirmed=True))]:
            r = b.comando(m, acao, **extra)
            assert r.status_code == 200, (m, acao, r.text)
    return b.robo.comandos()


def expressao(b):
    b.conectar_todos()
    assert b.comando("cabeca", "habilitar", confirmed=True).status_code == 200
    antes = len(b.robo.comandos()["cabeca"])
    for preset in b.cliente.get(API + "/presets").json():
        s = b.ultimo["cabeca"]
        r = b.post("/presets/%s/execute" % preset["id"],
                   dict(action="contato", boot=s["boot_id"], session=s["sessao_pwm"], speed=10, duration=60))
        assert r.status_code == 200, (preset["id"], r.text)
        b.ultimo["cabeca"] = r.json()["head"]
    return b.robo.comandos()["cabeca"][antes:]


def medir():
    resultado = {}
    with tempfile.TemporaryDirectory() as pasta:
        b = Bancada(pasta)
        resultado["rotas"] = rotas(b.app)
        resultado["catalogo"] = b.cliente.get(API + "/joints").json()
    with tempfile.TemporaryDirectory() as pasta:
        resultado["comandos"] = roteiro(Bancada(pasta))
    with tempfile.TemporaryDirectory() as pasta:
        resultado["expressoes"] = expressao(Bancada(pasta))
    return json.loads(json.dumps(resultado))


class Contrato(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.atual = medir()

    def congelado(self, nome):
        return json.loads((PASTA / (nome + ".json")).read_text(encoding="utf-8"))

    def test_rotas_existentes_iguais(self):
        congeladas = self.congelado("rotas")
        self.assertGreaterEqual(len(congeladas), 60)
        for chave, valor in congeladas.items():
            self.assertIn(chave, self.atual["rotas"])
            self.assertEqual(valor, self.atual["rotas"][chave], chave)

    def test_comandos_enviados_as_placas_iguais(self):
        self.assertEqual(self.congelado("comandos"), self.atual["comandos"])

    def test_dezesseis_expressoes_enviam_os_mesmos_alvos(self):
        self.assertEqual(len(self.atual["expressoes"]), 16)
        self.assertEqual(self.congelado("expressoes"), self.atual["expressoes"])

    def test_catalogo_de_quarenta_juntas_igual(self):
        self.assertEqual(len(self.atual["catalogo"]["joints"]), 40)
        self.assertEqual(self.congelado("catalogo"), self.atual["catalogo"])


class Seguranca(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name

    def test_outro_aparelho_nao_comanda_nenhum_membro(self):
        b = Bancada(self.pasta, host="192.168.3.55")
        for membro, (_, rota, _) in MEMBROS.items():
            for acao in ("habilitar", "alvos", "contato", "parar", "desabilitar_pwm"):
                r = b.post(rota, dict(action=acao, boot=42, session=0, confirmed=True))
                self.assertEqual(r.status_code, 403, (membro, acao))
        r = b.post("/presets/neutra/execute", dict(action="alvos", boot=42, session=0))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(b.robo.comandos(), {})

    def test_conectar_apenas_consulta(self):
        b = Bancada(self.pasta)
        b.conectar_todos()
        self.assertEqual({s["state"] for s in b.ultimo.values()}, {"connected"})
        self.assertEqual(b.robo.comandos(), {})

    def test_sem_csrf_ou_com_outra_origem_recusa(self):
        b = Bancada(self.pasta)
        self.assertEqual(b.cliente.post(API + "/trunk/connect", json={}).status_code, 403)
        r = b.cliente.post(API + "/trunk/connect", json={}, headers={**b.csrf, "Origin": "http://outro.local"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(b.robo.consultas(), 0)

    def test_liberar_exige_confirmacao(self):
        b = Bancada(self.pasta)
        b.conectar_todos()
        for m in MEMBROS:
            self.assertEqual(b.comando(m, "habilitar", confirmed=False).status_code, 409)
        self.assertEqual(b.robo.comandos(), {})

    def test_pausa_mantem_sinal_e_desligar_cancela(self):
        b = Bancada(self.pasta)
        b.conectar_todos()
        for m, placa in b.robo.placas.items():
            b.comando(m, "habilitar", confirmed=True)
            b.comando(m, "parar")
            self.assertEqual((placa.armado, placa.pausada), (True, True), m)
            self.assertTrue(all(v >= 0 for v in placa.atual))
            b.comando(m, "desabilitar_pwm", confirmed=True)
            self.assertEqual((placa.armado, placa.off), (False, 16), m)

    def test_confirmacao_perdida_nao_repete(self):
        b = Bancada(self.pasta)
        b.conectar_todos()
        for m, placa in b.robo.placas.items():
            placa.perder_confirmacao = True
            self.assertEqual(b.comando(m, "habilitar", confirmed=True).status_code, 503, m)
            self.assertEqual(len(placa.comandos), 1, m)

    def test_reinicio_da_placa_invalida_a_sessao(self):
        b = Bancada(self.pasta)
        b.conectar_todos()
        for m, placa in b.robo.placas.items():
            b.comando(m, "habilitar", confirmed=True)
            placa.reiniciar()
            enviados = len(placa.comandos)
            self.assertIn(b.comando(m, "contato").status_code, (409, 503), m)
            # No maximo o contato com o boot antigo (recusado pela placa); nada mais e enviado e nada arma.
            self.assertLessEqual(len(placa.comandos), enviados + 1, m)
            self.assertIn(b.comando(m, "contato").status_code, (409, 503), m)
            self.assertLessEqual(len(placa.comandos), enviados + 1, m)
            self.assertFalse(placa.armado, m)

    def test_placa_para_sozinha_sem_contato_e_no_prazo(self):
        for espera, motivo in [(1.1, "perda_contato"), (61, "prazo_sessao")]:
            for m in MEMBROS:
                with self.subTest(m=m, motivo=motivo), tempfile.TemporaryDirectory() as pasta:
                    b = Bancada(pasta)
                    b.conectar_todos()
                    b.comando(m, "habilitar", confirmed=True)
                    placa = b.robo.placas[m]
                    if motivo == "prazo_sessao":
                        placa.seg["contato"] = False
                    b.relogio.t += espera
                    placa.avancar()
                    self.assertTrue(placa.pausada)
                    self.assertTrue(placa.motivo.startswith(motivo))


if __name__ == "__main__":
    if "--gravar" in sys.argv:
        PASTA.mkdir(exist_ok=True)
        for nome, valor in medir().items():
            texto = json.dumps(valor, indent=1, sort_keys=True, ensure_ascii=True) + "\n"
            (PASTA / (nome + ".json")).write_text(texto, encoding="utf-8", newline="\n")
    else:
        unittest.main()

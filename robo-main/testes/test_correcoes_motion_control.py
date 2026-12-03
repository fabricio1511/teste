"""Cada teste reproduz um erro comprovado do plano. Placas simuladas, sem rede."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from painel_robertao.dominio import Movement
from painel_robertao.unificado import Unified
from test_contrato_painel import API, MEMBROS, Bancada

OUTRO = "192.168.3.55"
POSE = {"name": "Pose", "targets": {"cabeca.olho_d_h": 85}}


def movimento(**alvos):
    quadro = {k.replace("__", "."): v for k, v in alvos.items()}
    return dict(name="Teste", keyframes=[dict(time_ms=0, targets=quadro), dict(time_ms=1000, targets=quadro)])


class Base(unittest.TestCase):
    host = "127.0.0.1"

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.b = Bancada(self.pasta, self.host)

    def req(self, metodo, rota, corpo=None, b=None):
        b = b or self.b
        return b.cliente.request(metodo, API + rota, json=corpo, headers=b.csrf)

    def calibrar(self, **juntas):
        """Grava pelo mesmo metodo da tela de Seguranca, em banco temporario."""
        from painel_robertao.calibracao import Calibration
        c = Calibration(self.pasta / "biblioteca_calibracoes.sqlite3", self.pasta / "auth.json")
        c.save({k.replace("__", "."): v for k, v in juntas.items()}, c.read()["revision"], extended=True)


class OutrosAparelhos(Base):
    """Itens 11 e 12: edicao e consulta as placas so pelo PC controlador."""
    host = OUTRO

    def test_edicoes_e_consultas_recusadas_com_403(self):
        pedidos = [("PUT", "/calibration", dict(revision=0, joints={})),
                   ("PUT", "/presets/neutra", dict(targets={"cabeca.olho_d_h": 85}, checksum="a" * 64)),
                   ("POST", "/movements", dict(movement=movimento(cabeca__olho_d_h=85))),
                   ("PUT", "/movements/x", dict(movement=movimento(cabeca__olho_d_h=85), expected_revision=1)),
                   ("POST", "/movements/x/duplicate", None),
                   ("POST", "/import", dict(schema_version=1, movement=movimento(cabeca__olho_d_h=85), checksum="x")),
                   ("POST", "/robot-programs/poses", POSE), ("PUT", "/robot-programs/poses/x", POSE),
                   ("POST", "/robot-programs/sequences", dict(name="S", steps=["x"])),
                   ("PUT", "/robot-programs/sequences/x", dict(name="S", steps=["x"])),
                   ("POST", "/hardware/connect", {}), ("POST", "/trunk/connect", {}),
                   ("POST", "/arms/e/connect", {}), ("POST", "/arms/d/connect", {})]
        for metodo, rota, corpo in pedidos:
            with self.subTest(rota=metodo + " " + rota):
                self.assertEqual(self.req(metodo, rota, corpo).status_code, 403)
        self.assertEqual(self.b.robo.consultas(), 0)

    def test_leituras_continuam_permitidas(self):
        for rota in ["/joints", "/movements", "/presets", "/robot-programs", "/control/catalog", "/status"]:
            self.assertEqual(self.req("GET", rota).status_code, 200, rota)


class EnderecoDoPC(Base):
    """Item 10: um unico endereco exato, sem ampliar quem comanda."""

    def hosts(self, conteudo):
        from painel_robertao import controlador
        arquivo = self.pasta / "controlador.json"
        if conteudo is not None:
            arquivo.write_text(conteudo, encoding="utf-8")
        return controlador.carregar(arquivo)

    def test_padrao_preservado_e_ip_configuravel(self):
        local = {"127.0.0.1", "::1"}
        self.assertEqual(self.hosts(None) - local, {"192.168.3.10"})
        self.assertEqual(self.hosts('{"ip":"192.168.3.77"}'), local | {"192.168.3.77"})

    def test_configuracao_invalida_fica_restrita_ao_proprio_pc(self):
        for ruim in ['{"ip":"0.0.0.0"}', '{"ip":"192.168.3.0/24"}', '{"ip":"*"}', '{"ip":"8.8.8.8"}',
                     '{"ip":["192.168.3.1"]}', '{"ip":"255.255.255.255"}', "{", '{"ip":"224.0.0.1"}', "[]"]:
            self.assertEqual(self.hosts(ruim), {"127.0.0.1", "::1"}, ruim)

    def test_nenhuma_rota_guarda_o_endereco_por_conta_propria(self):
        pasta = Path(__file__).resolve().parents[1] / "painel_robertao"
        donos = [p.name for p in pasta.glob("*.py") if '"192.168.3.10"' in p.read_text(encoding="utf-8")
                 or "'192.168.3.10'" in p.read_text(encoding="utf-8")]
        self.assertEqual(donos, ["controlador.py"])


class Biblioteca(Base):
    """Itens 15 e 16."""

    def test_neutro_calibrado_pode_ser_salvo_e_simulado(self):
        corpo = dict(movement=movimento(cabeca__pescoco_h=100))
        self.assertEqual(self.req("POST", "/movements", corpo).status_code, 422)
        self.calibrar(cabeca__pescoco_h=dict(min=0, max=180))
        self.assertEqual(self.req("POST", "/movements", corpo).status_code, 201)
        self.assertEqual(self.req("POST", "/simulations/validate", corpo).status_code, 200)
        self.assertEqual(self.req("POST", "/movements", dict(movement=movimento(cabeca__pescoco_h=181))).status_code, 422)

    def test_o_que_ja_era_aceito_continua_aceito(self):
        self.calibrar(cabeca__palpebra_sup_d=dict(max=30))
        corpo = dict(movement=movimento(cabeca__palpebra_sup_d=45))
        self.assertEqual(self.req("POST", "/movements", corpo).status_code, 201)

    def test_faixa_de_um_painel_nao_vaza_para_outro(self):
        self.calibrar(cabeca__pescoco_h=dict(min=0, max=180))
        with self.assertRaises(ValueError):
            Movement.model_validate(movimento(cabeca__pescoco_h=100))

    def test_duplicar_expressao_ampliada_nao_gera_erro_500(self):
        biblioteca = self.b.servicos["library"]
        atual = next(p for p in self.req("GET", "/presets").json() if p["id"] == "neutra")
        biblioteca.replace_expression("historico-v56-neutra", {"cabeca.pescoco_h": 150},
                                      {"cabeca.pescoco_h": 90}, atual["checksum"])
        r = self.req("POST", "/movements/historico-v56-neutra/duplicate")
        self.assertEqual(r.status_code, 409)
        self.assertIn("limites", r.json()["detail"])


class Excluir(Base):
    """Item 7."""

    def criar(self):
        pose = self.req("POST", "/robot-programs/poses", POSE).json()["id"]
        seq = self.req("POST", "/robot-programs/sequences", dict(name="S", steps=[pose])).json()["id"]
        return pose, seq

    def test_exige_confirmacao_e_protege_pose_em_uso(self):
        pose, seq = self.criar()
        self.assertEqual(self.req("DELETE", "/robot-programs/poses/" + pose).status_code, 409)
        r = self.req("DELETE", "/robot-programs/poses/%s?confirmed=true" % pose)
        self.assertEqual(r.status_code, 409)
        self.assertIn("S", r.json()["detail"])
        self.assertEqual(len(self.req("GET", "/robot-programs").json()), 2)
        self.assertEqual(self.req("DELETE", "/robot-programs/sequences/%s?confirmed=true" % seq).status_code, 200)
        self.assertEqual(self.req("DELETE", "/robot-programs/poses/%s?confirmed=true" % pose).status_code, 200)
        self.assertEqual(self.req("GET", "/robot-programs").json(), [])

    def test_tipo_errado_ou_inexistente_nao_apaga(self):
        pose, _ = self.criar()
        self.assertEqual(self.req("DELETE", "/robot-programs/sequences/%s?confirmed=true" % pose).status_code, 404)
        self.assertEqual(self.req("DELETE", "/robot-programs/poses/nada?confirmed=true").status_code, 404)

    def test_outro_aparelho_nao_apaga(self):
        pose, _ = self.criar()
        outro = Bancada(self.pasta, OUTRO)
        r = self.req("DELETE", "/robot-programs/poses/%s?confirmed=true" % pose, b=outro)
        self.assertEqual(r.status_code, 403)


class Mensagem(Base):
    """Item 5."""

    def test_mensagem_cita_a_versao_mais_recente(self):
        from painel_robertao import unificado
        texto = Path(unificado.__file__).read_text(encoding="utf-8")
        self.assertNotIn("Exige V5.23 com fila", texto)
        self.b.conectar_todos()
        self.b.robo.placas["cabeca"].estado = lambda e=self.b.robo.placas["cabeca"].estado: {**e(), "firmware": "V9"}
        r = self.b.comando("cabeca", "habilitar", confirmed=True)
        self.assertEqual(r.status_code, 409)
        self.assertIn("V5.30", r.json()["detail"])


class Travas(Base):
    """Itens 19 e 20."""

    def test_conectar_nao_publica_estado_pela_metade(self):
        hw = self.b.servicos["hardware"]
        original, vistos = hw.transport, []

        def tx(cfg, caminho, dados=None):
            if caminho == "/api/servos/status":
                vistos.append(hw.snapshot()["head"].get("state"))
            return original(cfg, caminho, dados)

        hw.transport = tx
        hw.refresh()
        self.assertEqual(vistos, ["not_checked"])
        self.assertEqual(hw.snapshot()["head"]["state"], "connected")

    def test_conectar_nao_atropela_comando_em_andamento(self):
        hw = self.b.servicos["hardware"]
        self.assertTrue(hw.control_lock.acquire(blocking=False))
        try:
            with patch("painel_robertao.api.ESPERA_CONECTAR_S", .05):
                self.assertEqual(self.b.post("/hardware/connect").status_code, 200)
            self.assertEqual(self.b.robo.placas["cabeca"].consultas, [])
        finally:
            hw.control_lock.release()

    def test_salvar_calibracao_do_braco_nao_segura_a_cabeca(self):
        hw = self.b.servicos["hardware"]
        livre = []
        braco = self.b.servicos["arms"]["e"]
        original = braco.refresh

        def refresh(*a, **k):
            ok = hw.control_lock.acquire(blocking=False)
            livre.append(ok)
            if ok:
                hw.control_lock.release()
            return original(*a, **k)

        with patch.object(braco, "refresh", refresh), \
                patch("painel_robertao.calibracao.Calibration.authorized", return_value=True):
            r = self.req("PUT", "/calibration", dict(revision=0, joints={"braco_e.punho": dict(rest=170)}))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(livre, [True])


class Acompanhamento(Base):
    """Itens 6, 13 e 14: leitura sem tocar as placas e sem dados privados."""

    def setUp(self):
        super().setUp()
        cache = patch("painel_robertao.acompanhamento.CACHE_S", 0)
        cache.start()
        self.addCleanup(cache.stop)

    def test_cache_curto_entre_celulares(self):
        with patch("painel_robertao.acompanhamento.CACHE_S", 60):
            primeiro = self.ler()
            self.b.conectar_todos()
            self.assertEqual(self.ler(), primeiro)

    def ler(self, b=None):
        r = (b or self.b).cliente.get(API + "/observe")
        self.assertEqual(r.status_code, 200)
        return r.json()

    def membro(self, dados, nome):
        return next(m for m in dados["members"] if m["id"] == nome)

    def test_muitos_celulares_nao_consultam_as_placas(self):
        self.b.conectar_todos()
        antes = self.b.robo.consultas()
        celulares = [Bancada.__new__(Bancada) for _ in range(8)]
        from fastapi.testclient import TestClient
        for i, c in enumerate(celulares):
            c.cliente = TestClient(self.b.app, client=("192.168.3.%d" % (60 + i), 1))
        linhas = [threading.Thread(target=lambda c=c: [self.ler(c) for _ in range(10)]) for c in celulares]
        [t.start() for t in linhas]
        [t.join() for t in linhas]
        self.assertEqual(self.b.robo.consultas(), antes)
        self.assertEqual(self.b.robo.comandos(), {})

    def test_estados_por_membro(self):
        d = self.ler()
        self.assertEqual({m["state"] for m in d["members"]}, {"desconectado"})
        self.b.conectar_todos()
        for m in MEMBROS:
            self.assertEqual(self.membro(self.ler(), m)["state"], "consultado", m)
            self.b.comando(m, "habilitar", confirmed=True)
            self.assertEqual(self.membro(self.ler(), m)["state"], "liberado", m)
            self.b.comando(m, "parar")
            self.assertEqual(self.membro(self.ler(), m)["state"], "pausado", m)
            self.b.robo.placas[m].perder_confirmacao = True
            self.b.comando(m, "desabilitar_pwm", confirmed=True)
            self.assertEqual(self.membro(self.ler(), m)["state"], "incerto", m)
            self.b.robo.placas[m].offline = True
            self.b.conectar_todos()
            self.assertEqual(self.membro(self.ler(), m)["state"], "incerto", m)
            self.b.robo.placas[m].offline = False
            self.b.conectar_todos()
            self.assertEqual(self.membro(self.ler(), m)["state"], "consultado", m)
            self.b.robo.placas[m].offline = True
            self.b.conectar_todos()
            self.assertEqual(self.membro(self.ler(), m)["state"], "falha", m)
            self.b.robo.placas[m].offline = False
            self.b.conectar_todos()

    def test_posicao_comandada_e_alvo_separados_das_quarenta_juntas(self):
        self.b.conectar_todos()
        for m in MEMBROS:
            self.b.comando(m, "habilitar", confirmed=True)
        self.b.comando("estomago", "alvos", targets={"5": 60})
        juntas = {j: v for m in self.ler()["members"] for j, v in m["joints"].items()}
        self.assertEqual(len(juntas), 40)
        self.assertEqual(juntas["estomago.rotacao"]["target"], 60)
        self.assertEqual(juntas["estomago.rotacao"]["commanded"], 95)
        self.assertTrue(self.ler()["commanded_only"])

    def test_sem_energia_nao_inventa_posicao(self):
        self.b.conectar_todos()
        for m in self.ler()["members"]:
            for valor in m["joints"].values():
                self.assertIsNone(valor["commanded"])
                self.assertIsNone(valor["target"])

    def test_nao_expoe_sessao_endereco_ou_token(self):
        self.b.conectar_todos()
        texto = json.dumps(self.ler())
        for proibido in ["192.168", "token", "02:00:00", "boot", "sess", "csrf", "mac\""]:
            self.assertNotIn(proibido, texto)

    def test_tempo_suspenso_visivel_sem_senha(self):
        self.assertEqual(self.ler()["timing"], {"connection_timeout": True, "pwm_timeout": True, "suspended": False})
        with patch.object(Unified, "control"):
            self.b.servicos["timing"].save(True, False, 0)


        self.assertEqual(self.ler()["timing"], {"connection_timeout": True, "pwm_timeout": False, "suspended": True})

    def test_acompanhar_nao_renova_sessao(self):
        self.b.conectar_todos()
        for m in MEMBROS:
            self.b.comando(m, "habilitar", confirmed=True)
        self.b.relogio.t += 1.2
        self.ler()
        for placa in self.b.robo.placas.values():
            placa.avancar()
            self.assertTrue(placa.pausada)

    def test_rota_so_aceita_leitura(self):
        for metodo in ("POST", "PUT", "DELETE"):
            self.assertIn(self.req(metodo, "/observe", {}).status_code, (404, 405))



import test_controle_navegador as navegador  # noqa: E402


@unittest.skipIf(navegador.MiniRacer is None, "V8 indisponivel")
class PreviaPainelAntigo(unittest.TestCase):
    """Item 2: a previa do painel antigo usa os neutros da calibracao salva."""

    def test_rascunho_passa_ao_neutro_salvo_sem_enviar_nada(self):
        f = navegador.BrowserControl()
        f.setUp()
        self.addCleanup(f.doCleanups)
        js = f.js
        js.eval("state.dirty=false;state.frames=[];state.expressionId=null;"
                "for(const j of state.joints){if(j.id==='estomago.rotacao')j.rest=86;if(j.id==='braco_e.rotacao')j.rest=140;}"
                "const capturado={};visualTransform=(id,v)=>capturado[id]=v;")
        self.assertTrue(js.eval("alignDraftPoseToCalibration()"))
        self.assertEqual(js.eval("state.pose['estomago.rotacao']"), 86)
        self.assertEqual(js.eval("capturado['viz-trunk']"), "rotate(0 230 285)")
        self.assertEqual(js.eval("sent.length"), 0)

    def test_rascunho_editado_nao_e_trocado(self):
        f = navegador.BrowserControl()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.js.eval("state.dirty=true;state.pose['estomago.rotacao']=33;")
        self.assertFalse(f.js.eval("alignDraftPoseToCalibration()"))
        self.assertEqual(f.js.eval("state.pose['estomago.rotacao']"), 33)


class TextosPainelAntigo(unittest.TestCase):
    """Item 1: sem '?' no lugar de acentos, graus ou setas."""

    def test_sem_interrogacao_no_lugar_de_acento(self):
        import re
        web = Path(__file__).resolve().parents[1] / "painel_robertao" / "web"
        for nome in ("index.html", "robot_control.js"):
            texto = (web / nome).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"[A-Za-zÀ-ú]\?[a-zà-ú]{1,3}\b(?!\.|\()", texto.replace("?v=", "")), [], nome)
            self.assertNotIn("'?/s", texto)
            self.assertNotIn("['?',", texto)


if __name__ == "__main__":
    unittest.main()

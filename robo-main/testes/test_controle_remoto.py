"""Controle pelo celular: pareamento aprovado no PC e trava de um controlador por vez. Placas simuladas."""
import tempfile
import unittest

from fastapi.testclient import TestClient

from test_contrato_painel import API, Bancada

CELULAR = "192.168.3.21"
APP = {"Origin": "http://localhost"}


class ControleRemoto(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.b = Bancada(pasta.name)
        self.cel = TestClient(self.b.app, client=(CELULAR, 5001))
        from painel_robertao.controle_remoto import remoto
        self.remoto = remoto()
        self.t = 1000.0
        self.remoto.relogio = lambda: self.t

    # ------------------------------------------------------------ auxiliares
    def parear(self):
        r = self.cel.post(API + "/remote/pair/request", json={"nome": "Celular do teste"}, headers=APP)
        self.assertEqual(r.status_code, 200, r.text)
        pedido, codigo = r.json()["pedido"], r.json()["codigo"]
        self.assertEqual(self.b.post("/remote/pair/approve", {"pedido": pedido, "codigo": codigo}).status_code, 200)
        token = self.cel.get(API + "/remote/pair/status", params={"pedido": pedido}).json()["token"]
        return {**APP, "X-Robertron-Token": token}

    def cel_post(self, rota, corpo, cab):
        return self.cel.post(API + rota, json=corpo, headers=cab)

    def liberar_tronco(self, post):
        post("/trunk/connect", {})
        s = self.b.cliente.get(API + "/trunk/status").json()["trunk"]
        return post("/trunk/control", {"action": "habilitar", "boot": s["boot_id"], "session": s["sessao"], "speed": 10,
                                       "duration": 60, "confirmed": True})

    # ---------------------------------------------------------------- testes
    def test_sem_pareamento_celular_nao_comanda(self):
        r = self.cel_post("/trunk/control", {"action": "parar", "boot": 1, "session": 1}, APP)
        self.assertEqual(r.status_code, 403)
        r = self.cel_post("/trunk/control", {"action": "parar", "boot": 1, "session": 1}, {**APP, "X-Robertron-Token": "falso"})
        self.assertEqual(r.status_code, 403)

    def test_pareamento_exige_codigo_certo_e_token_sai_uma_vez(self):
        r = self.cel.post(API + "/remote/pair/request", json={"nome": "Celular"}, headers=APP).json()
        self.assertEqual(self.b.post("/remote/pair/approve", {"pedido": r["pedido"], "codigo": "000000" if r["codigo"] != "000000" else "111111"}).status_code, 409)
        # Só o PC aprova
        self.assertEqual(self.cel_post("/remote/pair/approve", {"pedido": r["pedido"], "codigo": r["codigo"]}, APP).status_code, 403)
        self.assertEqual(self.b.post("/remote/pair/approve", {"pedido": r["pedido"], "codigo": r["codigo"]}).status_code, 200)
        primeira = self.cel.get(API + "/remote/pair/status", params={"pedido": r["pedido"]}).json()
        segunda = self.cel.get(API + "/remote/pair/status", params={"pedido": r["pedido"]}).json()
        self.assertIn("token", primeira)
        self.assertNotIn("token", segunda)

    def test_celular_pareado_comanda_e_trava_o_pc(self):
        cab = self.parear()
        r = self.liberar_tronco(lambda rota, corpo: self.cel_post(rota, corpo, cab))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.cel.get(API + "/remote/status", headers=cab).json()["voce"], True)
        # PC não comanda enquanto o celular controla...
        s = r.json()["trunk"]
        alvo = {"action": "contato", "boot": s["boot_id"], "session": s["sessao"], "speed": 10, "duration": 60, "targets": {}}
        self.assertEqual(self.b.post("/trunk/control", alvo).status_code, 409)
        # ...mas sempre pode pausar
        pausa = {"action": "parar", "boot": s["boot_id"], "session": s["sessao"], "speed": 10, "duration": 60}
        self.assertEqual(self.b.post("/trunk/control", pausa).status_code, 200)

    def test_pc_toma_o_controle_e_celular_fica_bloqueado(self):
        cab = self.parear()
        r = self.liberar_tronco(lambda rota, corpo: self.cel_post(rota, corpo, cab))
        s = r.json()["trunk"]
        self.assertEqual(self.b.post("/remote/lease/take").status_code, 200)
        contato = {"action": "contato", "boot": s["boot_id"], "session": s["sessao"], "speed": 10, "duration": 60, "targets": {}}
        self.assertEqual(self.cel_post("/trunk/control", contato, cab).status_code, 409)
        self.assertTrue(self.cel.get(API + "/remote/status", headers=cab).json()["tomado_pelo_pc"])
        # O celular ainda consegue pausar a própria sessão
        pausa = {"action": "parar", "boot": s["boot_id"], "session": s["sessao"], "speed": 10, "duration": 60}
        self.assertEqual(self.cel_post("/trunk/control", pausa, cab).status_code, 200)

    def test_trava_expira_sem_comandos(self):
        cab = self.parear()
        self.liberar_tronco(lambda rota, corpo: self.cel_post(rota, corpo, cab))
        self.t += 5
        self.assertIsNone(self.cel.get(API + "/remote/status").json()["dono"])
        self.b.post("/trunk/connect")
        s = self.b.cliente.get(API + "/trunk/status").json()["trunk"]
        contato = {"action": "parar", "boot": s["boot_id"], "session": s["sessao"], "speed": 10, "duration": 60}
        self.assertEqual(self.b.post("/trunk/control", contato).status_code, 200)

    def test_celular_nao_desliga_sinais_nem_edita(self):
        cab = self.parear()
        r = self.cel_post("/trunk/control", {"action": "desabilitar_pwm", "boot": 1, "session": 1, "confirmed": True}, cab)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.cel_post("/robot-programs/poses", {"name": "x", "targets": {}}, cab).status_code, 403)
        self.assertEqual(self.cel_post("/remote/lease/take", {}, cab).status_code, 403)

    def test_revogar_bloqueia_o_aparelho(self):
        cab = self.parear()
        ident = self.b.cliente.get(API + "/remote/devices").json()[0]["aparelho"]
        self.assertEqual(self.b.post(f"/remote/devices/{ident}/revoke").status_code, 200)
        self.assertEqual(self.cel_post("/trunk/connect", {}, cab).status_code, 403)

    def test_navegador_lan_pareia_sem_csrf_e_comanda_so_com_token(self):
        origem = "http://192.168.3.10:3000"
        cel = TestClient(self.b.app, base_url=origem, client=(CELULAR, 5001))
        cab = {"Origin": origem}
        self.assertEqual(cel.get("/painel/celular/").status_code, 200)
        self.assertEqual(cel.post(API + "/remote/pair/request", json={"nome": "Outro"}, headers={"Origin": "https://exemplo.com"}).status_code, 403)
        r = cel.post(API + "/remote/pair/request", json={"nome": "Celular Chrome"}, headers=cab)
        self.assertEqual(r.status_code, 200, r.text)
        pedido, codigo = r.json()["pedido"], r.json()["codigo"]
        self.assertEqual(cel.post(API + "/remote/pair/approve", json={"pedido": pedido, "codigo": codigo}, headers=cab).status_code, 403)
        self.assertEqual(cel.post(API + "/trunk/connect", json={}, headers=cab).status_code, 403)
        self.assertEqual(self.b.post("/remote/pair/approve", {"pedido": pedido, "codigo": codigo}).status_code, 200)
        token = cel.get(API + "/remote/pair/status", params={"pedido": pedido}).json()["token"]
        cab["X-Robertron-Token"] = token
        self.assertEqual(self.liberar_tronco(lambda rota, corpo: cel.post(API + rota, json=corpo, headers=cab)).status_code, 200)
        ident = self.b.cliente.get(API + "/remote/devices").json()[0]["aparelho"]
        self.assertEqual(self.b.post(f"/remote/devices/{ident}/revoke").status_code, 200)
        r = cel.post(API + "/trunk/connect", json={}, headers=cab)
        self.assertEqual(r.status_code, 403)
        self.assertIn("não pareado", r.json()["detail"])

    def test_token_invalido_nao_cai_para_csrf_pc(self):
        r = self.b.cliente.post(API + "/trunk/connect", json={}, headers={**self.b.csrf, "X-Robertron-Token": "invalido"})
        self.assertEqual(r.status_code, 403)

    def test_cors_so_para_o_app(self):
        r = self.cel.options(API + "/trunk/control", headers={**APP, "Access-Control-Request-Method": "POST",
                                                              "Access-Control-Request-Headers": "x-robertron-token,content-type"})
        self.assertEqual(r.headers.get("access-control-allow-origin"), "http://localhost")
        r = self.cel.options(API + "/trunk/control", headers={"Origin": "http://exemplo.com", "Access-Control-Request-Method": "POST"})
        self.assertNotEqual(r.headers.get("access-control-allow-origin"), "http://exemplo.com")


if __name__ == "__main__":
    unittest.main()

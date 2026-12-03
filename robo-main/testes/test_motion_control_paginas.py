"""Paginas do Robertron Motion Control: servidas na mesma origem e acompanhamento sem escrita."""
import re
import tempfile
import unittest
from pathlib import Path

from test_contrato_painel import Bancada

WEB = Path(__file__).resolve().parents[1] / "painel_robertao"
FONTE = Path(__file__).resolve().parents[1] / "painel_app" / "src"


class Paginas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.b = Bancada(pasta.name)

    def test_app_e_acompanhamento_servidos_sem_cache(self):
        for rota, marca in [("/painel/app", "Robertron Motion Control"), ("/painel/acompanhar", "Acompanhamento")]:
            r = self.b.cliente.get(rota)
            self.assertEqual(r.status_code, 200, rota)
            self.assertIn(marca, r.text)
            self.assertEqual(r.headers["cache-control"], "no-store")
            for recurso in re.findall(r'(?:src|href)="(/painel/[^"]+/assets/[^"]+)"', r.text):
                self.assertEqual(self.b.cliente.get(recurso).status_code, 200, recurso)

    def test_recurso_fora_da_pasta_recusado(self):
        for nome in ["..%2Fapi.py", "../api.py", "x.py", "index.html", "%2e%2e%2f%2e%2e%2fapi.py"]:
            self.assertIn(self.b.cliente.get("/painel/app/assets/" + nome).status_code, (404, 422), nome)

    def test_painel_antigo_continua(self):
        self.assertEqual(self.b.cliente.get("/painel").status_code, 200)

    def test_pacote_do_acompanhamento_nao_tem_funcoes_de_escrita(self):
        pacote = "".join(p.read_text(encoding="utf-8") for p in (WEB / "web_acompanhar" / "assets").glob("*.js"))
        self.assertGreater(len(pacote), 1000)
        for proibido in [r"X-Painel-CSRF", r"/session", r"[\"']POST[\"']", r"[\"']PUT[\"']", r"[\"']DELETE[\"']",
                         r"habilitar", r"desabilitar_pwm", r"/control(?!/catalog)", r"/unified", r"/connect",
                         r"/execute", r"/calibration", r"getUserMedia", r"/microphone", r"robot-programs/poses"]:
            achado = re.search(proibido, pacote)
            self.assertIsNone(achado, proibido + (" perto de: " + pacote[max(0, achado.start() - 60):achado.end() + 60] if achado else ""))

    def test_fonte_do_acompanhamento_so_importa_leitura(self):
        texto = (FONTE / "acompanhar" / "main.tsx").read_text(encoding="utf-8")
        importados = set(re.findall(r'from "([^"]+)"', texto))
        self.assertFalse({i for i in importados if i.startswith("../app")}, importados)
        leitura = (FONTE / "shared" / "leitura.ts").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'method:\s*"(\w+)"', leitura), ["GET"])


if __name__ == "__main__":
    unittest.main()

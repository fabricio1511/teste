"""Visão do robô: rotação das câmeras e modelo do detector servidos ao app (só leitura)."""
import tempfile
import unittest

from test_contrato_painel import API, Bancada
from painel_robertao.camera_control import ROOT


class VisaoRobo(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.b = Bancada(pasta.name)

    def test_cameras_informam_rotacao_e_estado(self):
        r = self.b.cliente.get(API + "/vision/cameras")
        self.assertEqual(r.status_code, 200)
        dados = r.json()
        self.assertEqual(sorted(dados), ["direita", "esquerda"])
        for lado in dados.values():
            self.assertIn(lado["rotacao"], (0, 90, 180, 270))
            self.assertIsInstance(lado["conectada"], bool)

    @unittest.skipUnless((ROOT / "efficientdet_lite0.tflite").is_file(), "modelo do detector ausente neste PC")
    def test_modelo_do_detector_servido(self):
        r = self.b.cliente.get("/painel/vision/efficientdet_lite0.tflite")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/octet-stream")

    def test_arquivo_fora_da_lista_recusado(self):
        for nome in ["../api.py", "outro.tflite", "x.task"]:
            self.assertIn(self.b.cliente.get("/painel/vision/" + nome).status_code, (404, 422), nome)


if __name__ == "__main__":
    unittest.main()

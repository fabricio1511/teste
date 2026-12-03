"""Teste de pixels/contratos sem modelos, servidor ou transporte a atuadores."""
import ast
import copy
from pathlib import Path
import time
import unittest

import cv2
import numpy as np
from fastapi import Response
from orientacao_camera import orientar_quadro_camera
from testes.test_seguranca_servidor import namespace_isolado

ROOT = Path(__file__).resolve().parents[1]


class OrientacaoCamera(unittest.TestCase):
    def setUp(self):
        self.imagem = np.zeros((480, 640, 3), dtype=np.uint8)
        self.imagem[:240, :320] = (10, 20, 200)
        self.imagem[240:, 320:] = (200, 100, 30)
        ok, jpeg = cv2.imencode('.jpg', self.imagem)
        assert ok
        self.jpeg = jpeg.tobytes()
        self.tree, self.ns = namespace_isolado()
        self.ns.update(cv2=cv2, np=np, Response=Response, time=time,
                       orientar_quadro_camera=orientar_quadro_camera,
                       estado_cameras={lado: {"jpeg": self.jpeg, "deteccoes_timestamp": 0,
                                              "versao": 1, "processada": 0, "caixas_yolo": []}
                                       for lado in ("esquerda", "direita")})
        nomes = {"monitor_camera", "monitor_recorte", "monitor_qwen"}
        nodes = []
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in nomes:
                node = copy.deepcopy(node)
                node.decorator_list = []
                nodes.append(node)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "monitores_isolados", "exec"), self.ns)

    def test_esquerda_180_sem_mutar_entrada_e_direita_preservada(self):
        copia = self.imagem.copy()
        corrigida = orientar_quadro_camera("esquerda", self.imagem)
        np.testing.assert_array_equal(corrigida[0, 0], copia[-1, -1])
        np.testing.assert_array_equal(corrigida[-1, -1], copia[0, 0])
        np.testing.assert_array_equal(self.imagem, copia)
        self.assertIs(orientar_quadro_camera("direita", self.imagem), self.imagem)
        self.assertIsNone(orientar_quadro_camera("esquerda", None))

    def test_endpoint_raw_preserva_bytes_e_monitor_yolo_gira(self):
        self.assertEqual(self.ns["monitor_camera"]("esquerda", 0).body, self.jpeg)
        monitor = self.ns["monitor_camera"]("esquerda", 1)
        imagem = cv2.imdecode(np.frombuffer(monitor.body, np.uint8), cv2.IMREAD_COLOR)
        np.testing.assert_allclose(imagem[20, 20], (200, 100, 30), atol=6)
        self.assertEqual(self.ns["estado_cameras"]["esquerda"]["jpeg"], self.jpeg)

    def test_recorte_yolo_e_qwen_com_quadro_inteiro_orientados(self):
        crop = self.ns["monitor_recorte"]("esquerda")
        qwen = self.ns["monitor_qwen"]("esquerda")
        crop_im = cv2.imdecode(np.frombuffer(crop.body, np.uint8), cv2.IMREAD_COLOR)
        qwen_im = cv2.imdecode(np.frombuffer(qwen.body, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(crop_im.shape[:2], (336, 448))
        self.assertEqual(qwen_im.shape[:2], (360, 480))
        np.testing.assert_allclose(qwen_im[20, 20], (200, 100, 30), atol=6)
        np.testing.assert_allclose(qwen_im[-20, -20], (10, 20, 200), atol=6)

    def test_worker_e_qwen_usam_mesma_orientacao_antes_de_recortar_ou_reduzir(self):
        for name in ["trabalhador_yolo_duas_cameras", "processar_qwen_por_voz"]:
            func = next(n for n in self.tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
            calls = [n for n in ast.walk(func) if isinstance(n, ast.Call)]
            orientacoes = [n for n in calls if isinstance(n.func, ast.Name)
                           and n.func.id == "orientar_quadro_camera"]
            self.assertEqual(len(orientacoes), 1, name)
            self.assertEqual(ast.unparse(orientacoes[0]), "orientar_quadro_camera(lado, quadro)")
            if name == "processar_qwen_por_voz":
                resize = next(n for n in calls if isinstance(n.func, ast.Attribute) and n.func.attr == "resize")
                self.assertLess(orientacoes[0].lineno, resize.lineno)
            else:
                roi = next(n for n in calls if isinstance(n.func, ast.Name) and n.func.id == "roi_central_fisheye")
                self.assertLess(orientacoes[0].lineno, roi.lineno)


if __name__ == "__main__":
    unittest.main()

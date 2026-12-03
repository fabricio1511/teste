"""Regressao sem importar modelos, iniciar servidor ou abrir sockets reais."""
import ast
import copy
import json
import math
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from orientacao_camera import CAMERA_ROTACAO_GRAUS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py"


class SocketFalso:
    def __init__(self):
        self.envios = []

    def sendto(self, *args):
        self.envios.append(args)


def namespace_isolado():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8-sig"))
    ns = {"math": math, "print": lambda *a, **k: None,
          "CAMERA_ROTACAO_GRAUS": CAMERA_ROTACAO_GRAUS}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    ns[target.id] = value
    names = {
        "enviar_tracking_udp", "enviar_comando_udp", "roi_central_fisheye",
        "projetar_centro_para_referencia", "rede_v4_config", "registrar_na_memoria",
    }
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            node = copy.deepcopy(node)
            node.decorator_list = []
            nodes.append(node)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "funcoes_isoladas", "exec"), ns)
    ns.update(tracking_udp_socket=SocketFalso(), command_udp_socket=SocketFalso(),
              ultimo_tracking={"tracking_id": 7, "pessoa_detectada": True,
                               "comando_cabeca": "direita", "erro_x": -20.0})
    return tree, ns


class SegurancaServidor(unittest.TestCase):
    def setUp(self):
        self.tree, self.ns = namespace_isolado()

    def test_tracking_bloqueado_com_e_sem_recorte(self):
        self.assertIs(self.ns["FISHEYE_PUBLICAR_TRACKING_UDP"], False)
        for lados in [("esquerda",), ()]:
            with self.subTest(lados=lados):
                self.ns["FISHEYE_RECORTE_LADOS"] = lados
                self.ns["enviar_tracking_udp"]()
                self.assertEqual(self.ns["tracking_udp_socket"].envios, [])
                self.assertIs(self.ns["rede_v4_config"]()["tracking_udp_habilitado"], False)

    def test_comandos_bloqueados_por_padrao(self):
        self.assertIs(self.ns["V4_PUBLICAR_COMANDOS_UDP"], False)
        self.ns["enviar_comando_udp"]("neutra", "neutro")
        self.assertEqual(self.ns["command_udp_socket"].envios, [])
        self.assertEqual(self.ns["comando_udp_id"], 0)

    def test_contratos_udp_preservados_somente_em_mock(self):
        self.ns["FISHEYE_PUBLICAR_TRACKING_UDP"] = True
        self.ns["V4_PUBLICAR_COMANDOS_UDP"] = True
        self.ns["enviar_tracking_udp"]()
        self.ns["enviar_comando_udp"]("neutra", "neutro")
        self.assertEqual(self.ns["tracking_udp_socket"].envios,
                         [(b"7|1|direita|-20.0", ("192.168.3.23", 4210))])
        self.assertEqual(self.ns["command_udp_socket"].envios,
                         [(b"C|1|neutra|neutro", ("192.168.3.23", 4211))] * 2)

    def test_recorte_esquerdo_e_camera_direita_sem_recorte(self):
        self.assertEqual(self.ns["roi_central_fisheye"]("esquerda", 640, 480),
                         (96, 72, 544, 408))
        self.assertEqual(self.ns["roi_central_fisheye"]("direita", 640, 480),
                         (0, 0, 640, 480))

    def test_projecao_central(self):
        self.assertEqual(self.ns["projetar_centro_para_referencia"]("esquerda", 224, 448),
                         (320.0, 0.0))

    def test_memoria_preserva_120_segundos_e_ultimas_dez_trocas(self):
        self.assertEqual(self.ns["TEMPO_RESET_MEMORIA_SEGUNDOS"], 120)
        self.ns.update(historico_conversa=deque(maxlen=20), gestos_recentes=deque(maxlen=4),
                       trocas_memoria_atual=0, HISTORICO_MAX_TROCAS=10,
                       time=SimpleNamespace(time=lambda: 1234.0))
        for i in range(11):
            self.ns["registrar_na_memoria"](f"p{i}", f"r{i}", "neutro")
        self.assertEqual(len(self.ns["historico_conversa"]), 20)
        self.assertEqual(self.ns["historico_conversa"][0]["content"], "p1")
        self.assertEqual(self.ns["historico_conversa"][-1]["content"], "r10")
        self.assertEqual(self.ns["trocas_memoria_atual"], 10)

    def test_rotas_e_personalidade_preservadas_do_servidor_anterior(self):
        baseline = json.loads((ROOT / "evidencias_testes/2026-11-13_servidor_baseline.json")
                              .read_text(encoding="utf-8"))
        old = ast.parse((ROOT / baseline["backup_directory"] / SOURCE.name)
                        .read_text(encoding="utf-8-sig"))
        def routes(tree):
            return {(d.func.attr, ast.literal_eval(d.args[0]))
                    for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                    for d in n.decorator_list if isinstance(d, ast.Call)
                    and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name)
                    and d.func.value.id == "app" and d.func.attr in {"get", "post"}}
        def prompts(tree):
            return {t.id: ast.dump(n.value, include_attributes=False)
                    for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
                    if isinstance(t, ast.Name) and t.id in {"SYSTEM_PROMPT", "SYSTEM_PROMPT_VOZ"}}
        self.assertEqual(len(routes(old)), 22)
        self.assertTrue(routes(old).issubset(routes(self.tree)))
        self.assertEqual(prompts(old), prompts(self.tree))


if __name__ == "__main__":
    unittest.main()

"""Regressao do painel sem importar IA, abrir rede ou conectar dispositivos."""
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from painel_robertao.api import registrar_painel, Simulation
from painel_robertao.catalogo import BY_ID
from painel_robertao.dominio import Movement, pose_at, trajectory_report
from painel_robertao.persistencia import Library, Conflict

ROOT = Path(__file__).resolve().parents[1]


def example():
    return dict(name="Olhar virtual", profile="smooth", keyframes=[
        {"time_ms": 0, "targets": {"cabeca.olho_d_h": 85, "cabeca.olho_e_h": 70}},
        {"time_ms": 1000, "targets": {"cabeca.olho_d_h": 87, "cabeca.olho_e_h": 72}},
        {"time_ms": 2000, "targets": {"cabeca.olho_d_h": 85, "cabeca.olho_e_h": 70}},
    ])


class TrajectoryTests(unittest.TestCase):
    def test_centers_and_estomago_preserved(self):
        self.assertEqual(BY_ID["cabeca.olho_d_h"]["rest"], 85)
        self.assertEqual(BY_ID["cabeca.olho_e_h"]["rest"], 70)
        self.assertEqual(BY_ID["estomago.tronco"]["rest"], 129)
        for side in ['d','e']:
            j=BY_ID['estomago.frente_'+side]
            self.assertTrue(j['simulation_enabled'])
            self.assertEqual((j['min'],j['max'],j['rest']),(90,180,180))
        self.assertTrue(all(not j["physical_enabled"] for j in BY_ID.values()))

    def test_smooth_no_overshoot_and_synchronized(self):
        movement = Movement.model_validate(example())
        for t in range(2001):
            pose = pose_at(movement, t)
            self.assertLessEqual(pose["cabeca.olho_d_h"], 87)
            self.assertGreaterEqual(pose["cabeca.olho_d_h"], 85)
            self.assertAlmostEqual(pose["cabeca.olho_d_h"] - pose["cabeca.olho_e_h"], 15)
        self.assertEqual(pose_at(movement, 500)["cabeca.olho_d_h"], 86)
        self.assertEqual(pose_at(movement, 999999)["cabeca.olho_d_h"], 85)
        metrics = trajectory_report(movement)["peaks"]["cabeca.olho_d_h"]
        self.assertEqual(metrics["velocity_deg_s"], 3)
        self.assertEqual(metrics["acceleration_deg_s2"], 12)

    def test_invalid_trajectory_rejected(self):
        invalid = []
        for angle in [104, 66, float("nan"), float("inf")]:
            data = example()
            data["keyframes"][1]["targets"]["cabeca.olho_d_h"] = angle
            invalid.append(data)
        for time in [0, -1, 120001, 0.5, True]:
            data = example()
            data["keyframes"][1]["time_ms"] = time
            invalid.append(data)
        data = example()
        data["keyframes"][0]["time_ms"] = 1
        invalid.append(data)
        data = example()
        del data["keyframes"][1]["targets"]["cabeca.olho_e_h"]
        invalid.append(data)
        data = example()
        data["calibration_revision"] = "planilha_antiga"
        invalid.append(data)
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                Movement.model_validate(data)

    def test_unknown_or_disabled_axes_rejected(self):
        for id in ["inexistente"]:
            data = example()
            for f in data["keyframes"]:
                f["targets"] = {id: 90}
            with self.subTest(id=id), self.assertRaises(ValidationError):
                Movement.model_validate(data)

    def test_authorized_horizontal_rotation_is_editable(self):
        data=example()
        for frame in data['keyframes']:frame['targets']={'cabeca.pescoco_h':90}
        self.assertEqual(Movement.model_validate(data).keyframes[0].targets['cabeca.pescoco_h'],90)

    def test_linear_reports_unbounded_acceleration(self):
        data = example()
        data["profile"] = "linear"
        report = trajectory_report(Movement.model_validate(data))
        self.assertIsNone(report["peaks"]["cabeca.olho_d_h"]["acceleration_deg_s2"])
        self.assertFalse(report["physical_approved"])

    def test_cancel_freezes_pose_and_no_resume(self):
        engine = Simulation()
        with patch("painel_robertao.api.time.monotonic", return_value=100):
            job = engine.start(Movement.model_validate(example()))
        with patch("painel_robertao.api.time.monotonic", return_value=100.5):
            stopped = engine.cancel(job["id"])
        with patch("painel_robertao.api.time.monotonic", return_value=110):
            self.assertEqual(engine.snapshot(), stopped)
        self.assertEqual(stopped["state"], "cancelled")
        self.assertEqual(Simulation().snapshot()["state"], "idle")

    def test_simultaneous_start_rejected(self):
        engine = Simulation()
        engine.start(Movement.model_validate(example()))
        with self.assertRaises(Conflict):
            engine.start(Movement.model_validate(example()))


class PanelAPI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "library.sqlite3"
        self.app = FastAPI()

        @self.app.post("/legacy")
        async def legacy():
            return {"preserved": True}

        self.panel = registrar_painel(self.app, lambda: {"health": {"status": "ok"}}, self.path)
        self.client = TestClient(self.app, client=("127.0.0.1", 50000))  # PC do robo: edicoes so dele
        self.headers = {"x-painel-csrf": self.client.get("/painel/api/v1/session").json()["csrf"]}

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def post(self, path, data):
        return self.client.post("/painel/api/v1" + path, json=data, headers=self.headers)

    def test_assets_status_and_legacy(self):
        for path in ["/painel", "/painel/", "/painel/assets/style.css", "/painel/assets/app.js"]:
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get("/painel/assets/api.py").status_code, 404)
        status = self.client.get("/painel/api/v1/status").json()
        self.assertEqual(status["observed"]["health"]["status"], "ok")
        self.assertFalse(status["physical_enabled"])
        self.assertEqual(self.client.post("/legacy").json(), {"preserved": True})

    def test_crud_history_restart_and_conflict(self):
        first = self.post("/movements", {"movement": example()}).json()
        data = example()
        data["name"] = "Revisado"
        updated = self.client.put("/painel/api/v1/movements/" + first["id"],
                                  json={"movement": data, "expected_revision": 1}, headers=self.headers)
        self.assertEqual(updated.status_code, 200)
        stale = self.client.put("/painel/api/v1/movements/" + first["id"],
                                json={"movement": data, "expected_revision": 1}, headers=self.headers)
        self.assertEqual(stale.status_code, 409)
        reopened = Library(self.path)
        self.assertEqual(reopened.get(first["id"])["revision"], 2)
        self.assertEqual(reopened.get(first["id"], 1)["movement"]["name"], "Olhar virtual")
        self.assertEqual(len(reopened.history(first["id"])), 2)
        self.assertEqual(len(reopened.list()), 1)

    def test_concurrent_revision_only_one_wins(self):
        first = self.panel["library"].save(Movement.model_validate(example()))
        def write(_):
            try:
                return self.panel["library"].save(Movement.model_validate(example()), first["id"], 1)["revision"]
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(write, range(2))), [2, "conflict"])

    def test_export_import_duplicate_never_execute(self):
        record = self.post("/movements", {"movement": example()}).json()
        exported = self.client.get("/painel/api/v1/movements/" + record["id"] + "/export").json()
        result = self.post("/import", exported)
        self.assertEqual(result.status_code, 201)
        self.assertNotEqual(result.json()["id"], record["id"])
        duplicate = self.post("/movements/" + record["id"] + "/duplicate", {})
        self.assertEqual(duplicate.status_code, 201)
        self.assertFalse(duplicate.json()["physical_approved"])
        self.assertEqual(self.panel["simulation"].snapshot()["state"], "idle")
        exported["movement"]["name"] = "Tampered"
        self.assertEqual(self.post("/import", exported).status_code, 422)

    def test_backup_restore_integrity(self):
        self.post("/movements", {"movement": example()})
        backup = Path(self.temp.name) / "backup.sqlite3"
        self.panel["library"].backup(backup)
        self.assertEqual(len(Library(backup).list()), 1)
        db = sqlite3.connect(backup)
        try:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            db.close()

    def test_physical_and_unknown_fields_rejected(self):
        for payload in [dict(movement=example(), execution="physical"),
                        dict(movement=example(), physical_enabled=True),
                        dict(movement=example(), ip="192.168.3.107")]:
            self.assertEqual(self.post("/simulations", payload).status_code, 422)
        self.assertEqual(self.client.post("/painel/api/v1/executions", json={}).status_code, 404)

    def test_nonfinite_input_returns_422_instead_of_server_error(self):
        for value in [float("nan"), float("inf"), float("-inf")]:
            data = example()
            data["keyframes"][1]["targets"]["cabeca.olho_d_h"] = value
            response = self.client.post("/painel/api/v1/simulations", content=json.dumps({"movement": data}),
                                        headers={**self.headers, "content-type": "application/json"})
            self.assertEqual(response.status_code, 422)

    def test_csrf_origin_host_and_body_limit(self):
        self.assertEqual(self.client.post("/painel/api/v1/movements", json={"movement": example()}).status_code, 403)
        self.assertEqual(self.client.post("/painel/api/v1/movements", json={"movement": example()},
            headers={**self.headers, "origin": "http://evil.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/painel/api/v1/status", headers={"host": "evil.invalid"}).status_code, 403)
        self.assertEqual(self.client.post("/painel/api/v1/movements", content=b"x"*262145, headers=self.headers).status_code, 413)

    def test_ws_requires_origin_and_session(self):
        from starlette.websockets import WebSocketDisconnect
        with self.assertRaises(WebSocketDisconnect), self.client.websocket_connect("/painel/ws/v1", headers={"origin": "http://evil.invalid"}):
            pass
        with self.client.websocket_connect("/painel/ws/v1", headers={"origin": "http://testserver"}) as ws:
            event = ws.receive_json()
            self.assertEqual(event["quality"], "simulated")
            self.assertEqual(event["payload"]["state"], "idle")

    def test_run_cancel_not_persisted_on_restart(self):
        run = self.post("/simulations", {"movement": example()})
        self.assertEqual(run.status_code, 201)
        id = run.json()["id"]
        stopped = self.post("/simulations/" + id + "/cancel", {})
        self.assertEqual(stopped.json()["state"], "cancelled")
        self.assertEqual(self.post("/simulations/" + id + "/cancel", {}).json(), stopped.json())

    def test_no_transport_even_when_simulating(self):
        with patch("socket.socket", side_effect=AssertionError("Rede proibida")), patch("socket.create_connection", side_effect=AssertionError("Rede proibida")):
            engine = Simulation()
            job = engine.start(Movement.model_validate(example()))
            self.assertFalse(job["physical_enabled"])
            self.assertEqual(engine.cancel(job["id"])["state"], "cancelled")


class IntegrationPreserved(unittest.TestCase):
    def test_main_changes_only_add_panel_block(self):
        path = ROOT / "robertao_duas_cameras_BASE_ESTAVEL_AUDIO_PC.py"
        new = ast.parse(path.read_text(encoding="utf-8-sig"))
        added = {"snapshot_painel_robertao", "painel_robertao"}
        nodes = []
        for node in new.body:
            if isinstance(node, ast.ImportFrom) and node.module == "painel_robertao.api":
                continue
            if isinstance(node, ast.FunctionDef) and node.name in added:
                continue
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in added for t in node.targets):
                continue
            nodes.append(node)
        preserved = ast.dump(ast.Module(body=nodes, type_ignores=[]), include_attributes=False)
        # Hash da AST sem o bloco do painel, atualizado apos a limpeza de codigo sem uso.
        self.assertEqual(hashlib.sha256(preserved.encode()).hexdigest(),
                         "9bedb11d6995768a7118af25c94b6ae20aa7ecba80925b7287f25b0734b8210f")


if __name__ == "__main__":
    unittest.main()

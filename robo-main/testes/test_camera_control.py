"""Limites de visão e rastreamento em V8 com dados sintéticos."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import test_controle_navegador as browser
from painel_robertao.api import registrar_painel
from painel_robertao.camera_control import validate_camera_command
from painel_robertao.calibracao import Calibration


class CameraLimits(unittest.TestCase):
    def test_camera_resume_requires_current_revision_and_no_targets(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            panel = registrar_painel(app, db_path=Path(folder) / "library.sqlite3")
            received = []
            panel["arms"]["e"].control = lambda **kwargs: received.append(kwargs) or {}
            with TestClient(app, client=("127.0.0.1", 1000)) as client:
                base = "/painel/api/v1"
                csrf = {"X-Painel-CSRF": client.get(base + "/session").json()["csrf"]}
                headers = {**csrf, "X-Robertao-Camera-Revision": "0"}
                url = base + "/arms/e/control"
                body = dict(action="habilitar", confirmed=True, resume_command=4, boot=1, session=2, speed=40)
                self.assertEqual(client.post(url, headers=csrf, json=body).status_code, 422)
                self.assertEqual(client.post(url, headers={**headers, "X-Robertao-Camera-Revision": "-1"},
                                             json=body).status_code, 409)
                self.assertEqual(client.post(url, headers=headers, json={**body, "targets": {"0": 100}}).status_code, 422)
                result = client.post(url, headers=headers, json=body)
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(len(received), 1)
                self.assertEqual(received[0]["resume_command"], 4)

    def test_camera_routes_require_current_limits_member_axes_and_controlled_speed(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            registrar_painel(app, db_path=Path(folder) / "library.sqlite3")
            with TestClient(app, client=("127.0.0.1", 1000)) as client:
                base = "/painel/api/v1"
                profile = client.get(base + "/camera-control/limits").json()
                self.assertEqual(len(profile["axes"]), 37)  # 33 + os quatro eixos dos olhos
                self.assertNotIn("estomago.rotacao", profile["axes"])
                self.assertEqual(profile["axes"]["cabeca.pescoco_v"]["max"], 120)
                headers = {
                    "X-Painel-CSRF": client.get(base + "/session").json()["csrf"],
                    "X-Robertao-Camera-Revision": str(profile["revision"]),
                }
                url = base + "/hardware/head/unified"
                body = {"action":"alvos","targets":{"pescoco_v":121},"speed":5,"boot":1,"session":1}
                result = client.post(url, headers=headers, json=body)
                self.assertEqual(result.status_code, 409)
                self.assertIn("limites atuais", result.json()["detail"])
                self.assertEqual(client.post(url, headers=headers, json={**body,"speed":181}).status_code,422)
                result = client.post(url, headers={**headers,"X-Robertao-Camera-Revision":"-1"}, json=body)
                self.assertEqual(result.status_code,409)
                self.assertIn("Calibracao alterada", result.json()["detail"])
            calibration=Calibration(Path(folder)/"library_calibracoes.sqlite3",Path(folder)/"auth.json")
            validate_camera_command(calibration,url,str(profile["revision"]),{
                "action":"alvos","targets":{"pescoco_v":120,"mandibula":125},"speed":0,
            })



    def test_camera_requests_to_different_members_run_concurrently(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            members = registrar_painel(app, db_path=Path(folder)/"library.sqlite3")["arms"]
            handshake = Barrier(2, timeout=2)

            def simulated_control(**kwargs):
                handshake.wait()
                return {"accepted": kwargs["targets"]}

            for device in members.values():
                device.control = simulated_control
            with TestClient(app, client=("127.0.0.1",1000)) as client:
                base = "/painel/api/v1"
                headers = {
                    "X-Painel-CSRF":client.get(base+"/session").json()["csrf"],
                    "X-Robertao-Camera-Revision":"0",
                }
                payload = dict(action="alvos", targets={"6":100}, speed=5, boot=1, session=1)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(
                        lambda side:client.post(base+f"/arms/{side}/control",headers=headers,json=payload),
                        ("e","d"),
                    ))
                self.assertEqual([r.status_code for r in results],[200,200])


@unittest.skipIf(browser.MiniRacer is None,"V8 indisponivel")
class CameraGeometry(unittest.TestCase):
    def setUp(self):
        self.js = browser.MiniRacer()
        self.addCleanup(self.js.close)
        self.js.eval((browser.ROOT / "painel_robertao/web/camera_tracking.js").read_text(encoding="utf-8"))

    def test_reuses_independent_real_intervals(self):
        cases = [
            ("braco_e.indicador",1,{"min":30,"max":180,"rest":180},False,30),
            ("braco_d.indicador",1,{"min":10,"max":180,"rest":180},False,10),
            ("estomago.lateral_d",9,{"min":120,"max":180,"rest":180},False,120),
            ("estomago.tronco",-2,{"min":105,"max":150,"rest":129},False,105),
            ("estomago.tronco",2,{"min":105,"max":150,"rest":129},True,105),
            ("cabeca.pescoco_v",0,{"min":0,"max":120,"rest":60},False,60),
        ]
        for key,signal,limits,invert,expected in cases:
            args = ",".join(map(json.dumps,(key,signal,limits,invert)))
            self.assertEqual(self.js.eval(f"cameraGeometry.mapAngle({args})"),expected)

    def test_distinguishes_lateral_and_frontal_and_rejects_second_operator(self):
        self.js.eval("""
          const p=Array(33).fill(null);
          function pt(x,y,z){return {x,y,z,visibility:1};}
          Object.assign(p,{11:pt(1,0,0),12:pt(-1,0,0),23:pt(1,2,0),24:pt(-1,2,0),
                           13:pt(2,0,0),14:pt(-1,0,-1),15:pt(3,0,0),16:pt(-1,0,-2)});
          const pose={landmarks:[p],worldLandmarks:[p]};
          const frame=cameraGeometry.features(pose,{},{},1);
          const sample=frame.values;
        """)
        self.assertEqual(self.js.eval("frame.marks['estomago.lateral_e'].length"),2)
        self.assertEqual(self.js.eval("frame.marks['estomago.frente_d'].length"),3)
        self.assertEqual(self.js.eval("frame.marks['braco_e.biceps'].length"),3)
        self.assertGreater(self.js.eval("sample['estomago.lateral_e']"),.99)
        self.assertGreater(self.js.eval("sample['estomago.frente_d']"),.99)
        self.assertEqual(self.js.eval("sample['estomago.frente_e']"),0)
        self.assertEqual(self.js.eval("sample['estomago.lateral_d']"),0)
        self.assertTrue(self.js.eval("cameraGeometry.features({landmarks:[p,p]},{},{},1).ambiguous"))

    def test_each_camera_axis_has_a_mark_when_visible(self):
        self.js.eval("""
          const p=Array.from({length:33},(_,i)=>pt(.48+i*.002,.22+i*.002,0));
          function pt(x,y,z){return {x,y,z,visibility:1};}
          Object.assign(p,{0:pt(.5,.16,0),11:pt(.6,.3,0),12:pt(.4,.3,0),23:pt(.6,.7,0),24:pt(.4,.7,0),
                           13:pt(.7,.45,0),14:pt(.3,.45,0),15:pt(.8,.55,-.02),16:pt(.2,.55,-.02)});
          const worldHand=Array.from({length:21},(_,i)=>pt(Math.sin(i*.4),i*.1,Math.cos(i*.9)));
          const handImage=[.8,.2].map(x=>Array.from({length:21},(_,i)=>({...pt(x+i*.001,.55-i*.002,-.02),visibility:0})));
          const facePoints=Array.from({length:478},(_,i)=>({...pt(.5,.16+i*.00001,0),visibility:0}));
          const categories=['mouthSmileLeft','mouthSmileRight','browInnerUp','browOuterUpLeft','browOuterUpRight',
            'browDownLeft','browDownRight','eyeBlinkLeft','eyeBlinkRight','eyeLookInLeft','eyeLookInRight',
            'eyeLookOutLeft','eyeLookOutRight','eyeLookUpLeft','eyeLookUpRight','eyeLookDownLeft','eyeLookDownRight',
            'jawOpen','mouthUpperUpLeft','mouthUpperUpRight'].map(categoryName=>({categoryName,score:.5}));
          const frame=cameraGeometry.features({landmarks:[p],worldLandmarks:[p]},
            {landmarks:handImage,worldLandmarks:[worldHand,worldHand],handedness:[[{score:1}],[{score:1}]]},
            {faceLandmarks:[facePoints],faceBlendshapes:[{categories}],facialTransformationMatrixes:[{data:[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]}]},1);
        """)
        self.assertEqual(self.js.eval("Object.keys(frame.values).length"),33)
        self.assertTrue(self.js.eval("Object.keys(frame.values).every(id=>frame.marks[id]?.length>=2)"))

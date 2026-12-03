import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.calibracao import Calibration
from painel_robertao.expressoes_editaveis import Expressions
from painel_robertao.persistencia import Library,Conflict
from painel_robertao.conexoes import connections

class EditableExpressions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);root=Path(self.temp.name)
        self.cal=Calibration(root/'cal.sqlite3',root/'auth.json');self.library=Library(root/'library.sqlite3')
        self.expressions=Expressions(self.library,self.cal)
    def test_replace_pose_changes_button_and_library_without_new_revision(self):
        old=next(p for p in self.expressions.list() if p['id']=='neutra')
        before=self.library.get(old['movement_id']);count=len(self.library.history(old['movement_id']))
        result=self.expressions.save('neutra',{**old['targets'],'cabeca.mandibula':115},old['checksum'])
        self.assertEqual(result['targets']['cabeca.mandibula'],115)
        after=self.library.get(old['movement_id'])
        self.assertEqual(after['revision'],before['revision']);self.assertEqual(len(self.library.history(old['movement_id'])),count)
        self.assertEqual(after['movement']['keyframes'][1]['targets']['cabeca.mandibula'],115)
        with self.assertRaises(Conflict):self.expressions.save('neutra',old['targets'],old['checksum'])
    def test_invalid_expression_never_replaces_good_pose(self):
        old=next(p for p in self.expressions.list() if p['id']=='neutra')
        for targets in [{'cabeca.mandibula':114},{'cabeca.mandibula':161},{'cabeca.mandibula':True},{'braco_d.biceps':90}]:
            with self.assertRaises(ValueError):self.expressions.save('neutra',targets,old['checksum'])
        self.assertEqual(next(p for p in self.expressions.list() if p['id']=='neutra')['checksum'],old['checksum'])
    def test_calibration_does_not_require_old_safety_angle(self):
        saved=self.cal.save({'cabeca.mandibula':{'min':115,'max':150,'rest':125,'initial':120}},0)
        self.assertEqual(saved['joints']['cabeca.mandibula']['max'],150)
    def test_api_save_and_execute_use_same_pose_and_save_never_actuates(self):
        app=FastAPI()
        from painel_robertao.extras_api import register_extras
        captured={}
        def register(*args):
            result=register_extras(*args);captured.update(result);return result
        with patch('painel_robertao.extras_api.Calibration',return_value=self.cal),patch('painel_robertao.extras_api.register_extras',side_effect=register):
            registrar_painel(app,db_path=self.library.path)
        control=captured['coordinator'].control=Mock(return_value={'head':{}})
        with TestClient(app,client=('127.0.0.1',12345)) as client:
            headers={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            old=next(p for p in client.get('/painel/api/v1/presets').json() if p['id']=='neutra')
            body={'targets':{**old['targets'],'cabeca.mandibula':115},'checksum':old['checksum']}
            self.assertEqual(client.put('/painel/api/v1/presets/neutra',json=body).status_code,403)
            self.assertEqual(client.put('/painel/api/v1/presets/neutra',json=body,headers=headers).status_code,200)
            control.assert_not_called()
            response=client.post('/painel/api/v1/presets/neutra/execute',json={'action':'alvos','targets':{'mandibula':160},'boot':42,'session':1,'speed':180},headers=headers)
            self.assertEqual(response.status_code,200)
            self.assertEqual(control.call_args.kwargs['targets']['mandibula'],115)
            self.assertEqual(control.call_args.kwargs['speed'],180)
            control.reset_mock()
            response=client.post('/painel/api/v1/presets/piscar/execute',json={'action':'alvos','boot':42,'session':1,'speed':90},headers=headers)
            self.assertEqual(response.status_code,200);control.assert_called_once()
            self.assertTrue(control.call_args.kwargs['return_to_current'])
            self.assertEqual(control.call_args.kwargs['speed'],90)
    def test_network_timeout_returns_503_json_without_physical_post(self):
        from urllib.error import URLError
        app=FastAPI()
        with patch('painel_robertao.extras_api.Calibration',return_value=self.cal):
            services=registrar_painel(app,db_path=self.library.path)
        hardware=services['hardware'];hardware.locally_approved=Mock(return_value=True)
        cfg=self.library.path.parent/'test-config.json'
        cfg.write_text(json.dumps({'url':'http://192.168.3.107','token':'unit-test-only'}));hardware.config_path=cfg
        hardware.transport=Mock(side_effect=URLError('private credential must not leak'))
        with TestClient(app,client=('127.0.0.1',12345)) as client:
            headers={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            for route in ['/hardware/head/unified','/presets/neutra/execute']:
                response=client.post('/painel/api/v1'+route,json={'action':'alvos','boot':42,'session':1},headers=headers)
                self.assertEqual(response.status_code,503)
                self.assertIn('Nenhum comando enviado',response.json()['detail'])
                self.assertNotIn('private credential',response.text)
        self.assertFalse(any(len(c.args)>2 for c in hardware.transport.call_args_list))

class ConnectionIndicators(unittest.TestCase):
    def test_only_fresh_head_identity_and_recent_camera_are_green(self):
        observed={'health':{'cameras':{'esquerda':{'conectada':True}}}}
        fresh={r['id']:r for r in connections({'state':'connected','age_s':1},observed)}
        self.assertTrue(fresh['cabeca']['connected']);self.assertTrue(fresh['camera_e']['connected'])
        self.assertFalse(fresh['braco_d']['connected']);self.assertFalse(fresh['estomago']['connected'])
        stale={r['id']:r for r in connections({'state':'connected','age_s':6},observed)}
        self.assertFalse(stale['cabeca']['connected'])


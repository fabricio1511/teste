import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.calibracao import Calibration
from painel_robertao.expressoes import presets,seed_library
from painel_robertao.persistencia import Library
from painel_robertao.hardware import HardwareDiagnostic
from painel_robertao.unificado import Unified,VERSION,SAFETY_VERSION,PWM_OFF_VERSION,HeadCommunicationError
from painel_robertao.catalogo import HEAD_RUNTIME_MAPPING
from urllib.error import URLError

class UnifiedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.cfg=self.root/'config.json';self.cfg.write_text(json.dumps({'url':'http://192.168.3.107','token':'x'*32,'liberar_controle_unificado':True,'liberar_pwm_cabeca':True}))
        self.cal=Calibration(self.root/'cal.sqlite3',self.root/'auth.json')
        self.d={'firmware':VERSION,'mac':'F4:2D:C9:71:87:5C','boot_id':42,'sessao_pwm':0,'ultimo_comando':0,'manutencao':True,'atuadores_habilitados':False,'unificado':{'api':3,'fila_temporaria_api':1,'ativo':False,'posicoes':{},'mapa':HEAD_RUNTIME_MAPPING},'pwm_api':2,'manual_api':5,'mandibula_bloqueada':True}
        def transport(cfg,path,data=None):
            if data:
                self.assertEqual(path,'/api/manual/controle');self.d['ultimo_comando']=data['comando_id']
                if data['acao'] in {'habilitar','retomar'}:self.d.update(atuadores_habilitados=True,manutencao=False,sessao_pwm=self.d['sessao_pwm']+1);self.d['unificado']['ativo']=True
            return json.loads(json.dumps(self.d))
        self.tx=Mock(side_effect=transport);self.hw=HardwareDiagnostic(self.cfg,self.tx);self.control=Unified(self.hw,self.cal)
    def test_arm_contains_seventeen_independent_calibrations(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        writes=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
        self.assertEqual(len(writes),1);self.assertEqual(len([x for x in writes[0] if x.startswith('lo_')]),17)
        self.assertEqual(writes[0]['in_15'],125);self.assertEqual(writes[0]['in_16'],90)
        self.assertTrue(self.hw.snapshot()['can_control_head_unified'])
    def test_multiple_joints_share_session_atomic_frame(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.control.control('alvos',{'olho_d_h':86,'mandibula':120,'pescoco_h':30},boot=42,session=1)
        data=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
        self.assertEqual((data['t_6'],data['t_15'],data['t_16']),(86,120,30))
    def test_invalid_batch_does_not_send_partial_command(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True);self.tx.reset_mock()
        with self.assertRaises(ValueError):self.control.control('alvos',{'olho_d_h':86,'mandibula':181},boot=42,session=1)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_old_firmware_and_stale_session_rejected(self):
        self.d['firmware']='V5.18-PCA13-2026-11-17'
        with self.assertRaises(ValueError):self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.d['firmware']=VERSION
        with self.assertRaises(ValueError):self.control.control('habilitar',boot=41,session=0,confirmed=True)
    def test_uncertain_send_is_not_retried(self):
        original=self.tx.side_effect
        def timeout(cfg,path,data=None):
            if data:raise TimeoutError()
            return original(cfg,path,data)
        self.tx.side_effect=timeout
        with self.assertRaises(ValueError):self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.assertEqual(sum(len(c.args)>2 for c in self.tx.call_args_list),1)
    def test_cancelled_blink_generation_cannot_override_new_pose(self):
        with self.assertRaises(ValueError):self.control.control('alvos',{'olho_d_h':86},boot=42,session=0,expected_generation=99)
        self.tx.assert_not_called()
    def test_general_speed_heartbeat_is_sent_without_new_angle_target(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.control.control('contato',speed=180,boot=42,session=1)
        data=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
        self.assertEqual(data['velocidade'],180);self.assertFalse(any(k.startswith('t_') for k in data))
    def test_resume_requires_pause_but_not_jaw_at_160(self):
        self.d['unificado']['pausado']=True;self.d['unificado']['posicoes']={'mandibula':115}
        self.control.control('retomar',boot=42,session=0,confirmed=True)
        self.assertTrue(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_consultation_timeout_is_sanitized_before_any_command(self):
        self.tx.side_effect=URLError('timed out private-token')
        with self.assertRaises(HeadCommunicationError) as error:
            self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.assertNotIn('private-token',str(error.exception))
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
        self.assertEqual(self.hw.snapshot()['head']['state'],'unavailable')
    def test_contact_reuses_ack_and_avoids_redundant_status_queries(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True);self.tx.reset_mock()
        response=self.control.control('contato',boot=42,session=1)
        # ACK recente da mesma sessao ativa: um pedido so (sem o GET de status antes).
        self.assertEqual([c.args[1] for c in self.tx.call_args_list],['/api/manual/controle'])
        self.assertEqual(response['head']['ultimo_comando'],2)
        # ACK velho (mais de 0,6 s): volta a consultar o status antes de enviar.
        self.control.ultimo_ack=(self.control.ultimo_ack[0]-1,self.control.ultimo_ack[1]);self.tx.reset_mock()
        self.control.control('contato',boot=42,session=1)
        self.assertEqual([c.args[1] for c in self.tx.call_args_list],['/api/servos/status','/api/manual/controle'])
    def test_uncertain_ack_cancels_session_and_cannot_resume_via_contact(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        original=self.tx.side_effect
        def timeout(cfg,path,data=None):
            if data:raise TimeoutError()
            return original(cfg,path,data)
        self.tx.side_effect=timeout;generation=self.control.generation
        with self.assertRaises(HeadCommunicationError):self.control.control('alvos',{'mandibula':120},boot=42,session=1)
        self.assertIsNone(self.control.active_calibration);self.assertGreater(self.control.generation,generation)
        self.tx.side_effect=original;self.tx.reset_mock()
        with self.assertRaises(ValueError):self.control.control('contato',boot=42,session=1)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_incomplete_status_does_not_leak_keyerror_or_actuate(self):
        self.tx.return_value={};self.tx.side_effect=None
        with self.assertRaises(HeadCommunicationError):self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_wrong_physical_mapping_is_rejected_without_post(self):
        self.d['unificado']['mapa']={}
        with self.assertRaises(ValueError):self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_vertical_on_old_firmware_rejected_before_any_post(self):
        with self.assertRaises(ValueError):self.control.control('alvos',{'pescoco_v':90},boot=42,session=1)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_testa_migration_preserves_angles_and_logical_command_id(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        data=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
        self.assertEqual((data['lo_5'],data['hi_5'],data['in_5']),(119,137,137))
        self.control.control('alvos',{'testa_d':125},boot=42,session=1)
        data=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
        self.assertEqual(data['t_5'],125)
    def test_temporary_two_pose_command_sent_once_with_current_return_angles(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.d['unificado']['posicoes']={'palpebra_sup_e':5,'palpebra_sup_d':30}
        self.tx.reset_mock()
        self.control.control('alvos',{'palpebra_sup_e':50,'palpebra_sup_d':0},speed=180,boot=42,session=1,return_to_current=True)
        writes=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
        self.assertEqual(len(writes),1)
        self.assertEqual((writes[0]['t_11'],writes[0]['r_11'],writes[0]['t_13'],writes[0]['r_13']),(50,5,0,30))
        self.tx.reset_mock()
        self.control.control('contato',speed=30,boot=42,session=1)
        body=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
        self.assertEqual(body['velocidade'],30)
        self.assertFalse(any(k.startswith(('t_','r_')) for k in body))
    def test_return_reference_outside_calibration_prevents_entire_command(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        self.d['unificado']['posicoes']={'palpebra_sup_e':181};self.tx.reset_mock()
        with self.assertRaises(ValueError):self.control.control('alvos',{'palpebra_sup_e':50},boot=42,session=1,return_to_current=True)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_zero_and_max_speeds_preserve_general_control_contract(self):
        self.control.control('habilitar',boot=42,session=0,confirmed=True)
        for speed in [0,90,180]:
            self.control.control('alvos',{'palpebra_sup_e':50},speed=speed,boot=42,session=1)
            data=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2][-1]
            self.assertEqual(data['velocidade'],speed)
    def test_heartbeat_cannot_inject_movement_or_return_pose(self):
        with self.assertRaises(ValueError):self.control.control('contato',{'mandibula':125},boot=42,session=1)
        with self.assertRaises(ValueError):self.control.control('contato',boot=42,session=1,return_to_current=True)
        self.tx.assert_not_called()
    def test_temporary_safety_requires_new_firmware_and_sends_no_angles(self):
        settings={'contato':False,'wifi':True,'prazo':True,'ttl_s':30}
        with self.assertRaises(ValueError):self.control.control('seguranca',boot=42,session=0,safety=settings)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
        self.d['firmware']=SAFETY_VERSION;self.d['unificado']['api']=4;self.d['seguranca']={'api':1}
        self.tx.reset_mock();self.control.control('seguranca',boot=42,session=0,safety=settings)
        writes=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
        self.assertEqual(len(writes),1);self.assertEqual(writes[0]['excecao_s'],30);self.assertEqual(writes[0]['seg_contato'],0)
        self.assertFalse(any(k.startswith(('t_','r_','lo_')) for k in writes[0]))
    def test_unbounded_safety_exception_and_limit_override_rejected(self):
        for settings in [{'contato':False,'wifi':False,'prazo':False,'ttl_s':120},
                         {'contato':False,'wifi':False,'prazo':False,'ttl_s':30,'limites':False}]:
            with self.assertRaises(ValueError):self.control.control('seguranca',boot=42,session=0,safety=settings)
        self.tx.assert_not_called()
    def test_cancel_signals_old_firmware_is_not_reported_as_pwm_off(self):
        with self.assertRaisesRegex(ValueError,'V5.25'):
            self.control.control('desabilitar_pwm',boot=42,session=0,confirmed=True)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def prepare_cancel(self,off_channels=16):
        self.d.update(firmware=PWM_OFF_VERSION,atuadores_habilitados=True)
        self.d['unificado'].update(api=5,cancelamento_pwm_api=1,ativo=True,pausado=False)
        original=self.tx.side_effect
        def transport(cfg,path,data=None):
            if data and data['acao']=='desabilitar_pwm':
                self.d.update(atuadores_habilitados=False,canais_off_ultima_conferencia=off_channels,estado_pwm='off_registradores_confirmados')
                self.d['unificado'].update(ativo=False,pausado=False)
            return original(cfg,path,data)
        self.tx.side_effect=transport
    def test_cancel_signals_requires_confirmation_and_no_targets(self):
        self.prepare_cancel()
        for args in [{'confirmed':False},{'confirmed':True,'targets':{'mandibula':125}}]:
            with self.assertRaises(ValueError):self.control.control('desabilitar_pwm',boot=42,session=0,**args)
        self.assertFalse(any(len(c.args)>2 for c in self.tx.call_args_list))
    def test_cancel_signals_single_write_full_off_confirmation_and_clear_calibration(self):
        self.prepare_cancel();self.control.active_calibration=self.cal.read()
        result=self.control.control('desabilitar_pwm',boot=42,session=0,confirmed=True)
        writes=[c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
        self.assertEqual(len(writes),1);self.assertEqual(writes[0]['acao'],'desabilitar_pwm')
        self.assertFalse(any(k.startswith(('t_','r_','lo_','in_')) for k in writes[0]))
        self.assertFalse(result['head']['atuadores_habilitados']);self.assertIsNone(self.control.active_calibration)
    def test_partial_pwm_off_never_returns_success_or_retries(self):
        self.prepare_cancel(off_channels=15)
        with self.assertRaises(HeadCommunicationError):self.control.control('desabilitar_pwm',boot=42,session=0,confirmed=True)
        self.assertEqual(sum(len(c.args)>2 for c in self.tx.call_args_list),1)

class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.cal=Calibration(self.root/'cal.sqlite3',self.root/'auth.json')
        salt=b'unit-test-salt';self.cal.auth_path.write_text(json.dumps({'salt':salt.hex(),'iterations':1000,'hash':hashlib.pbkdf2_hmac('sha256',b'test-password',salt,1000).hex()}))
    def test_password_session_and_rate_limit(self):
        self.assertFalse(self.cal.authorized('fake'));token=self.cal.login('test-password','pc');self.assertTrue(self.cal.authorized(token))
        for _ in range(5):
            with self.assertRaises(ValueError):self.cal.login('bad','blocked-pc')
        with self.assertRaises(ValueError):self.cal.login('test-password','blocked-pc')
    def test_versioning_validation_and_previous_revision_preserved(self):
        row=self.cal.save({'cabeca.olho_d_h':{'rest':86,'initial':86}},0);self.assertEqual(row['revision'],1)
        with self.assertRaises(ValueError):self.cal.save({'cabeca.olho_d_h':{'min':100,'max':50}},1)
        with self.assertRaises(ValueError):self.cal.save({'cabeca.mandibula':{'min':165}},1)
        with self.assertRaises(ValueError):self.cal.save({'cabeca.olho_d_h':{'gpio':99}},1)
        with self.assertRaises(ValueError):self.cal.save({'cabeca.olho_d_h':{'rest':True}},1)
        with self.assertRaises(ValueError):self.cal.save({'cabeca.olho_d_h':{'rest':87}},0)
        self.assertEqual(self.cal.read()['joints']['cabeca.olho_d_h']['rest'],86)
    def test_admin_routes_require_password_and_csrf(self):
        app=FastAPI();registrar_painel(app,db_path=self.root/'panel.sqlite3')
        with TestClient(app) as client:
            self.assertEqual(client.get('/painel/api/v1/calibration').status_code,401)
            self.assertEqual(client.put('/painel/api/v1/calibration',json={'revision':0,'joints':{}}).status_code,403)
    def test_safety_routes_require_login_csrf_local_client_and_confirmation(self):
        from painel_robertao.extras_api import register_extras
        captured={}
        def register(*args):
            result=register_extras(*args);captured.update(result);return result
        app=FastAPI()
        with patch('painel_robertao.extras_api.Calibration',return_value=self.cal),patch('painel_robertao.extras_api.register_extras',side_effect=register):
            registrar_painel(app,db_path=self.root/'panel.sqlite3')
        control=captured['coordinator'].control=Mock(return_value={'head':{}})
        with TestClient(app,client=('127.0.0.1',12345)) as client:
            self.assertEqual(client.get('/painel/api/v1/safety').status_code,401)
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            client.post('/painel/api/v1/calibration/login',json={'password':'test-password'},headers=csrf)
            self.assertEqual(client.get('/painel/api/v1/safety').status_code,200)
            body={'contato':False,'wifi':True,'prazo':True,'ttl_s':30,'boot':42,'session':0,'confirmed':True}
            self.assertEqual(client.post('/painel/api/v1/safety',json=body).status_code,403)
            self.assertEqual(client.post('/painel/api/v1/safety',json={**body,'confirmed':False},headers=csrf).status_code,409)
            self.assertEqual(client.post('/painel/api/v1/safety',json={**body,'limites':False},headers=csrf).status_code,422)
            control.assert_not_called()
            self.assertEqual(client.post('/painel/api/v1/safety',json=body,headers=csrf).status_code,200)
            control.assert_called_once()
    def test_authenticated_save_logout_and_active_hardware_guard(self):
        app=FastAPI()
        with patch('painel_robertao.extras_api.Calibration',return_value=self.cal):
            services=registrar_painel(app,db_path=self.root/'panel.sqlite3')
        services['hardware'].locally_approved=Mock(return_value=False)
        with TestClient(app,client=('127.0.0.1',12345)) as client:
            headers={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            response=client.post('/painel/api/v1/calibration/login',json={'password':'test-password'},headers=headers)
            self.assertEqual(response.status_code,200);self.assertIn('HttpOnly',response.headers['set-cookie'])
            self.assertEqual(client.get('/painel/api/v1/calibration').status_code,200)
            response=client.put('/painel/api/v1/calibration',json={'revision':0,'joints':{'cabeca.olho_d_h':{'rest':86}}},headers=headers)
            self.assertEqual(response.status_code,200);self.assertEqual(response.json()['revision'],1)
            services['hardware'].locally_approved.return_value=True
            services['hardware'].refresh=Mock(return_value={'head':{'atuadores_habilitados':True}})
            self.assertEqual(client.put('/painel/api/v1/calibration',json={'revision':1,'joints':{'cabeca.olho_d_h':{'rest':87}}},headers=headers).status_code,409)
            client.post('/painel/api/v1/calibration/logout',headers=headers)
            self.assertEqual(client.get('/painel/api/v1/calibration').status_code,401)

class HistoricalTests(unittest.TestCase):
    def test_effective_clamps_and_expressions(self):
        rows={p['id']:p for p in presets()}
        self.assertEqual(rows['espantada']['targets']['cabeca.mandibula'],160)
        self.assertEqual(rows['seria']['targets']['cabeca.palpebra_sup_e'],25)
        self.assertEqual(rows['baixo']['original_targets']['cabeca.olho_e_v'],116)
        self.assertEqual(rows['baixo']['targets']['cabeca.olho_e_v'],113)
        self.assertEqual(rows['cima']['targets']['cabeca.palpebra_sup_e'],0)
        self.assertEqual(rows['piscar']['return_after_ms'],0)
    def test_seed_idempotent_and_user_edits_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            lib=Library(Path(d)/'db.sqlite3');seed_library(lib);seed_library(lib)
            self.assertEqual(len(lib.list()),16)
            with lib.connect() as db:db.execute('UPDATE movements SET revision=7 WHERE id=?',('historico-v56-neutra',))
            seed_library(lib)
            with lib.connect() as db:self.assertEqual(db.execute('SELECT revision FROM movements WHERE id=?',('historico-v56-neutra',)).fetchone()[0],7)

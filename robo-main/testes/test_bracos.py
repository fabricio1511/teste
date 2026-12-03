"""Contratos e falhas da bancada esquerda, sem rede ou atuacao real."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.bracos import Arm,ArmError,ArmCommunicationError
from painel_robertao.bracos_spec import AXES,LEFT_FIRMWARE,nominal_pulse
from painel_robertao.api import registrar_painel
from painel_robertao.tronco import TrunkDeviceRejected
from painel_robertao.conexoes import connections
from painel_robertao.calibracao import Calibration

class ArmTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.path=self.root/'left.json';self.cfg=dict(url='http://192.168.3.111',mac='88:57:21:E0:7F:0C',token='unit-test-private-token-'*3,liberar_bancada=True,sinais_pca_confirmados=True);self.path.write_text(json.dumps(self.cfg))
        self.d=dict(firmware=LEFT_FIRMWARE,membro='braco_e',mac=self.cfg['mac'],braco_api=1,boot_id=42,sessao=0,ultimo_comando=0,eixo_ativo=-1,armado=False,ativa=False,pausada=False,falha_pca_travada=False,pca_endereco=64,frequencia_hz=50,oscilador_hz=27000000,pwm_direto=False,pwm_off_confirmados=0,seguranca=dict(api=1,contato=True,wifi=True,prazo=True),eixos=[dict(id=a['id'],nome=a['firmware_name'],canal=a['channel'],min=a['min'],max=a['max'],neutro=a['rest'],limite_min=a['min'],limite_max=a['max'],pulso_min_us=544,pulso_max_us=2400,atual_comandado=-1,destino=-1) for a in AXES['e']])
        def tx(cfg,path,data=None):
            if data:
                self.d['ultimo_comando']=data['comando_id'];action=data['acao'];axis=data['eixo']
                if action=='habilitar':
                    resume=self.d['armado'];self.d.update(armado=True,ativa=True,pausada=False,eixo_ativo=axis,sessao=self.d['sessao']+1)
                    r=self.d['eixos'][axis];v=r['atual_comandado'] if resume else data['inicial'];r.update(limite_min=data['limite_min'],limite_max=data['limite_max'],atual_comandado=v,destino=v)
                if action=='alvos':self.d['eixos'][axis]['destino']=data['t_'+str(axis)]
                if action=='parar':self.d.update(ativa=False,pausada=True)
                if action=='desabilitar_pwm':
                    self.d.update(armado=False,ativa=False,pausada=False,eixo_ativo=-1,pwm_off_confirmados=16)
                    for r in self.d['eixos']:r.update(atual_comandado=-1,destino=-1)
                if action=='seguranca':
                    for k in ['contato','wifi','prazo']:self.d['seguranca'][k]=bool(data['seg_'+k])
            return copy.deepcopy(self.d)
        self.tx=Mock(side_effect=tx);self.arm=Arm('e',self.path,self.tx)
    def writes(self):return [c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
    def cmd(self,action,axis=0,**kw):return self.arm.control(action,axis=axis,boot=42,session=self.d['sessao'],**kw)
    def enable(self,axis=0):return self.cmd('habilitar',axis=axis,speed=0,confirmed=True)
    def test_md_angles_channels_and_signal_domains_are_preserved(self):
        self.assertEqual([(a['channel'],a['min'],a['max'],a['rest']) for a in AXES['e']],[(13,30,180,180),(11,30,180,180),(15,65,180,180),(12,30,180,180),(10,95,180,180),(14,0,180,180),(9,90,170,170),(8,90,180,90)])
        self.assertEqual([nominal_pulse(AXES['e'][6],x) for x in [90,170]],[1472,2296])
        self.assertEqual((AXES['d'][6]['channel'],AXES['d'][7]['channel']),(5,4))
        self.assertEqual((AXES['d'][6]['pulse_min'],AXES['d'][6]['pulse_max']),(1000,2000))
        self.assertEqual([nominal_pulse(AXES['d'][5],x) for x in [0,90,180]],[600,375,150])
        for a in AXES['e']:
            for angle in range(a['min'],a['max']+1):self.assertEqual(nominal_pulse(a,angle),544+angle*1856//180)
    def test_read_connect_and_token_are_not_motion_or_exposed(self):
        self.arm.snapshot();r=self.arm.refresh();self.assertTrue(r['can_control']);self.assertEqual(self.writes(),[])
        self.assertNotIn(self.cfg['token'],json.dumps(r))
    def test_each_axis_full_endpoints_only_one_pwm_session(self):
        for a in AXES['e']:
            i=a['id'];self.enable(i)
            self.assertEqual(sum(r['atual_comandado']>=0 for r in self.d['eixos']),1)
            for angle in [a['min'],a['max']]:self.cmd('alvo',axis=i,angle=angle,speed=180)
            self.assertEqual(self.writes()[-1]['t_'+str(i)],a['max'])
            count=len(self.writes())
            with self.assertRaises(ArmError):self.enable((i+1)%8)
            self.assertEqual(len(self.writes()),count)
            self.cmd('desabilitar_pwm',axis=i,confirmed=True)
    def test_wrong_member_pulse_map_or_second_active_axis_blocks_every_post(self):
        original=copy.deepcopy(self.d)
        for mutate in [lambda d:d.update(ativa=True),lambda d:d.update(membro='braco_d'),lambda d:d.update(oscilador_hz=25000000),lambda d:d['eixos'][6].update(canal=18),lambda d:d['eixos'][0].update(pulso_min_us=1000)]:
            mutate(self.d)
            with self.assertRaises(ValueError):self.enable()
            self.d.clear();self.d.update(copy.deepcopy(original))
        self.assertEqual(self.writes(),[])
        self.enable();self.d['eixos'][1].update(atual_comandado=180,destino=180);count=len(self.writes())
        with self.assertRaises(ValueError):self.cmd('alvo',angle=179)
        self.assertEqual(count,len(self.writes()))
    def test_bad_angle_speed_axis_and_boot_never_reach_device(self):
        for changes in [dict(angle=181),dict(angle=True),dict(speed=181),dict(axis=8)]:
            with self.assertRaises(ArmError):self.cmd('alvo',**changes)
        self.assertEqual(self.writes(),[])
        with self.assertRaises(ArmError):self.arm.control('habilitar',boot=1,session=0,confirmed=True)
        self.assertEqual(self.writes(),[])
    def test_lost_ack_is_not_retried_and_contact_cannot_adopt_session(self):
        self.enable(6);old=self.tx.side_effect
        def tx(c,p,data=None):
            if data:raise TimeoutError(self.cfg['token'])
            return old(c,p,data)
        self.tx.side_effect=tx;count=len(self.writes())
        with self.assertRaises(ArmCommunicationError) as e:self.cmd('alvo',axis=6,angle=169)
        self.assertNotIn(self.cfg['token'],str(e.exception));self.assertEqual(len(self.writes()),count+1)
        self.tx.side_effect=old
        with self.assertRaises(ArmError):self.cmd('contato',axis=6)
        self.assertEqual(len(self.writes()),count+1)
    def test_partial_off_and_pca_rejection_are_not_false_success(self):
        self.enable();old=self.tx.side_effect
        def tx(c,p,data=None):
            r=old(c,p,data)
            if data and data['acao']=='desabilitar_pwm':r['pwm_off_confirmados']=15
            return r
        self.tx.side_effect=tx
        with self.assertRaises(ArmCommunicationError):self.cmd('desabilitar_pwm',confirmed=True)
        self.tx.side_effect=old
        def reject(c,p,data=None):
            if data:self.d['falha_pca_travada']=True;raise TrunkDeviceRejected('Falha PCA confirmada pelo dispositivo')
            return old(c,p,data)
        self.tx.side_effect=reject
        with self.assertRaisesRegex(ArmError,'Falha PCA'):self.enable()
        self.assertEqual(self.arm.snapshot()['arm']['state'],'connected');self.assertFalse(self.arm.snapshot()['can_control'])
    def test_time_flags_change_without_arming_and_right_is_blocked(self):
        self.cmd('seguranca',confirmed=True,safety=dict(contato=False,wifi=False,prazo=False))
        self.assertFalse(self.d['armado']);self.assertNotIn('t_0',self.writes()[-1])
        right=Arm('d',self.path,self.tx);count=len(self.writes())
        with self.assertRaises(ArmError):right.control('habilitar',confirmed=True)
        self.assertEqual(len(self.writes()),count)
    def test_calibration_and_resume_preserve_hard_fence_and_current_position(self):
        self.arm.calibration=Calibration(self.root/'cal.sqlite3',self.root/'auth.json')
        self.arm.calibration.save({'braco_e.biceps':dict(min=100,max=170,initial=160)},0)
        self.enable(6);self.assertEqual(self.d['eixos'][6]['atual_comandado'],160)
        self.cmd('parar',axis=6);self.enable(6)
        self.assertEqual(self.d['eixos'][6]['atual_comandado'],160)
        count=len(self.writes())
        with self.assertRaises(ArmError):self.cmd('alvo',axis=6,angle=90)
        self.assertEqual(count,len(self.writes()))
        with self.assertRaises(ValueError):self.arm.calibration.save({'braco_e.biceps':{'min':79}},1)
    def test_routes_strict_no_amplitude_csrf_and_local_access(self):
        app=FastAPI();services=registrar_painel(app,db_path=self.root/'panel.sqlite3');arm=services['arms']['e'];arm.path=self.path;arm.tx=self.tx
        services['arms']['d'].path=self.root/'missing-right.json'
        with TestClient(app,client=('127.0.0.1',1234)) as client:
            url='/painel/api/v1/arms/e/control';body=dict(action='habilitar',axis=6,boot=42,session=0,confirmed=True,speed=0)
            self.assertEqual(client.post(url,json=body).status_code,403)
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            self.assertEqual(client.post(url,json={**body,'amplitude':2},headers=csrf).status_code,422)
            self.assertEqual(client.post(url,json={**body,'angle':True},headers=csrf).status_code,422)
            self.assertEqual(client.post(url,json=body,headers=csrf).status_code,200)
            self.assertEqual(client.post('/painel/api/v1/arms/d/control',json=body,headers=csrf).status_code,409)
    def test_connection_indicator_requires_recent_contract(self):
        h=self.arm.refresh()['arm'];rows=connections({}, {},None,{'e':h});self.assertTrue(next(x for x in rows if x['id']=='braco_e')['connected'])
        h['age_s']=6;self.assertFalse(next(x for x in connections({}, {},None,{'e':h}) if x['id']=='braco_e')['connected'])
    def test_global_policy_includes_left_without_disabling_angular_fences(self):
        from test_tempos_globais import GlobalTimers
        f=GlobalTimers();f.setUp();self.addCleanup(f.doCleanups)
        f.policy.register_member('braco_e',self.arm)
        r=f.policy.save(False,False,0)
        self.assertTrue(r['members']['braco_e']['confirmed'])
        self.assertEqual(r['members']['braco_d']['state'],'not_integrated')
        self.assertEqual(self.writes()[-1]['acao'],'seguranca');self.assertFalse(self.d['armado'])
        self.enable(6);count=len(self.writes())
        with self.assertRaises(ArmError):self.cmd('alvo',axis=6,angle=89)
        self.assertEqual(count,len(self.writes()))
    def test_arm_calibration_guard_does_not_depend_on_head_connection(self):
        app=FastAPI();services=registrar_painel(app,db_path=self.root/'panel.sqlite3');arm=services['arms']['e'];arm.path=self.path;arm.tx=self.tx
        services['hardware'].refresh=Mock(side_effect=AssertionError('Head must not be queried'))
        cal=arm.calibration;cal.sessions['testing']=10**15
        with TestClient(app,client=('127.0.0.1',1000)) as client:
            client.cookies.set('robertao_calibracao','testing')
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            body={'revision':0,'joints':{'braco_e.biceps':{'initial':169}}}
            self.assertEqual(client.put('/painel/api/v1/calibration',headers=csrf,json=body).status_code,200)
            self.assertEqual(self.writes(),[])
            self.enable(6)
            self.assertEqual(client.put('/painel/api/v1/calibration',headers=csrf,json={**body,'revision':1}).status_code,409)

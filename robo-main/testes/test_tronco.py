import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.error import URLError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.tronco import Trunk,TrunkCommunicationError
from painel_robertao.tronco_spec import AXES,FIRMWARE
from painel_robertao.api import registrar_painel

class TrunkTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'trunk.json';self.cfg={'url':'http://192.168.3.108','mac':'AA:BB:CC:DD:EE:12','token':'test-private-token-'*3,'liberar_bancada':True,'oe_gpio27_confirmado':True};self.save_cfg()
        self.d={'firmware':FIRMWARE,'mac':self.cfg['mac'],'bancada_api':1,'somente_bancada':True,'boot_id':42,'sessao':0,'ultimo_comando':0,'eixo_ativo':-1,'armado':False,'ativa':False,'pausada':False,'pwm_off_confirmados':0,
            'eixos':[dict(id=a['id'],nome=a['firmware_name'],canal=a['channel'],min=a['min'],max=a['max'],neutro=a['rest'],teste_min=a['test_min'],teste_max=a['test_max'],atual_comandado=-1,destino=-1) for a in AXES]}
        def tx(cfg,path,data=None):
            if data:
                self.assertEqual(path,'/api/manual/controle');self.d['ultimo_comando']=data['comando_id'];action=data['acao'];i=data['eixo']
                if action=='habilitar':
                    self.d.update(armado=True,ativa=True,pausada=False,eixo_ativo=i,sessao=self.d['sessao']+1)
                    self.d['eixos'][i].update(atual_comandado=AXES[i]['rest'],destino=AXES[i]['rest'])
                if action=='alvos':self.d['eixos'][i]['destino']=data['t_'+str(i)]
                if action=='parar':self.d.update(ativa=False,pausada=True)
                if action=='desabilitar_pwm':
                    self.d.update(armado=False,ativa=False,pausada=False,eixo_ativo=-1,pwm_off_confirmados=16)
                    for row in self.d['eixos']:row.update(atual_comandado=-1,destino=-1)
            return copy.deepcopy(self.d)
        self.tx=Mock(side_effect=tx);self.trunk=Trunk(self.path,self.tx)
    def save_cfg(self):self.path.write_text(json.dumps(self.cfg))
    def writes(self):return [c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
    def enable(self,axis=0):return self.trunk.control('habilitar',axis=axis,boot=42,session=self.d['sessao'],confirmed=True)
    def test_six_calibrations_and_clipped_two_degree_windows(self):
        self.assertEqual([(a['channel'],a['min'],a['max'],a['rest']) for a in AXES],[(0,120,180,180),(1,120,180,180),(2,90,180,180),(3,90,180,180),(4,105,150,129),(5,0,180,95)])
        self.assertEqual([(a['test_min'],a['test_max']) for a in AXES],[(178,180)]*4+[(127,131),(93,97)])
    def test_read_and_connect_never_enable_or_send_angle_or_reveal_token(self):
        self.assertFalse(self.trunk.snapshot()['can_control']);self.trunk.refresh()
        self.assertTrue(self.trunk.snapshot()['can_control']);self.assertEqual(self.writes(),[])
        self.assertNotIn(self.cfg['token'],json.dumps(self.trunk.snapshot()))
    def test_each_axis_accepts_only_its_small_window(self):
        for a in AXES:
            i=a['id'];self.enable(i)
            for angle in [a['test_min'],a['test_max']]:self.trunk.control('alvo',axis=i,angle=angle,boot=42,session=self.d['sessao'])
            count=len(self.writes())
            for angle in [a['test_min']-1,a['test_max']+1,True,1.5]:
                with self.assertRaises(ValueError):self.trunk.control('alvo',axis=i,angle=angle,boot=42,session=self.d['sessao'])
            self.assertEqual(len(self.writes()),count)
            self.trunk.control('desabilitar_pwm',axis=i,boot=42,session=self.d['sessao'],confirmed=True)
    def test_first_release_contains_no_global_neutral_or_angle_targets(self):
        self.enable(4);b=self.writes()[0]
        self.assertEqual((b['eixo'],b['acao']),(4,'habilitar'));self.assertNotIn('angulo',b);self.assertNotIn('cmd',b)
        self.assertEqual(self.d['eixos'][0]['atual_comandado'],-1)
    def test_cannot_switch_axis_or_claim_another_backend_session(self):
        self.enable(0);count=len(self.writes())
        with self.assertRaises(ValueError):self.enable(1)
        with self.assertRaises(ValueError):self.trunk.control('alvo',axis=1,angle=179,boot=42,session=1)
        other=Trunk(self.path,self.tx)
        with self.assertRaises(ValueError):other.control('contato',boot=42,session=1)
        self.assertEqual(count,len(self.writes()))
    def test_wrong_identity_or_calibration_prevents_any_post(self):
        for change in ['mac','firmware','map']:
            d=copy.deepcopy(self.d)
            if change=='map':self.d['eixos'][4]['max']=151
            else:self.d[change]='wrong'
            with self.assertRaises(ValueError):self.enable()
            self.d=d
        self.assertEqual(self.writes(),[])
    def test_safety_gate_and_oe_confirmation_are_required(self):
        for key in ['liberar_bancada','oe_gpio27_confirmado']:
            self.cfg[key]=False;self.save_cfg()
            with self.assertRaises(ValueError):self.enable()
            self.cfg[key]=True
        self.assertEqual(self.writes(),[])
    def test_public_urls_head_camera_or_browser_url_injection_not_used(self):
        for url in ['http://8.8.8.8','http://192.168.3.107','http://192.168.3.21','http://localhost','http://192.168.3.108/path','http://192.168.3.108:9999']:
            self.cfg['url']=url;self.save_cfg()
            with self.assertRaises(ValueError):self.enable()
        self.tx.assert_not_called()
    def test_speed_zero_max_head_speed_and_unbounded_duration_rejected(self):
        for kw in [{'speed':0},{'speed':180},{'duration':300},{'axis':True}]:
            with self.assertRaises(ValueError):self.trunk.control('habilitar',boot=42,session=0,confirmed=True,**kw)
        self.tx.assert_not_called()
    def test_stale_boot_session_and_missing_conference_never_actuate(self):
        for boot,session,confirm in [(41,0,True),(42,1,True),(True,0,True),(42,0,False)]:
            with self.assertRaises(ValueError):self.trunk.control('habilitar',boot=boot,session=session,confirmed=confirm)
        self.assertEqual(self.writes(),[])
    def test_lost_ack_is_not_retried_and_contact_cannot_reattach(self):
        self.enable();original=self.tx.side_effect
        def fail(cfg,path,data=None):
            if data:raise URLError('private:'+self.cfg['token'])
            return original(cfg,path,data)
        self.tx.side_effect=fail;count=len(self.writes())
        with self.assertRaises(TrunkCommunicationError) as error:self.trunk.control('alvo',angle=179,boot=42,session=1)
        self.assertEqual(len(self.writes()),count+1);self.assertNotIn(self.cfg['token'],str(error.exception))
        self.tx.side_effect=original
        with self.assertRaises(ValueError):self.trunk.control('contato',boot=42,session=1)
        self.assertEqual(len(self.writes()),count+1)
    def test_heartbeat_contains_no_angle_and_does_not_enable(self):
        self.enable();self.trunk.control('contato',speed=5,boot=42,session=1)
        self.assertNotIn('angulo',self.writes()[-1]);self.assertEqual(self.writes()[-1]['acao'],'contato')
        with self.assertRaises(ValueError):self.trunk.control('contato',angle=179,boot=42,session=1)
    def test_pwm_off_needs_all_sixteen_registers_confirmed(self):
        self.enable();old=self.tx.side_effect
        def partial(cfg,path,data=None):
            result=old(cfg,path,data)
            if data and data['acao']=='desabilitar_pwm':result['pwm_off_confirmados']=15
            return result
        self.tx.side_effect=partial
        with self.assertRaises(TrunkCommunicationError):self.trunk.control('desabilitar_pwm',boot=42,session=1,confirmed=True)
    def test_two_active_axes_or_bad_commanded_angle_prevent_target_post(self):
        self.enable(0);count=len(self.writes())
        self.d['eixos'][1].update(atual_comandado=180,destino=180)
        with self.assertRaises(ValueError):self.trunk.control('alvo',angle=179,boot=42,session=1)
        self.d['eixos'][1].update(atual_comandado=-1,destino=-1)
        self.d['eixos'][0]['atual_comandado']=177
        with self.assertRaises(ValueError):self.trunk.control('alvo',angle=179,boot=42,session=1)
        self.assertEqual(count,len(self.writes()))
    def test_routes_keep_csrf_local_client_and_strict_schema(self):
        app=FastAPI();services=registrar_painel(app,db_path=Path(self.tmp.name)/'db.sqlite3');services['trunk'].path=self.path;services['trunk'].tx=self.tx
        with TestClient(app,client=('127.0.0.1',1234)) as client:
            body={'action':'habilitar','boot':42,'session':0,'confirmed':True}
            self.assertEqual(client.post('/painel/api/v1/trunk/control',json=body).status_code,403)
            header={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            self.assertEqual(client.post('/painel/api/v1/trunk/control',json={**body,'url':'http://example.com'},headers=header).status_code,422)
            self.assertEqual(client.post('/painel/api/v1/trunk/control',json={**body,'speed':180},headers=header).status_code,409)
            self.assertEqual(self.writes(),[])
            self.assertEqual(client.post('/painel/api/v1/trunk/control',json=body,headers=header).status_code,200)

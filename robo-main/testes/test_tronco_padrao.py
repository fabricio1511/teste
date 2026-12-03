"""Modo padrao integrado: somente simulacoes, nenhum acesso ao dispositivo."""
import copy,json,sqlite3,unittest
from contextlib import closing
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
import test_tronco as fixture
import test_tronco_navegador as browser
from painel_robertao.tronco_normal import NORMAL_FIRMWARE
from painel_robertao.tronco_spec import AXES
from painel_robertao.calibracao import Calibration
from painel_robertao.api import registrar_painel

class StandardTrunk(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.trunk;self.d=self.f.d
        self.d.update(firmware=NORMAL_FIRMWARE,bancada_api=3,modo_padrao=True,somente_bancada=False,
                      seguranca=dict(api=1,contato=True,wifi=True,prazo=True))
        for a,r in zip(AXES,self.d['eixos']):r.update(teste_min=a['min'],teste_max=a['max'])
        def tx(cfg,path,data=None):
            if data:
                action=data['acao'];self.d['ultimo_comando']=data['comando_id']
                if action=='habilitar':
                    resume=self.d['armado'];self.d.update(armado=True,ativa=True,pausada=False,sessao=self.d['sessao']+1)
                    for i,r in enumerate(self.d['eixos']):
                        v=r['atual_comandado'] if resume else data['in_'+str(i)]
                        r.update(teste_min=data['lo_'+str(i)],teste_max=data['hi_'+str(i)],atual_comandado=v,destino=v)
                if action=='alvos':
                    for i,r in enumerate(self.d['eixos']):
                        if 't_'+str(i) in data:r['destino']=data['t_'+str(i)]
                if action=='seguranca':
                    for k in ['contato','wifi','prazo']:self.d['seguranca'][k]=bool(data['seg_'+k])
                if action=='parar':self.d.update(ativa=False,pausada=True)
                if action=='desabilitar_pwm':self.d.update(armado=False,ativa=False,pausada=False,pwm_off_confirmados=16)
            return copy.deepcopy(self.d)
        self.c.tx=self.f.tx=Mock(side_effect=tx);self.c.refresh()
    def cmd(self,action,**kw):return self.c.control(action,boot=42,session=self.d['sessao'],**kw)
    def enable(self):return self.cmd('habilitar',speed=180,duration=300,confirmed=True)
    def test_contact_reuses_recent_ack_one_request(self):
        # Um pedido por contato (sem GET antes) com ACK recente da mesma sessao; ACK velho volta a consultar.
        self.enable();self.c.tx.reset_mock()
        self.cmd('contato',speed=180,duration=300)
        self.assertEqual([c.args[1] for c in self.c.tx.call_args_list],['/api/manual/controle'])
        self.c.tx.reset_mock();self.cmd('alvos',targets={'5':100},speed=180,duration=300)
        self.assertEqual([c.args[1] for c in self.c.tx.call_args_list],['/api/manual/controle'])
        self.c.ultimo_ack=(self.c.ultimo_ack[0]-1,self.c.ultimo_ack[1]);self.c.tx.reset_mock()
        self.cmd('contato',speed=180,duration=300)
        self.assertEqual([c.args[1] for c in self.c.tx.call_args_list],['/api/servos/status','/api/manual/controle'])
        # Pausa/desligar sempre consultam antes e limpam o reaproveitamento.
        self.c.tx.reset_mock();self.cmd('parar',speed=180,duration=300)
        self.assertEqual(self.c.tx.call_args_list[0].args[1],'/api/servos/status');self.assertIsNone(self.c.ultimo_ack)
    def test_enable_all_six_then_atomic_full_range_batch(self):
        result=self.enable();self.assertTrue(result['standard_mode']);self.assertEqual(result['speed_max'],180)
        for extreme in ['min','max']:
            targets={str(a['id']):a[extreme] for a in AXES}
            self.cmd('alvos',targets=targets,speed=180)
            sent=self.f.writes()[-1];self.assertEqual({k:v for k,v in sent.items() if k.startswith('t_')},{'t_'+k:v for k,v in targets.items()})
        self.assertEqual(len([k for k in self.f.writes()[0] if k.startswith('in_')]),6)
    def test_bad_batch_and_foreign_session_never_post(self):
        self.enable();count=len(self.f.writes())
        for targets in [{'0':119},{'4':151},{'5':181},{'0':True},{'6':90}]:
            with self.assertRaises(ValueError):self.cmd('alvos',targets=targets)
        self.c.owned=None
        with self.assertRaises(ValueError):self.cmd('contato')
        self.assertEqual(len(self.f.writes()),count)
    def test_timing_override_neither_enables_nor_resumes_and_restore_is_explicit(self):
        flags=dict(contato=False,wifi=False,prazo=False)
        result=self.cmd('seguranca',safety=flags,confirmed=True)
        self.assertFalse(result['trunk']['armado']);self.assertEqual(self.c.owned,None)
        self.enable();self.cmd('parar');self.cmd('seguranca',safety=flags,confirmed=True)
        self.assertFalse(self.d['ativa'])
        self.cmd('seguranca',safety=dict.fromkeys(flags,True),confirmed=True)
        self.assertTrue(all(self.d['seguranca'][k] for k in flags))
        for b in self.f.writes():
            if b['acao']=='seguranca':self.assertFalse(any(k.startswith('t_') or k.startswith('in_') for k in b))
    def test_lost_ack_is_never_retried_or_reattached_by_contact(self):
        self.enable();old=self.c.tx.side_effect
        def tx(cfg,path,data=None):
            if data:raise TimeoutError()
            return old(cfg,path,data)
        self.c.tx.side_effect=tx;count=len(self.f.writes())
        with self.assertRaises(ValueError):self.cmd('alvos',targets={'0':120})
        self.assertEqual(len(self.f.writes()),count+1)
        self.c.tx.side_effect=old;self.c.refresh()
        with self.assertRaises(ValueError):self.cmd('contato')
    def test_saved_calibration_is_applied_only_on_explicit_enable(self):
        self.c.calibration=Calibration(self.f.path.with_name('cal.sqlite3'),self.f.path.with_name('auth.json'))
        self.c.calibration.save({'estomago.rotacao':dict(min=20,max=170,rest=96,initial=100)},0)
        self.assertEqual(self.f.writes(),[]);self.enable()
        self.assertEqual(self.d['eixos'][5]['atual_comandado'],100)
        with self.assertRaises(ValueError):self.cmd('alvos',targets={'5':0})
        self.cmd('alvos',targets={'5':170})
    def test_sqlite_old_revision_gains_new_trunk_axes_without_losing_jaw_initial(self):
        cal=Calibration(self.f.path.with_name('cal.sqlite3'),self.f.path.with_name('auth.json'))
        cal.read()
        with closing(sqlite3.connect(cal.path)) as db,db:
            db.execute('INSERT INTO calibration_revisions(revision,data) VALUES(1,?)',(json.dumps({'cabeca.mandibula':dict(min=115,max=160,rest=125,initial=115),'estomago.frente_d':dict(min=None,max=None,rest=None,initial=None)}),))
        values=cal.read()['joints'];self.assertEqual(values['cabeca.mandibula']['initial'],115)
        for a in AXES:self.assertEqual(values[a['joint']]['rest'],a['rest'])
        with self.assertRaises(ValueError):cal.save({'estomago.lateral_d':{'min':119}},1)
    def test_admin_route_requires_password_cookie_csrf_and_strict_booleans(self):
        app=FastAPI();services=registrar_painel(app,db_path=self.f.path.with_name('library.sqlite3'))
        c=services['trunk'];c.path=self.f.path;c.tx=self.c.tx;c.refresh()
        with TestClient(app,client=('127.0.0.1',1000)) as client:
            headers={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            body=dict(contato=False,wifi=False,prazo=False,boot=42,session=0,confirmed=True)
            url='/painel/api/v1/safety/trunk'
            self.assertEqual(client.post(url,json=body,headers=headers).status_code,401)
            cal=c.calibration;cal.sessions['test-session']=10**15
            client.cookies.set('robertao_calibracao','test-session')
            self.assertEqual(client.post(url,json=body).status_code,403)
            self.assertEqual(client.post(url,json={**body,'contato':0},headers=headers).status_code,422)
            self.assertEqual(client.post(url,json={**body,'confirmed':False},headers=headers).status_code,409)
            self.assertEqual(client.post(url,json=body,headers=headers).status_code,200)
            self.assertFalse(self.d['armado'])
            # Trunk-only calibration works with the head offline, but requires trunk signals off.
            revision=cal.read()['revision']
            self.assertEqual(client.put('/painel/api/v1/calibration',headers=headers,json={'revision':revision,'joints':{'estomago.rotacao':{'initial':96}}}).status_code,200)
            self.enable()
            self.assertEqual(client.put('/painel/api/v1/calibration',headers=headers,json={'revision':revision+1,'joints':{'estomago.rotacao':{'initial':97}}}).status_code,409)

@unittest.skipIf(browser.fixture.MiniRacer is None,'V8 indisponivel')
class StandardBrowser(unittest.TestCase):
    def setUp(self):
        self.f=browser.TrunkBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
        self.js.eval('''tr.standard_mode=true;tr.speed_max=180;tr.trunk.seguranca={api:1,contato:true,wifi:true,prazo:true};
        for(const a of tr.axes){a.test_min=a.min;a.test_max=a.max;}
        const benchApi=api;api=async(path,options={})=>{
          if(path==='/trunk/control'&&options.body){const b=JSON.parse(options.body);sentTrunk.push(b);
            if(b.action==='habilitar'){tr.trunk.ativa=true;tr.trunk.armado=true;tr.trunk.sessao++;for(const a of tr.axes)tr.trunk.eixos[a.id].atual_comandado=a.rest;}
            return JSON.parse(JSON.stringify(tr));
          }return benchApi(path,options);
        };paintTrunk(JSON.parse(JSON.stringify(tr)));''')
    def test_all_six_sliders_queue_atomic_batch_with_own_speed(self):
        self.f.enable(0)
        self.assertTrue(self.js.eval('trunkLive()'))
        self.assertEqual(self.js.eval('nodes["trunk-speed"].max'),180)
        self.assertTrue(self.js.eval('document.querySelectorAll("[data-physical-joint]").filter(n=>n.dataset.physicalJoint.startsWith("estomago.")).every(n=>!n.disabled)'))
        self.js.eval('queueTrunk("estomago.lateral_d",120);queueTrunk("estomago.rotacao",0);nodes["trunk-speed"].value="160";')
        self.f.run_async('trunkPump()')
        self.assertEqual(self.js.eval('JSON.stringify(sentTrunk.at(-1).targets)'),'{"0":120,"5":0}')
        self.assertEqual(self.js.eval('sentTrunk.at(-1).speed'),160)
        self.assertTrue(self.js.eval('sentTrunk[0].amplitude===undefined'))
        self.assertEqual(self.js.eval('sent.length'),0)
    def test_virtual_preview_and_connection_never_actuate(self):
        self.js.eval('nodes.device.value="estomago";renderJoints();')
        self.assertEqual(self.js.eval('sentTrunk.length'),0)
        self.assertTrue(self.js.eval('document.querySelectorAll("[data-physical-joint]").some(n=>n.dataset.physicalJoint==="estomago.rotacao"&&n.min===0&&n.max===180)'))

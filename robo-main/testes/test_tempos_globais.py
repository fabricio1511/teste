"""Politica geral: confirmacao individual, falha parcial e nenhum auto-armamento."""
import unittest
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import test_tronco_padrao as trunk_fixture
import test_unificado_calibracao as head_fixture
import test_tronco_navegador as browser
from painel_robertao.tempos import TimingPolicy
from painel_robertao.unificado import GLOBAL_VERSION,PWM_OFF_VERSION
from painel_robertao.tronco_normal import DIRECT_FIRMWARE
from painel_robertao.api import registrar_painel

class GlobalTimers(unittest.TestCase):
    def setUp(self):
        self.tf=trunk_fixture.StandardTrunk();self.tf.setUp();self.addCleanup(self.tf.doCleanups)
        self.hf=head_fixture.UnifiedTests();self.hf.setUp();self.addCleanup(self.hf.doCleanups)
        self.h=self.hf.d;self.h.update(firmware=GLOBAL_VERSION,seguranca=dict(api=2,contato=True,wifi=True,prazo=True,sem_prazo=False))
        self.h['unificado']['api']=6;original=self.hf.tx.side_effect
        def tx(cfg,path,data=None):
            if data and data['acao']=='seguranca':
                self.h['seguranca'].update({k:bool(data['seg_'+k]) for k in ['contato','wifi','prazo']})
                self.h['seguranca']['sem_prazo']=data['excecao_s']==4294967295
            return original(cfg,path,data)
        self.hf.tx.side_effect=tx
        self.policy=TimingPolicy(self.hf.root/'timers.sqlite3',self.hf.hw,self.hf.control,{'device':self.tf.c})
    def head_writes(self):return [c.args[2] for c in self.hf.tx.call_args_list if len(c.args)>2]
    def test_default_policy_reads_do_not_write_to_any_board(self):
        self.policy.snapshot();self.policy.ensure('cabeca');self.policy.ensure('tronco')
        self.assertEqual(self.head_writes(),[]);self.assertEqual(self.tf.f.writes(),[])
    def test_connection_and_pwm_limits_are_independent_and_global(self):
        for revision,(connection,pwm) in enumerate([(False,True),(True,False),(False,False),(True,True)]):
            r=self.policy.save(connection,pwm,revision)
            for member in ['cabeca','tronco']:
                self.assertTrue(r['members'][member]['confirmed'])
                s=r['members'][member]['timers'];self.assertEqual((s['contato'],s['wifi'],s['prazo']),(connection,connection,pwm))
            self.assertFalse(self.h['atuadores_habilitados']);self.assertFalse(self.tf.d['armado'])
        for sent in self.head_writes()+self.tf.f.writes():
            self.assertEqual(sent['acao'],'seguranca');self.assertFalse(any(k.startswith(('t_','in_','lo_')) for k in sent))
    def test_old_head_with_temporary_exception_never_counts_as_indefinite_confirmation(self):
        self.h['firmware']=PWM_OFF_VERSION;self.h['unificado']['api']=5
        self.h['seguranca'].update(api=1,contato=False,wifi=False,prazo=False,sem_prazo=False)
        r=self.policy.save(False,False,0)
        self.assertFalse(r['members']['cabeca']['confirmed']);self.assertIn('V5.26',r['application']['cabeca'])
        self.assertTrue(r['members']['tronco']['confirmed']);self.assertEqual(self.head_writes(),[])
    def test_boot_resets_flags_and_policy_is_reapplied_only_on_explicit_release(self):
        self.policy.save(False,False,0);before=len(self.head_writes())
        self.h['seguranca'].update(contato=True,wifi=True,prazo=True,sem_prazo=False);self.h['boot_id']=99
        self.hf.hw.refresh();self.policy.snapshot();self.assertEqual(len(self.head_writes()),before)
        self.policy.ensure('cabeca');self.assertEqual(self.head_writes()[-1]['boot_id'],99)
        self.assertFalse(self.h['atuadores_habilitados'])
    def test_lost_reply_is_not_retried_and_does_not_mark_everyone_confirmed(self):
        old=self.hf.tx.side_effect
        def tx(cfg,path,data=None):
            if data:raise TimeoutError()
            return old(cfg,path,data)
        self.hf.tx.side_effect=tx;r=self.policy.save(False,False,0)
        self.assertEqual(len(self.head_writes()),1);self.assertFalse(r['members']['cabeca']['confirmed'])
        self.assertTrue(r['members']['tronco']['confirmed'])
    def test_preference_is_persistent_and_conflicting_revision_rejected(self):
        self.policy.save(False,True,0)
        other=TimingPolicy(self.policy.path,self.hf.hw,self.hf.control,{'device':self.tf.c})
        self.assertFalse(other.read()['connection_timeout'])
        with self.assertRaises(ValueError):self.policy.save(True,True,0)
    def test_zero_speed_requires_new_trunk_and_preserves_full_limits(self):
        c=self.tf.c
        with self.assertRaisesRegex(ValueError,'V6.5'):c.control('habilitar',speed=0,boot=42,session=0,confirmed=True)
        self.assertEqual(self.tf.f.writes(),[])
        self.tf.d.update(firmware=DIRECT_FIRMWARE,bancada_api=4);c.refresh()
        c.control('habilitar',speed=0,boot=42,session=0,confirmed=True)
        c.control('alvos',speed=0,boot=42,session=1,targets={'0':120,'5':0})
        self.assertEqual(self.tf.f.writes()[-1]['velocidade'],0)
        self.assertEqual(c.snapshot()['speed_min'],0)
    def test_global_routes_require_cookie_csrf_confirmation_and_strict_schema(self):
        captured={}
        from painel_robertao.extras_api import register_extras
        def wrap(*args):
            r=register_extras(*args);captured.update(r);return r
        app=FastAPI()
        with patch('painel_robertao.extras_api.register_extras',side_effect=wrap):registrar_painel(app,db_path=self.hf.root/'app.sqlite3')
        policy=captured['timing'];policy.ensure=Mock()
        with TestClient(app,client=('127.0.0.1',1000)) as client:
            body=dict(connection_timeout=False,pwm_timeout=False,revision=0,confirmed=True);url='/painel/api/v1/safety/global'
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            self.assertEqual(client.get(url).status_code,401)
            self.assertEqual(client.post(url,json=body,headers=csrf).status_code,401)
            captured['calibration'].sessions['testing']=10**15;client.cookies.set('robertao_calibracao','testing')
            self.assertEqual(client.post(url,json=body).status_code,403)
            self.assertEqual(client.post(url,json={**body,'confirmed':False},headers=csrf).status_code,409)
            self.assertEqual(client.post(url,json={**body,'connection_timeout':0},headers=csrf).status_code,422)
            policy.ensure.assert_not_called()
            self.assertEqual(client.post(url,json=body,headers=csrf).status_code,200)
            self.assertEqual(policy.ensure.call_count,4)
            self.assertEqual({c.args[0] for c in policy.ensure.call_args_list},{'cabeca','tronco','braco_e','braco_d'})

@unittest.skipIf(browser.fixture.MiniRacer is None,'V8 indisponivel')
class OrganizedUI(unittest.TestCase):
    def setUp(self):
        self.f=browser.TrunkBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
    def test_calibration_is_grouped_by_member(self):
        self.js.eval('const previousCalApi=api;api=async(path,opts)=>path==="/calibration"?{revision:0,joints:Object.fromEntries(state.joints.map(j=>[j.id,{min:j.min,max:j.max,rest:j.rest,initial:j.rest}]))}:previousCalApi(path,opts);')
        self.f.run_async('loadCalibration()')
        self.assertEqual(self.js.eval('nodes["calibration-fields"].children.length'),4)
        self.assertEqual(self.js.eval('nodes["calibration-fields"].children.map(s=>s.children[0].textContent).join(",")'),'Cabeca,Tronco,Braco esquerdo,Braco direito')
        self.assertEqual(self.js.eval('nodes["calibration-fields"].children[1].children.length'),7)
    def test_global_ui_sends_one_policy_and_no_motion(self):
        self.js.eval('''const sentPolicy=[];const prev=api;const policy={revision:0,connection_timeout:true,pwm_timeout:true,members:{cabeca:{state:'connected',confirmed:false},tronco:{state:'connected',confirmed:false}}};
        api=async(path,opts={})=>{if(path!=='/safety/global')return prev(path,opts);if(opts.body){sentPolicy.push(JSON.parse(opts.body));Object.assign(policy,JSON.parse(opts.body));policy.revision++;return {...policy,application:{}};}return JSON.parse(JSON.stringify(policy));};''')
        self.f.run_async('readSafety()')
        self.js.eval('nodes["safety-confirm"].checked=true;nodes["safety-connection"].checked=false;nodes["safety-pwm"].checked=false;')
        self.f.run_async('applySafety(false)')
        self.assertEqual(self.js.eval('sentPolicy.length'),1)
        self.assertFalse(self.js.eval('sentPolicy[0].connection_timeout||sentPolicy[0].pwm_timeout'))
        self.assertEqual(self.js.eval('sentTrunk.length+sent.length'),0)
        self.assertFalse(self.js.eval('nodes["safety-exception-banner"].hidden'))

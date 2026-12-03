"""Persistencia e aplicacao de limites; nunca consulta atuadores reais."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.calibracao import Calibration
from painel_robertao.limites import snapshot
from painel_robertao.bracos_spec import LEFT_LIMITS_FIRMWARE,RIGHT_LIMITS_FIRMWARE
from painel_robertao.tronco_normal import LIMIT_FIRMWARE

class PersistentLimits(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.cal=Calibration(self.root/'cal.sqlite3',self.root/'auth.json')
    def test_all_members_including_every_head_servo_and_no_read_changes(self):
        before=self.cal.read();s=snapshot(self.cal)
        self.assertEqual([m['id'] for m in s['members']],['cabeca','estomago','braco_e','braco_d'])
        self.assertEqual({j['id'] for m in s['members'] for j in m['joints']},set(before['joints']))
        head=next(m for m in s['members'] if m['id']=='cabeca')
        self.assertIn('cabeca.mandibula',{j['id'] for j in head['joints']})
        self.assertIn('cabeca.pescoco_h',{j['id'] for j in head['joints']})
        self.assertEqual(self.cal.read(),before);self.assertEqual(self.cal.approved_bounds(),{})
    def test_expand_all_configured_limits_persists_across_instances_without_changing_initial(self):
        before=self.cal.read();changes={id:dict(min=0,max=180) for id,v in before['joints'].items() if all(type(x) is int for x in v.values())}
        after=self.cal.save(changes,0,extended=True)
        for id,v in after['joints'].items():
            self.assertEqual(v['initial'],before['joints'][id]['initial']);self.assertEqual(v['rest'],before['joints'][id]['rest'])
        reopened=Calibration(self.cal.path,self.cal.auth_path)
        self.assertEqual(reopened.read(),after);self.assertEqual(reopened.approved_bounds(),changes)
    def test_invalid_batch_is_atomic_and_no_center_or_initial_changes_allowed(self):
        before=self.cal.read()
        for fields in [{'min':True},{'min':-1},{'max':181},{'min':170,'max':100},{'min':130}, {'rest':100}, {'initial':100}, {'channel':4}]:
            with self.assertRaises(ValueError):self.cal.save({'braco_d.biceps':dict(min=0,max=180),'cabeca.mandibula':fields},0,extended=True)
            self.assertEqual(self.cal.read(),before);self.assertEqual(self.cal.approved_bounds(),{})
    def test_original_guards_remain_until_explicit_safety_edit_and_revision_conflicts_do_not_overwrite(self):
        with self.assertRaises(ValueError):self.cal.save({'braco_d.rotacao':{'min':80}},0)
        self.cal.save({'braco_d.rotacao':{'min':80}},0,extended=True)
        with self.assertRaises(ValueError):self.cal.save({'braco_d.rotacao':{'min':70}},1)
        before=self.cal.read()
        with self.assertRaises(ValueError):self.cal.save({'braco_d.rotacao':{'min':0}},0,extended=True)
        self.assertEqual(self.cal.read(),before)
        self.cal.save({'braco_d.rotacao':{'min':0}},1,extended=True)
    def test_routes_password_csrf_offline_save_and_no_hardware_calls(self):
        app=FastAPI();services=registrar_painel(app,db_path=self.root/'panel.sqlite3');cal=services['trunk'].calibration
        services['hardware'].refresh=Mock(side_effect=AssertionError('No hardware'))
        for arm in services['arms'].values():arm.refresh=Mock(side_effect=AssertionError('No arm'))
        services['trunk'].refresh=Mock(side_effect=AssertionError('No trunk'))
        with TestClient(app,client=('127.0.0.1',1000)) as client:
            url='/painel/api/v1/safety/limits';body=dict(revision=0,joints={'braco_d.rotacao':{'min':80}})
            self.assertEqual(client.get(url).status_code,401)
            token='unit-test-session';cal.sessions[token]=10**15;client.cookies.set('robertao_calibracao',token)
            self.assertEqual(client.put(url,json=body).status_code,403)
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            self.assertEqual(client.put(url,json=body,headers=csrf).status_code,200)
            self.assertEqual(cal.read()['joints']['braco_d.rotacao']['min'],80)
            self.assertEqual(client.put(url,json=body,headers=csrf).status_code,409)
            self.assertEqual(client.get(url).status_code,200)
            self.assertFalse(services['hardware'].refresh.called)
    def test_old_arm_refuses_expanded_config_before_any_post_new_arm_accepts_and_enforces(self):
        from test_bracos_padrao import StandardArms
        for side,version in [('e',LEFT_LIMITS_FIRMWARE),('d',RIGHT_LIMITS_FIRMWARE)]:
            f=StandardArms();f.setUp();self.addCleanup(f.doCleanups)
            arm,d,tx,cmd,posts=f.arm(side)
            c=arm.calibration;c.save({'braco_'+side+'.rotacao':{'min':80}},1,extended=True)
            with self.assertRaisesRegex(ValueError,'firmware'):cmd('habilitar',confirmed=True)
            self.assertEqual(posts(),[])
            d.update(firmware=version,limites_configuraveis_api=1);arm.refresh()
            cmd('habilitar',confirmed=True);cmd('alvo',axis=7,angle=80,speed=0)
            self.assertEqual(posts()[-1]['t_7'],80)
            n=len(posts())
            with self.assertRaises(ValueError):cmd('alvo',axis=7,angle=79)
            self.assertEqual(len(posts()),n)
    def test_new_capability_must_be_confirmed_not_inferred_from_version(self):
        from test_bracos_padrao import StandardArms
        f=StandardArms();f.setUp();self.addCleanup(f.doCleanups);arm,d,tx,cmd,posts=f.arm('d')
        d.update(firmware=RIGHT_LIMITS_FIRMWARE)
        self.assertEqual(arm.refresh()['arm']['state'],'identity_mismatch');self.assertEqual(posts(),[])
    def test_old_trunk_refuses_new_bounds_before_any_post_and_new_keeps_original_pulse_metadata(self):
        from test_tronco_padrao import StandardTrunk
        f=StandardTrunk();f.setUp();self.addCleanup(f.doCleanups)
        f.c.calibration=Calibration(self.root/'trunk.sqlite3',self.root/'auth.json')
        f.c.calibration.save({'estomago.lateral_d':{'min':110}},0,extended=True)
        with self.assertRaisesRegex(ValueError,'firmware'):f.enable()
        self.assertEqual(f.f.writes(),[])
        f.d.update(firmware=LIMIT_FIRMWARE,bancada_api=4,limites_configuraveis_api=1);f.c.refresh()
        f.enable();f.cmd('alvo',axis=0,angle=110,speed=0)
        self.assertEqual(f.f.writes()[-1]['t_0'],110)
        self.assertEqual(f.d['eixos'][0]['min'],120)

import test_controle_navegador as browser
@unittest.skipIf(browser.MiniRacer is None,'V8 indisponivel')
class LimitsBrowser(unittest.TestCase):
    def setUp(self):
        f=browser.BrowserControl();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.js=f.js
        c=PersistentLimits();c.setUp();self.addCleanup(c.doCleanups);self.data=snapshot(c.cal)
        self.js.eval('const limitResult='+json.dumps(self.data)+''';const limitSends=[];const previousLimitApi=api;
        function walkLimits(n){return [n,...(n.children||[]).filter(x=>typeof x==='object').flatMap(walkLimits)];}
        Node.prototype.querySelectorAll=function(){return walkLimits(this).filter(x=>x.dataset?.limitJoint);};
        api=async(path,opts={})=>{if(path==='/safety/limits'){if(opts.body){const b=JSON.parse(opts.body);limitSends.push(b);limitResult.revision++;for(const m of limitResult.members)for(const j of m.joints)if(b.joints[j.id])Object.assign(j,b.joints[j.id]);}return JSON.parse(JSON.stringify(limitResult));}return previousLimitApi(path,opts);};
        ''')
    def test_four_drawers_all_head_servos_no_time_selector_or_auto_write(self):
        self.f.run_async('loadSafetyLimits()')
        self.assertEqual(self.js.eval('nodes["safety-limits-members"].children.length'),4)
        self.assertEqual(self.js.eval('limitSends.length+sent.length'),0)
        self.assertEqual(self.js.eval('walkLimits(nodes["safety-limits-members"]).filter(n=>n.type==="number").length'),sum(len(m['joints'])*2 for m in self.data['members']))
        self.assertEqual(self.js.eval('walkLimits(nodes["safety-limits-members"]).filter(n=>n.type==="range").length'),0)
    def test_save_one_drawer_does_not_discard_draft_in_another_or_send_motor_commands(self):
        self.f.run_async('loadSafetyLimits()')
        self.js.eval('const drawers=nodes["safety-limits-members"].children;const rightMin=walkLimits(drawers[3]).find(n=>n.dataset?.limitJoint==="braco_d.rotacao"&&n.dataset.limitField==="min");rightMin.value="80";const headMin=walkLimits(drawers[0]).find(n=>n.dataset?.limitJoint==="cabeca.mandibula"&&n.dataset.limitField==="min");headMin.value="100";')
        self.f.run_async('saveSafetyLimits("braco_d",drawers[3])')
        self.assertEqual(self.js.eval('JSON.stringify(limitSends[0].joints)'),'{"braco_d.rotacao":{"min":80}}')
        self.assertEqual(self.js.eval('headMin.value'),'100');self.assertEqual(self.js.eval('sent.length'),0)

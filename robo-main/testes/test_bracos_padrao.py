"""Regressao de sessoes completas; transporte simulado, nunca ESP32 real."""
import copy,unittest
from pathlib import Path
from unittest.mock import Mock
from painel_robertao.bracos import Arm,ArmError,ArmCommunicationError
from painel_robertao.bracos_spec import axes_for,LEFT_NORMAL_FIRMWARE,RIGHT_NORMAL_FIRMWARE,LEFT_DIAGNOSTIC_FIRMWARE,RIGHT_DIAGNOSTIC_FIRMWARE,RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE,nominal_pulse
from painel_robertao.calibracao import Calibration
import test_bracos as fixture

class StandardArms(unittest.TestCase):
    def setUp(self):
        f=fixture.ArmTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def arm(self,side):
        f=self.f;version=LEFT_NORMAL_FIRMWARE if side=='e' else RIGHT_NORMAL_FIRMWARE
        axes=axes_for(side,version);d=copy.deepcopy(f.d)
        d.update(firmware=version,membro='braco_'+side,braco_api=3,modo_padrao=True)
        d['eixos']=[]
        for a in axes:
            r=dict(id=a['id'],nome=a['firmware_name'],canal=a['channel'],min=a['min'],max=a['max'],neutro=a['rest'],limite_min=a['min'],limite_max=a['max'],atual_comandado=-1,destino=-1)
            r.update(dict(pulso_min_us=544,pulso_max_us=2400) if side=='e' else dict(pulso_unidade=a['pulse_unit'],pulso_min=a['pulse_min'],pulso_max=a['pulse_max'],pulso_invertido=a['inverted']))
            d['eixos'].append(r)
        def transport(cfg,path,data=None):
            if data:
                action=data['acao'];d['ultimo_comando']=data['comando_id'];d['velocidade']=data['velocidade']
                if action=='habilitar':
                    resume=d['armado'];d.update(armado=True,ativa=True,pausada=False,sessao=d['sessao']+1)
                    for i,r in enumerate(d['eixos']):
                        current=r['atual_comandado'] if resume else data[f'in_{i}']
                        r.update(limite_min=data[f'lo_{i}'],limite_max=data[f'hi_{i}'],atual_comandado=current,destino=current)
                if action=='alvos':
                    for i,r in enumerate(d['eixos']):
                        if f't_{i}' in data:r['destino']=data[f't_{i}']
                if action=='parar':d.update(ativa=False,pausada=True)
                if action=='desabilitar_pwm':
                    d.update(ativa=False,pausada=False,armado=False,pwm_off_confirmados=16)
                    for r in d['eixos']:r.update(atual_comandado=-1,destino=-1)
                if action=='seguranca':
                    for k in ['contato','wifi','prazo']:d['seguranca'][k]=bool(data['seg_'+k])
            return copy.deepcopy(d)
        tx=Mock(side_effect=transport);arm=Arm(side,f.path,tx)
        arm.calibration=Calibration(f.root/(side+'.sqlite3'),f.root/'auth.json')
        # Existing operational window and initial are independent of new hard fence.
        arm.calibration.save({'braco_e.biceps':dict(min=80,max=155,rest=130,initial=155),'braco_d.biceps':dict(min=25,max=105,rest=105,initial=105)},0)
        arm.refresh()
        def cmd(action,**kw):return arm.control(action,boot=42,session=d['sessao'],**kw)
        def posts():return [c.args[2] for c in tx.call_args_list if len(c.args)>2]
        return arm,d,tx,cmd,posts
    def test_complete_release_preserves_saved_angles_and_never_targets_new_limit(self):
        for side in ['e','d']:
            arm,d,tx,cmd,posts=self.arm(side);self.assertEqual(posts(),[])
            saved=arm.calibration.read();r=cmd('habilitar',confirmed=True)
            self.assertTrue(r['standard_mode']);self.assertFalse(r['one_axis_only'])
            self.assertEqual(sum(x['atual_comandado']>=0 for x in d['eixos']),8)
            self.assertEqual((posts()[-1]['lo_6'],posts()[-1]['hi_6'],posts()[-1]['in_6']),(80,155,155) if side=='e' else (25,105,105))
            self.assertFalse(any(k.startswith('t_') for k in posts()[-1]))
            self.assertEqual(arm.calibration.read(),saved)

    def test_diagnostic_trace_from_get_survives_short_control_ack(self):
        for side,version in [('e',LEFT_DIAGNOSTIC_FIRMWARE),('d',RIGHT_DIAGNOSTIC_FIRMWARE)]:
            arm,d,tx,cmd,_=self.arm(side)
            self.assertEqual(axes_for(side,d['firmware']),axes_for(side,version))
            events=[dict(ms=20,motivo='wifi_desassociado',wifi_reason=200)]
            d.update(firmware=version,limites_configuraveis_api=1,reset_reason=9,rssi_dbm=-60)
            base=tx.side_effect
            def transport(cfg,path,data=None):
                result=base(cfg,path,data)
                return result if data else {**result,'diagnostico_api':1,'eventos':events}
            tx.side_effect=transport
            self.assertTrue(arm.refresh()['standard_mode'])
            result=cmd('habilitar',confirmed=True)['arm']
            self.assertEqual(result['eventos'],events)
            self.assertEqual(result['reset_reason'],9)

    def test_right_diagnostic_with_configurable_limits_accepts_saved_calibration(self):
        arm,d,_,cmd,posts=self.arm('d')
        d.update(firmware=RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE,limites_configuraveis_api=1)
        previous=arm.calibration.read()
        updated=arm.calibration.save({
            'braco_d.biceps':{'min':10,'max':130},
            'braco_d.rotacao':{'min':10,'max':180},
        },previous['revision'],extended=True)
        arm.calibration.save({'braco_d.rotacao':{'initial':77}},updated['revision'])
        self.assertTrue(arm.refresh()['standard_mode'])
        cmd('habilitar',confirmed=True)
        sent=posts()[-1]
        self.assertEqual(tuple(sent[f'{field}_6'] for field in ('lo','hi','in')),(10,130,105))
        self.assertEqual(tuple(sent[f'{field}_7'] for field in ('lo','hi','in')),(10,180,77))
    def test_batch_is_atomic_and_uses_saved_windows(self):
        for side in ['e','d']:
            arm,d,tx,cmd,posts=self.arm(side);cmd('habilitar',confirmed=True)
            cmd('alvos',targets={'0':179,'6':100,'7':100},speed=180)
            self.assertEqual([posts()[-1][k] for k in ['t_0','t_6','t_7']],[179,100,100])
            n=len(posts())
            for targets in [{'0':170,'6':79 if side=='e' else 20},{'0':True},{'8':90},{'01':100},{}]:
                with self.assertRaises(ArmError):cmd('alvos',targets=targets)
                self.assertEqual(len(posts()),n)
            cmd('contato',speed=0)
            self.assertFalse(any(k.startswith('t_') for k in posts()[-1]))
    def test_right_new_fence_changes_only_authorized_range_and_can_be_calibrated(self):
        arm,d,tx,cmd,posts=self.arm('d');a=axes_for('d',RIGHT_NORMAL_FIRMWARE)[6]
        self.assertEqual((a['min'],a['max'],a['rest']),(20,120,105))
        self.assertEqual([nominal_pulse(a,v) for v in [20,120]],[1111,1666])
        before=arm.calibration.read();arm.calibration.save({'braco_d.biceps':{'min':20,'max':120}},before['revision'])
        self.assertEqual(posts(),[])
        cmd('habilitar',confirmed=True);self.assertEqual(d['eixos'][6]['atual_comandado'],105)
        for v in [20,120]:cmd('alvo',axis=6,angle=v,speed=0)
        for v in [19,121]:
            with self.assertRaises(ArmError):cmd('alvo',axis=6,angle=v)
    def test_resume_keeps_last_position_and_off_requires_all_channels(self):
        arm,d,tx,cmd,posts=self.arm('e');cmd('habilitar',confirmed=True)
        d['eixos'][6].update(atual_comandado=110,destino=110)
        cmd('parar');cmd('habilitar',confirmed=True)
        self.assertEqual(d['eixos'][6]['atual_comandado'],110)
        cmd('desabilitar_pwm',confirmed=True)
        self.assertFalse(d['armado']);self.assertEqual(d['pwm_off_confirmados'],16)
    def test_lost_ack_cannot_adopt_or_retry_session(self):
        arm,d,tx,cmd,posts=self.arm('d');cmd('habilitar',confirmed=True);old=tx.side_effect
        def fail(c,p,data=None):
            if data:raise TimeoutError('offline')
            return old(c,p,data)
        tx.side_effect=fail;n=len(posts())
        with self.assertRaises(ArmCommunicationError):cmd('alvos',targets={'6':100})
        self.assertEqual(len(posts()),n+1);tx.side_effect=old;arm.refresh()
        with self.assertRaises(ArmError):cmd('contato')
        self.assertEqual(len(posts()),n+1)
    def test_global_timers_dont_enable_or_change_targets(self):
        for side in ['e','d']:
            arm,d,tx,cmd,posts=self.arm(side)
            cmd('seguranca',confirmed=True,safety=dict(contato=False,wifi=False,prazo=False))
            self.assertFalse(d['armado']);self.assertEqual(d['sessao'],0)
            self.assertFalse(any(k.startswith(('t_','in_')) for k in posts()[-1]))
    def test_contact_reuses_recent_ack_one_request(self):
        for side in ['e','d']:
            arm,d,tx,cmd,posts=self.arm(side);cmd('habilitar',confirmed=True);tx.reset_mock()
            cmd('contato')
            self.assertEqual([c.args[1] for c in tx.call_args_list],['/api/manual/controle'],side)
            arm.ultimo_ack=(arm.ultimo_ack[0]-1,arm.ultimo_ack[1]);tx.reset_mock()
            cmd('contato')
            self.assertEqual([c.args[1] for c in tx.call_args_list],['/api/servos/status','/api/manual/controle'],side)
    def test_contract_rejects_single_axis_or_wrong_pulses_in_standard_mode(self):
        arm,d,tx,cmd,posts=self.arm('d');cmd('habilitar',confirmed=True);n=len(posts())
        d['eixos'][5]['pulso_invertido']=False
        # O contato reaproveita o ACK recente; a resposta passa pela mesma validacao de contrato e e recusada.
        with self.assertRaises(ArmError):cmd('contato')
        self.assertLessEqual(len(posts()),n+1)
        with self.assertRaises(ArmError):cmd('contato')
        self.assertLessEqual(len(posts()),n+1)
    def test_wrong_speed_ack_is_uncertain_and_not_repeated(self):
        arm,d,tx,cmd,posts=self.arm('e');cmd('habilitar',confirmed=True);old=tx.side_effect
        def wrong(c,p,data=None):
            r=old(c,p,data)
            if data:r['velocidade']=3
            return r
        tx.side_effect=wrong;n=len(posts())
        with self.assertRaises(ArmCommunicationError):cmd('contato',speed=180)
        self.assertEqual(len(posts()),n+1);self.assertIsNone(arm.owned)
    def test_http_whole_arm_without_axis_strict_batch_and_no_cross_member(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from painel_robertao.api import registrar_painel
        app=FastAPI();services=registrar_painel(app,db_path=self.f.root/'routes.sqlite3')
        arm,d,tx,cmd,posts=self.arm('e');registered=services['arms']['e']
        registered.path=arm.path;registered.tx=arm.tx;registered.calibration=arm.calibration;registered.refresh()
        # No real timing writes in this isolated route test; these have separate coverage.
        registered.timing_policy.ensure=Mock()
        with TestClient(app,client=('127.0.0.1',1000)) as client:
            csrf={'x-painel-csrf':client.get('/painel/api/v1/session').json()['csrf']}
            url='/painel/api/v1/arms/e/control'
            body=dict(action='habilitar',boot=42,session=0,confirmed=True,speed=32)
            self.assertEqual(client.post(url,json=body,headers=csrf).status_code,200)
            move=dict(action='alvos',boot=42,session=1,speed=180,targets={'0':170,'6':100})
            self.assertEqual(client.post(url,json=move,headers=csrf).status_code,200)
            n=len(posts())
            self.assertEqual(client.post(url,json={**move,'targets':{'6':True}},headers=csrf).status_code,422)
            self.assertEqual(client.post(url,json={**move,'targets':{'6':79}},headers=csrf).status_code,409)
            self.assertEqual(client.post(url,json={**move,'amplitude':5},headers=csrf).status_code,422)
            self.assertEqual(len(posts()),n)
    def test_fw_hardware_maps_and_no_boot_initialization_are_preserved(self):
        root=Path(__file__).resolve().parents[1]/'firmware/bracos'
        for name in ['ROBERTAO_BRACO_ESQUERDO_V7_2_PADRAO_2026_11_19','ROBERTAO_BRACO_DIREITO_V6_1_PADRAO_2026_11_19']:
            s=(root/name/'executor_braco.h').read_text()
            boot=s.split('void iniciarBraco(){')[1].split('void cicloBraco')[0]
            self.assertNotIn('armInitialize()',boot);self.assertNotIn('armWrite(',boot)
            self.assertIn('pinMode(18,INPUT);pinMode(19,INPUT)',boot)
            self.assertIn('writes<4',s);self.assertIn('micros()-budget)>=5000',s)
            self.assertNotIn('armAxes[armAxis]',s)

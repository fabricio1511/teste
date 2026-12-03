import copy,json,unittest
from pathlib import Path
from painel_robertao.bracos_spec import AXES,LEFT_FIRMWARE,LEFT_80_FIRMWARE,RIGHT_FIRMWARE,nominal_pulse
from painel_robertao.bracos import Arm,ArmError
from painel_robertao.calibracao import Calibration
import test_bracos as fixture
import test_bracos_navegador as browser

class Left80(unittest.TestCase):
    def setUp(self):
        self.f=fixture.ArmTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.arm.calibration=Calibration(self.f.root/'cal.sqlite3',self.f.root/'auth.json')
        self.f.arm.calibration.save({'braco_e.biceps':dict(min=80,max=155,rest=130,initial=155)},0)
    def test_configuration_changes_only_bound_never_sends_target_or_initial80(self):
        self.assertEqual(self.f.writes(),[])
        self.f.d['firmware']=LEFT_80_FIRMWARE;self.f.d['eixos'][6]['min']=80
        self.f.enable(6);sent=self.f.writes()[-1]
        self.assertEqual((sent['limite_min'],sent['limite_max'],sent['inicial']),(80,155,155))
        self.assertFalse(any(k.startswith('t_') for k in sent))
        self.assertEqual(self.f.d['eixos'][6]['atual_comandado'],155)
        self.f.cmd('alvo',axis=6,angle=80)
        self.assertEqual(self.f.writes()[-1]['t_6'],80)
        count=len(self.f.writes())
        with self.assertRaises(ArmError):self.f.cmd('alvo',axis=6,angle=79)
        self.assertEqual(count,len(self.f.writes()))
    def test_installed_v70_stays_operational_but_never_accepts80(self):
        self.f.enable(6);self.assertEqual(self.f.writes()[-1]['limite_min'],90)
        count=len(self.f.writes())
        with self.assertRaises(ArmError):self.f.cmd('alvo',axis=6,angle=80)
        self.assertEqual(count,len(self.f.writes()))
        self.assertEqual(self.f.arm.snapshot()['axes'][6]['min'],90)
    def test_left_firmware_changes_only_version_and_biceps_minimum(self):
        root=Path(__file__).resolve().parents[1]/'firmware/bracos'
        old=(root/'ROBERTAO_BRACO_ESQUERDO_V7_0_PCA_BANCADA_2026_11_19/executor_braco.h').read_text(encoding='utf-8')
        new=(root/'ROBERTAO_BRACO_ESQUERDO_V7_1_BICEPS80_2026_11_19/executor_braco.h').read_text(encoding='utf-8')
        self.assertEqual(old.replace(LEFT_FIRMWARE,LEFT_80_FIRMWARE).replace('{"biceps",9,90,170,170}','{"biceps",9,80,170,170}'),new)
    def test_saved_minimum_update_preserves_all_other_fields_and_sends_nothing(self):
        cal=self.f.arm.calibration
        cal.save({'braco_e.biceps':{'min':90}},1);before=cal.read()
        result=cal.save({'braco_e.biceps':{'min':80}},before['revision'])
        expected=copy.deepcopy(before['joints']);expected['braco_e.biceps']['min']=80
        self.assertEqual(result['joints'],expected);self.assertEqual(self.f.writes(),[])

class RightTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.ArmTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.cfg.update(mac='F4:2D:C9:6F:C2:10',url='http://192.168.3.113');self.f.path.write_text(json.dumps(self.f.cfg))
        self.f.d.update(firmware=RIGHT_FIRMWARE,membro='braco_d',braco_api=2,mac=self.f.cfg['mac'])
        self.f.d['eixos']=[dict(id=a['id'],nome=a['firmware_name'],canal=a['channel'],min=a['min'],max=a['max'],neutro=a['rest'],limite_min=a['min'],limite_max=a['max'],pulso_unidade=a['pulse_unit'],pulso_min=a['pulse_min'],pulso_max=a['pulse_max'],pulso_invertido=a['inverted'],atual_comandado=-1,destino=-1) for a in AXES['d']]
        self.f.arm=Arm('d',self.f.path,self.f.tx)
    def test_each_right_axis_isolated_full_endpoints_and_confirmation(self):
        for a in AXES['d']:
            i=a['id'];self.f.enable(i)
            self.assertEqual(self.f.writes()[-1]['confirmacao'],'BRACO_DIREITO_UM_SERVO_CONFERIDO')
            self.assertEqual(sum(r['atual_comandado']>=0 for r in self.f.d['eixos']),1)
            for angle in [a['min'],a['max']]:self.f.cmd('alvo',axis=i,angle=angle,speed=180)
            self.f.cmd('desabilitar_pwm',axis=i,confirmed=True)
        self.assertEqual([(a['channel'],a['min'],a['max']) for a in AXES['d']],[(6,5,180),(9,20,180),(14,10,180),(10,10,180),(7,50,180),(15,0,180),(5,25,105),(4,90,180)])
    def test_right_pulse_units_inversion_and_new_channels_are_pinned(self):
        original=copy.deepcopy(self.f.d)
        for mutate in [lambda d:d['eixos'][5].update(pulso_invertido=False),lambda d:d['eixos'][0].update(pulso_unidade='us'),lambda d:d['eixos'][6].update(canal=3),lambda d:d['eixos'][6].update(pulso_min=544)]:
            mutate(self.f.d)
            with self.assertRaises(ArmError):self.f.enable()
            self.f.d.clear();self.f.d.update(copy.deepcopy(original))
        self.assertEqual(self.f.writes(),[])
        self.assertEqual([nominal_pulse(AXES['d'][5],a) for a in [0,1,90,179,180]],[600,598,375,153,150])
        self.assertEqual([nominal_pulse(AXES['d'][6],a) for a in [25,105]],[1138,1583])
        self.assertEqual(nominal_pulse(AXES['d'][7],90),1472)
    def test_right_cannot_be_claimed_as_left_or_switch_axis(self):
        self.f.enable(6);count=len(self.f.writes())
        with self.assertRaises(ArmError):self.f.enable(7)
        self.assertEqual(count,len(self.f.writes()))
        self.f.d['membro']='braco_e'
        with self.assertRaises(ArmError):self.f.cmd('contato',axis=6)
        self.assertEqual(count,len(self.f.writes()))
    def test_right_is_included_in_global_times_without_any_angles_or_enable(self):
        from test_tempos_globais import GlobalTimers
        f=GlobalTimers();f.setUp();self.addCleanup(f.doCleanups)
        f.policy.register_member('braco_d',self.f.arm)
        result=f.policy.save(False,False,0)
        self.assertTrue(result['members']['braco_d']['confirmed'])
        self.assertEqual(self.f.writes()[-1]['acao'],'seguranca')
        self.assertFalse(self.f.d['armado'])
        self.assertFalse(any(k.startswith('t_') for k in self.f.writes()[-1]))

@unittest.skipIf(browser.fixture.fixture.MiniRacer is None,'V8 indisponivel')
class RightBrowser(unittest.TestCase):
    def setUp(self):
        self.f=browser.ArmBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
        self.js.eval('armResults.d.can_control=true;armResults.d.arm.firmware='+json.dumps(RIGHT_FIRMWARE)+';armPanels.d.paint(JSON.parse(JSON.stringify(armResults.d)));')
    def test_right_release_uses_all_its_sliders_and_own_speed(self):
        self.js.eval('nodes["arm-d-speed"].value="0";')
        self.f.f.run_async('nodes["arm-d-enable"].onclick()')
        self.assertTrue(self.js.eval('armLive("braco_d")'))
        self.assertEqual(self.js.eval('armPanels.d.snapshot.axes[6].channel'),5)
        self.js.eval('const rightElbow=document.querySelectorAll("[data-physical-joint]").find(n=>n.dataset.physicalJoint==="braco_d.biceps"&&n.type==="range");rightElbow.value="20";rightElbow.oninput();')
        self.f.f.run_async('armPanels.d.pump()')
        self.assertEqual(self.js.eval('sentArms.at(-1).side'),'d');self.assertEqual(self.js.eval('sentArms.at(-1).targets[6]'),20)
        self.assertEqual(self.js.eval('sentArms.at(-1).speed'),0)
        self.assertEqual(self.js.eval('sent.length+sentTrunk.length'),0)
        self.assertTrue(self.js.eval('document.querySelectorAll("[data-physical-joint]").filter(n=>n.dataset.physicalJoint.startsWith("braco_d.")).every(n=>!n.disabled)'))

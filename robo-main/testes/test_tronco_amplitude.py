import copy,unittest
import test_tronco as fixture
from painel_robertao.tronco_spec import AXES,AMPLITUDE_FIRMWARE,FIRMWARE,window,amplitude_max

class AmplitudeTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.trunk;self.f.d.update(firmware=AMPLITUDE_FIRMWARE,bancada_api=2)
        for row in self.f.d['eixos']:row['amplitude']=2
        old=self.f.tx.side_effect
        def tx(cfg,path,data=None):
            resume=bool(data and data['acao']=='habilitar' and self.f.d['armado'] and self.f.d['pausada'])
            previous=self.f.d['eixos'][data['eixo']]['atual_comandado'] if resume else None
            if data and data['acao']=='habilitar':
                i=data['eixo'];amp=data['amplitude_graus'];lo,hi=window(AXES[i],amp)
                self.f.d['eixos'][i].update(amplitude=amp,teste_min=lo,teste_max=hi)
            result=old(cfg,path,data)
            if resume:
                self.f.d['eixos'][data['eixo']].update(atual_comandado=previous,destino=previous)
                result=copy.deepcopy(self.f.d)
            return result
        self.f.tx.side_effect=tx
    def enable(self,axis=0,amp=2):return self.c.control('habilitar',axis=axis,amplitude=amp,boot=42,session=self.f.d['sessao'],confirmed=True)
    def test_every_radius_stays_within_original_calibrated_limits(self):
        self.assertEqual([amplitude_max(a) for a in AXES],[60,60,90,90,24,95])
        for a in AXES:
            for amp in range(1,amplitude_max(a)+1):
                lo,hi=window(a,amp);self.assertLessEqual(lo,a['rest']);self.assertGreaterEqual(hi,a['rest'])
                self.assertGreaterEqual(lo,a['min']);self.assertLessEqual(hi,a['max'])
            self.assertEqual(window(a,amplitude_max(a)),(a['min'],a['max']))
    def test_variable_amplitude_and_full_calibrated_endpoints_for_all_six_axes(self):
        for a in AXES:
            i=a['id'];self.enable(i,amplitude_max(a))
            self.assertEqual(self.f.writes()[-1]['amplitude_graus'],amplitude_max(a))
            for angle in [a['min'],a['max']]:self.c.control('alvo',axis=i,angle=angle,boot=42,session=self.f.d['sessao'])
            self.c.control('desabilitar_pwm',axis=i,boot=42,session=self.f.d['sessao'],confirmed=True)
    def test_selected_radius_is_enforced_even_inside_full_hard_limits(self):
        self.enable(0,10);count=len(self.f.writes())
        with self.assertRaises(ValueError):self.c.control('alvo',angle=169,boot=42,session=1)
        self.assertEqual(len(self.f.writes()),count)
        self.c.control('alvo',angle=170,boot=42,session=1)
    def test_invalid_radius_never_reaches_device(self):
        for amp in [0,-1,61,True,1.5,'10']:
            with self.assertRaises(ValueError):self.enable(0,amp)
        self.f.tx.assert_not_called()
    def test_legacy_v62_remains_limited_to_two_degrees(self):
        self.f.d.update(firmware=FIRMWARE,bancada_api=1)
        with self.assertRaisesRegex(ValueError,'V6.3'):self.enable(0,10)
        self.assertEqual(self.f.writes(),[])
    def test_heartbeat_and_targets_cannot_change_window_or_renew_it(self):
        self.enable(4,20)
        self.c.control('contato',axis=4,boot=42,session=1)
        self.assertNotIn('amplitude_graus',self.f.writes()[-1]);self.assertNotIn('t_4',self.f.writes()[-1])
        count=len(self.f.writes())
        for action in ['contato','alvo']:
            with self.assertRaises(ValueError):self.c.control(action,axis=4,amplitude=24,angle=130 if action=='alvo' else None,boot=42,session=1)
        self.assertEqual(len(self.f.writes()),count)
    def test_narrowing_excludes_current_position_is_rejected_without_auto_return(self):
        self.enable(0,30);self.f.d['eixos'][0].update(atual_comandado=160,destino=160)
        self.c.control('parar',boot=42,session=1);count=len(self.f.writes())
        with self.assertRaisesRegex(ValueError,'posicao atual'):self.enable(0,2)
        self.assertEqual(len(self.f.writes()),count);self.assertEqual(self.f.d['eixos'][0]['atual_comandado'],160)
        self.enable(0,60)
        self.assertEqual(self.f.d['eixos'][0]['atual_comandado'],160)
        self.assertFalse(any(k.startswith('t_') for k in self.f.writes()[-1]))
    def test_reported_window_cannot_exceed_hard_limits(self):
        self.f.d['eixos'][5].update(amplitude=95,teste_min=0,teste_max=181)
        with self.assertRaises(ValueError):self.enable(5,95)
        self.assertEqual(self.f.writes(),[])

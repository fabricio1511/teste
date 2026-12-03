import unittest,re
from pathlib import Path
import test_manual_tempo_externos as fixtures
from painel_robertao.externos_manuais import control_external,EXTERNALS_PCA13

class PCA13(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.ManualTempo('test_jaw_initial_must_be_open_and_explicit');self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.fixture.device.update(firmware='V5.18-PCA13-2026-11-17',externos_manual_api=3,velocidade_min=0,velocidade_max=180,
            mandibula_protecao={'ativa':False,'angulo':160},externos={k:{**v,'ativo':False,'atual_comandado':v['inicial'],'alvo':v['inicial']} for k,v in EXTERNALS_PCA13.items()})
        self.fixture.idle()
    def test_pca13_mapping_and_new_speeds(self):
        f=self.fixture
        control_external(f.hw,'mandibula','habilitar',180,42,3,5,60,'EXTERNO_INICIAL_CONFERIDO')
        for speed in [0,30,90,180]:
            control_external(f.hw,'mandibula','alvo',160,42,f.device['sessao_pwm'],speed,60,'EXTERNO_MANUAL_UM_EIXO')
            self.assertEqual(f.writes()[-1]['velocidade'],speed)
        self.assertEqual(f.device['externos']['mandibula']['canal_pca'],13)
    def test_gpio25_metadata_is_rejected_for_new_firmware(self):
        f=self.fixture;f.device['externos']['mandibula']['gpio']=25
        with self.assertRaises(ValueError):control_external(f.hw,'mandibula','habilitar',180,42,3,5,60,'EXTERNO_INICIAL_CONFERIDO')
        self.assertEqual(f.writes(),[])
    def test_protection_blocks_manual_target_until_resume(self):
        f=self.fixture;f.device.update(atuadores_habilitados=True,manutencao=False,externo_manual='mandibula',mandibula_protecao={'ativa':True,'angulo':160})
        f.device['externos']['mandibula']['ativo']=True
        with self.assertRaises(ValueError):control_external(f.hw,'mandibula','alvo',125,42,3,0,60,'EXTERNO_MANUAL_UM_EIXO')
        with self.assertRaises(ValueError):control_external(f.hw,'mandibula','liberar_pwm',160,42,3,5,60,'POTENCIA_EXTERNA_DESLIGADA')
        self.assertEqual(f.writes(),[])
    def test_firmware_keeps_calibration_and_uses_free_channel(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca'
        old=root/'ROBERTAO_CABECA_V5_16_MANUAL_TEMPO_2026_11_16';new=root/'ROBERTAO_CABECA_V5_18_PCA13_2026_11_17'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8');b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for constant in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):self.assertIn(constant,b)
        pattern=r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};'
        self.assertEqual(re.search(pattern,a,re.S).group(),re.search(pattern,b,re.S).group())
        ext=(new/'externos_bancada.h').read_text()
        self.assertIn('CANAL_MANDIBULA_PCA=13',ext)
        self.assertIn('pwm.writeMicroseconds(CANAL_MANDIBULA_PCA,anguloParaMicros(seguro))',ext)
        self.assertIn('if(indice==MANDIBULA)',ext)
        self.assertIn('externoManualIntervaloMs=max(uint32_t(200),externoManualIntervaloMs)',ext)
        self.assertIn('externos[MANDIBULA].alvo=ANGULO_METADE',ext)

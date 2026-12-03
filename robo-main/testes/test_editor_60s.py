"""Regressao de sessao60s, velocidade e editor fisico, sem hardware real."""
import re,unittest
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
import test_slider_pca as slider_tests
from painel_robertao.api import registrar_painel
from painel_robertao.slider_pca import target_slider


class Editor60s(slider_tests.SliderPCA):
    def setUp(self):
        super().setUp()
        self.device.update(firmware='V5.15-EDITOR-60S-2026-11-16',manual_api=4,slider_api=2,
                           sessao_max_ms=60000,velocidade_min=1,velocidade_max=10)
        self.config['liberar_editor_direto']=True;self.save()

    def test_all_supported_speeds_forwarded_to_local_interpolator(self):
        for speed in range(1,11):
            target_slider(self.hw,'olho_d_h',103,42,3,speed,'editor')
            self.assertEqual(self.writes()[-1]['velocidade'],speed)
        self.assertEqual(self.device['posicoes_comandadas']['olho_d_h'],85)

    def test_invalid_speed_and_source_rejected_before_network(self):
        for speed,source in [(0,'editor'),(11,'editor'),(True,'editor'),(1.5,'editor'),(1,'unknown')]:
            with self.assertRaises(ValueError):target_slider(self.hw,'olho_d_h',103,42,3,speed,source)
        self.transport.assert_not_called()

    def test_editor_requires_new_permission(self):
        self.config['liberar_editor_direto']=False;self.save()
        with self.assertRaises(ValueError):target_slider(self.hw,'olho_d_h',103,42,3,2,'editor')
        self.assertEqual(self.writes(),[])
        target_slider(self.hw,'olho_d_h',103,42,3,2,'bancada')
        self.assertEqual(len(self.writes()),1)

    def test_old_firmware_cannot_silently_ignore_speed_or_editor_source(self):
        self.device.update(firmware='V5.14-SLIDER-PCA-2026-11-16',manual_api=3,slider_api=1)
        for speed,source in [(2,'bancada'),(10,'editor')]:
            with self.assertRaises(ValueError):target_slider(self.hw,'olho_d_h',103,42,3,speed,source)
        self.assertEqual(self.writes(),[])
        target_slider(self.hw,'olho_d_h',103,42,3)
        self.assertNotIn('velocidade',self.writes()[-1])

    def test_sixty_seconds_and_speed_capabilities_checked(self):
        for changed in [{'sessao_max_ms':20000},{'velocidade_max':20},{'slider_api':1}]:
            original=dict(self.device);self.device.update(changed)
            self.assertFalse(self.hw.refresh()['can_control_head_editor'])
            self.device=original
        self.assertTrue(self.hw.refresh()['can_control_head_editor'])

    def test_editor_contract_and_speed_schema(self):
        app=FastAPI();panel=registrar_painel(app,db_path=Path(self.temp.name)/'editor.sqlite3')
        panel['hardware'].config_path=self.path;panel['hardware'].transport=self.transport
        with TestClient(app,client=('192.168.3.10',123)) as client:
            url='/painel/api/v1/hardware/head/pca/slider';csrf=client.get('/painel/api/v1/session').json()['csrf'];headers={'x-painel-csrf':csrf}
            body={'joint':'olho_d_h','angle':103,'boot_id':42,'session':3,'confirmation':'SLIDER_PCA_LIMITES_CODIGO','speed':2,'source':'editor'}
            for change in [{'speed':0},{'speed':11},{'speed':True},{'speed':2.5},{'source':'unknown'},{'joint':'mandibula'}]:
                self.assertEqual(client.post(url,json={**body,**change},headers=headers).status_code,422)
            self.assertEqual(client.post(url,json=body,headers=headers).status_code,200)
        self.assertEqual(self.writes()[0]['velocidade'],2)


class FirmwareEditor60s(unittest.TestCase):
    def test_calibration_table_preserved_and_session_only_extended(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca'
        old=root/'ROBERTAO_CABECA_V5_14_SLIDER_PCA_2026_11_16';new=root/'ROBERTAO_CABECA_V5_15_EDITOR_60S_2026_11_16'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8');b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for c in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):self.assertIn(c,b)
        pattern=r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};'
        self.assertEqual(re.search(pattern,a,re.S).group(),re.search(pattern,b,re.S).group())
        pwm=(new/'servos_pwm.h').read_text(encoding='utf-8')
        self.assertIn('PWM_SESSAO_MAX_MS = 60000',pwm)
        self.assertIn('prazoPwmExpirado(59990, UINT32_MAX - 9)',pwm)
        slider=(new/'slider_pca.h').read_text(encoding='utf-8')
        self.assertIn('velocidade<1 || velocidade>10',slider)
        self.assertIn('sliderIntervaloMs=intervaloVelocidadeSlider(velocidade)',slider)
        self.assertIn('agora-sliderUltimoPasso)<sliderIntervaloMs',slider)
        self.assertIn('SLIDER_WATCHDOG_MS=1000',slider)
        self.assertNotIn('pwmInicioSessao=',slider)

    def test_editor_starts_virtual_and_only_manual_update_can_send(self):
        root=Path(__file__).resolve().parents[1]/'painel_robertao/web'
        html=(root/'index.html').read_text(encoding='utf-8')
        self.assertIn('id="editor-live" type="checkbox">',html)
        app=(root/'app.js').read_text(encoding='utf-8');slider=(root/'slider_pca.js').read_text(encoding='utf-8')
        self.assertEqual(app.count('requestEditorJoint('),1)
        self.assertIn("j.device==='cabeca'&&$('unified-live').checked",app)
        for name in ['function reset()', 'async function loadRecord(', "action('play',async()=>"]:
            fragment=app.split(name)[1].split('\n')[0]
            self.assertIn('leaveEditorPhysical()',fragment)
            self.assertNotIn('requestEditorJoint(',fragment)
        self.assertIn('renderJoints();draw(state.pose);',slider)
        self.assertIn('"[data-physical-joint]"',slider)

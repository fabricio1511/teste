"""Vertical calibrado e migracao GPIO33; nenhum dispositivo real e acionado."""
import json,unittest
from pathlib import Path
from painel_robertao.catalogo import HEAD_VERTICAL_MAPPING,BY_ID
from painel_robertao.unificado import VERTICAL_VERSION,head_ids
import test_unificado_calibracao as fixture
import test_controle_navegador as browser

class VerticalProtocol(unittest.TestCase):
    def setUp(self):
        f=fixture.UnifiedTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        f.d.update(firmware=VERTICAL_VERSION,seguranca=dict(api=2,contato=True,wifi=True,prazo=True,sem_prazo=False))
        f.d['unificado'].update(api=7,mapa=HEAD_VERTICAL_MAPPING)
    def posts(self):return [c.args[2] for c in self.f.tx.call_args_list if len(c.args)>2]
    def enable(self):return self.f.control.control('habilitar',boot=42,session=0,confirmed=True)
    def test_eighteen_calibrations_use_same_session_and_only_new_initial60(self):
        r=self.enable();p=self.posts()[-1]
        self.assertTrue(r['can_control_head_unified']);self.assertEqual(len(head_ids(VERTICAL_VERSION)),18)
        self.assertEqual(len([k for k in p if k.startswith('lo_')]),18)
        self.assertEqual((p['lo_17'],p['hi_17'],p['in_17']),(0,120,60))
        self.assertEqual((p['lo_4'],p['hi_4'],p['in_4']),(84,105,84))
        self.assertEqual((p['lo_15'],p['hi_15'],p['in_15']),(115,160,125))
        self.assertFalse(any(k.startswith('t_') for k in p))
    def test_vertical_full_calibrated_range_shared_speed_and_invalid_batch_atomic(self):
        self.enable()
        for v in [0,60,120]:
            self.f.control.control('alvos',{'pescoco_v':v,'testa_e':90},speed=180,boot=42,session=1)
            p=self.posts()[-1];self.assertEqual((p['t_17'],p['t_4'],p['velocidade']),(v,90,180))
        n=len(self.posts())
        with self.assertRaises(ValueError):self.f.control.control('alvos',{'pescoco_v':121,'testa_e':90},boot=42,session=1)
        self.assertEqual(len(self.posts()),n)
    def test_new_version_rejects_old_map_before_any_post(self):
        self.f.d['unificado']['mapa']=fixture.HEAD_RUNTIME_MAPPING
        with self.assertRaises(ValueError):self.enable()
        self.assertEqual(self.posts(),[])
    def test_remapped_hardware_gate_blocks_legacy_even_if_old_manual_approval_remains(self):
        d=json.loads(self.f.cfg.read_text());d['bloqueio_migracao_vertical_ch10']=True;self.f.cfg.write_text(json.dumps(d))
        self.f.d['firmware']=fixture.VERSION;self.f.d['unificado'].update(api=3,mapa=fixture.HEAD_RUNTIME_MAPPING)
        with self.assertRaises(ValueError):self.enable()
        self.assertEqual(self.posts(),[])
        self.f.hw.observe_unified_ack(self.f.d)
        self.assertFalse(self.f.hw.snapshot()['can_control_head_unified'])
    def test_indefinite_global_policy_supported_without_new_vertical_timer(self):
        self.f.control.control('seguranca',boot=42,session=0,safety=dict(contato=False,wifi=False,prazo=False,ttl_s=-1))
        p=self.posts()[-1];self.assertEqual(p['excecao_s'],4294967295)
        self.assertFalse(any(k.startswith(('lo_','hi_','in_','t_')) for k in p))
    def test_calibrated_catalog_signal_map_and_legacy_ids_unchanged(self):
        v=BY_ID['cabeca.pescoco_v'];self.assertEqual((v['physical_channel'],v['min'],v['max'],v['rest']),('CH10',0,120,60))
        self.assertTrue(v['simulation_enabled']);self.assertEqual(BY_ID['cabeca.testa_e']['physical_channel'],'GPIO33')
        self.assertEqual(len(head_ids(fixture.VERSION)),17)
        self.assertEqual(HEAD_VERTICAL_MAPPING['pescoco_v']['canal_pca'],10)
    def test_firmware_vertical_pca_and_left_brow_gpio_are_distinct_and_boot_has_no_attach(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_27_VERTICAL10_2026_11_23'
        main=(root/(root.name+'.ino')).read_text();uni=(root/'unificado.h').read_text();maint=(root/'manutencao.h').read_text()
        self.assertIn('CANAL_CABECA_VERTICAL_PCA=10',main);self.assertIn('GPIO_TESTA_ESQUERDA=33',main)
        self.assertIn('if(indice==TESTA_ESQ)',main);self.assertIn('driverTestaEsquerda.writeMicroseconds',main)
        self.assertIn('pwm.writeMicroseconds(CANAL_CABECA_VERTICAL_PCA,anguloParaMicros(v))',uni)
        self.assertIn('UNI_COUNT=18',uni);self.assertNotIn('<17',uni)
        self.assertIn('driverTestaEsquerda.detach()',maint);self.assertIn('pinMode(GPIO_TESTA_ESQUERDA,OUTPUT)',maint)
        boot=main.split('void setup() {')[1].split('void loop() {')[0]
        self.assertNotIn('.attach(',boot);self.assertNotIn('Wire.begin',boot)
        self.assertIn('if(!atuadoresHabilitados || otaEmAndamento)ArduinoOTA.handle()',main)
    def test_existing_all_member_ota_boot_does_not_require_usb_or_pca(self):
        root=Path(__file__).resolve().parents[1]/'firmware'
        for side,name in [('ESQUERDO','V7_3'),('DIREITO','V6_2')]:
            folder=next((root/'bracos').glob('ROBERTAO_BRACO_'+side+'_'+name+'_LIMITES_2026_11_23'))
            s=(folder/'executor_braco.h').read_text();boot=s.split('void iniciarBraco(){')[1].split('void cicloBraco')[0]
            self.assertNotIn('Wire.begin(',boot);self.assertIn('ArduinoOTA.setPassword',boot)
            self.assertIn('if(!armArmed||armOta)ArduinoOTA.handle()',s)
        folder=root/'tronco/ROBERTAO_TRONCO_V6_6_LIMITES_2026_11_23';s=(folder/(folder.name+'.ino')).read_text()
        boot=s.split('void setup() {')[1].split('void loop() {')[0]
        self.assertNotIn('Wire.begin(',boot);self.assertIn('prepararOTA()',boot);self.assertIn('bloquearOE()',boot)

@unittest.skipIf(browser.MiniRacer is None,'V8 indisponivel')
class VerticalBrowser(unittest.TestCase):
    def test_slider_uses_same_head_queue_and_speed_without_separate_session(self):
        f=browser.BrowserControl();f.setUp();self.addCleanup(f.doCleanups);js=f.js
        js.eval('result.head.firmware='+json.dumps(VERTICAL_VERSION)+';result.head.unificado.api=7;result.head.unificado.mapa='+json.dumps(HEAD_VERTICAL_MAPPING)+';paintUnified(result);')
        js.eval('const verticalSlider=new Node();verticalSlider.dataset.physicalJoint="cabeca.pescoco_v";document.querySelectorAll=s=>s==="[data-physical-joint]"?[verticalSlider]:[];')
        f.enable()
        self.assertFalse(js.eval('verticalSlider.disabled'))
        js.eval('nodes["unified-speed"].value="180";queueUnified("cabeca.pescoco_v",120);')
        f.run_async('unifiedPump()')
        self.assertEqual(js.eval('sent.at(-1).targets.pescoco_v'),120);self.assertEqual(js.eval('sent.at(-1).speed'),180)
        self.assertTrue(js.eval('unifiedContact'))
        js.eval('delete result.head.unificado.mapa.pescoco_v;paintUnified(result);')
        self.assertTrue(js.eval('verticalSlider.disabled'))

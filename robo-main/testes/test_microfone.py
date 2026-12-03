"""Microfone integrado: PCM sintetico e transporte simulado, sem gravacao real."""
import copy,io,json,tempfile,unittest,wave
from array import array
from pathlib import Path
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.hardware import HardwareDiagnostic
from painel_robertao.microfone import Microphone
from painel_robertao.unificado import AUDIO_VERSION
import test_controle_navegador as browser

class MicrophoneTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.path=self.root/'hardware.json';self.cfg=dict(url='http://192.168.3.107',token='unit-test-private-token-'*3,liberar_microfone=True);self.path.write_text(json.dumps(self.cfg))
        self.d=dict(firmware=AUDIO_VERSION,mac='F4:2D:C9:71:87:5C',mic_api=1,boot_id=42,ultimo_comando=0,sessao=0,ativo=False,inicializado=False,modo='off',frequencia_hz=16000,canais=1,bits_pcm=16,bclk_gpio=18,ws_gpio=19,sd_gpio=34,canal_i2s='left')
        def tx(cfg,path,data=None):
            if path not in {'/api/audio/status','/api/audio/controle'}:raise AssertionError('Servo endpoint forbidden')
            if data:self.d.update(ultimo_comando=data['comando_id'],sessao=self.d['sessao']+1,ativo=data['acao']!='parar',inicializado=True,modo='off' if data['acao']=='parar' else data['acao'])
            return copy.deepcopy(self.d)
        self.tx=Mock(side_effect=tx);self.hw=HardwareDiagnostic(self.path,self.tx);self.mic=Microphone(self.hw)
    def posts(self):return [c.args[2] for c in self.tx.call_args_list if len(c.args)>2]
    def command(self,action):return self.mic.control(action,boot=42,confirmed=True)
    def test_connect_and_status_do_not_start_capture_or_call_servos(self):
        self.mic.refresh();self.assertEqual(self.posts(),[]);self.assertFalse(self.d['ativo']);self.assertNotIn(self.cfg['token'],json.dumps(self.mic.snapshot()))
    def test_diagnostic_pcm_rms_and_wav_match_existing_format(self):
        self.command('diagnostico');pcm=array('h',[4000,-4000]*2048).tobytes();self.mic.ingest(pcm,'42:1')
        d=self.mic.snapshot()['diagnostic'];self.assertEqual((d['posts'],d['rms'],d['peak']),(1,4000,4000))
        with wave.open(io.BytesIO(self.mic.wav())) as w:
            self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes()),(1,2,16000,4096));self.assertEqual(w.readframes(4096),pcm)
        self.assertTrue(all(c.args[1].startswith('/api/audio/') for c in self.tx.call_args_list))
    def test_buffer_bounded_to_ten_seconds_stop_rejects_late_data_and_new_run_clears(self):
        self.command('diagnostico')
        for _ in range(50):self.mic.ingest(bytes(8192),'42:1')
        self.assertEqual(len(self.mic.pcm),320000);self.command('parar')
        with self.assertRaises(ValueError):self.mic.ingest(bytes(8192),'42:1')
        self.assertEqual(len(self.mic.pcm),320000);self.command('diagnostico');self.assertEqual(len(self.mic.pcm),0)
        with self.assertRaises(ValueError):self.mic.ingest(bytes(8192),'42:1')
        self.mic.ingest(bytes(8192),'42:3')
    def test_wrong_model_pin_or_format_fails_before_any_control_post(self):
        for key,value in [('firmware','V5.27'),('bclk_gpio',26),('ws_gpio',25),('sd_gpio',33),('canal_i2s','right'),('frequencia_hz',44100),('mac','00:00:00:00:00:00')]:
            old=self.d[key];self.d[key]=value
            with self.assertRaises(ValueError):self.command('diagnostico')
            self.d[key]=old
        self.assertEqual(self.posts(),[])
    def test_lost_control_ack_is_not_retried_or_adopted_and_error_is_sanitized(self):
        old=self.tx.side_effect
        def fail(c,p,data=None):
            if data:raise TimeoutError(self.cfg['token'])
            return old(c,p,data)
        self.tx.side_effect=fail
        with self.assertRaises(ValueError) as e:self.command('diagnostico')
        self.assertEqual(len(self.posts()),1);self.assertNotIn(self.cfg['token'],str(e.exception));self.assertIsNone(self.mic.expected_run)
    def test_bad_bytes_or_run_never_change_buffer_conversation_has_no_diagnostic_sink(self):
        self.command('diagnostico')
        for data,run in [(b'','42:1'),(b'x','42:1'),(bytes(8194),'42:1'),(bytes(2),'41:1')]:
            with self.assertRaises(ValueError):self.mic.ingest(data,run)
        self.assertEqual(len(self.mic.pcm),0);self.command('conversa')
        with self.assertRaises(ValueError):self.mic.ingest(bytes(2),'42:2')
        self.assertTrue(self.d['ativo']);self.assertEqual(self.d['modo'],'conversa')
    def test_routes_csrf_local_control_token_origin_size_and_no_conversation_routes(self):
        app=FastAPI();services=registrar_painel(app,db_path=self.root/'panel.sqlite3');mic=services['microphone'];mic.hardware.config_path=self.path;mic.hardware.transport=self.tx
        with TestClient(app,client=('127.0.0.1',1000)) as operator:
            body=dict(action='diagnostico',boot=42,confirmed=True);base='/painel/api/v1/microphone'
            self.assertEqual(operator.post(base+'/control',json=body).status_code,403)
            csrf={'x-painel-csrf':operator.get('/painel/api/v1/session').json()['csrf']}
            self.assertEqual(operator.post(base+'/control',json=body,headers=csrf).status_code,200)
            self.assertEqual(operator.post('/audio_diagnostico',content=bytes(2)).status_code,403)
        with TestClient(app,client=('192.168.3.107',1000)) as esp:
            self.assertEqual(esp.post('/audio_diagnostico',content=bytes(2)).status_code,401)
            headers={'x-robertao-token':self.cfg['token'],'x-robertao-audio-run':'42:1'}
            self.assertEqual(esp.post('/audio_diagnostico',content=bytes(8194),headers=headers).status_code,413)
            r=esp.post('/audio_diagnostico',content=bytes(8192),headers=headers);self.assertEqual(r.status_code,200);self.assertTrue(r.json()['diagnostic_only'])
        self.assertNotIn('/audio_chunk',app.openapi()['paths'])
    def test_head_eighteen_axis_protocol_still_works_on_audio_version(self):
        from test_vertical_ch10 import VerticalProtocol
        f=VerticalProtocol();f.setUp();self.addCleanup(f.doCleanups);f.f.d['firmware']=AUDIO_VERSION
        r=f.enable();self.assertTrue(r['can_control_head_unified']);self.assertEqual(f.posts()[-1]['in_17'],60)
        f.f.control.control('alvos',{'pescoco_v':120},speed=180,boot=42,session=1);self.assertEqual(f.posts()[-1]['t_17'],120)
    def test_reboot_closes_diagnostic_run_and_cannot_accept_stale_frames(self):
        self.command('diagnostico');self.mic.ingest(bytes(8192),'42:1')
        self.d.update(boot_id=43,sessao=0,ultimo_comando=0,ativo=False,modo='off',inicializado=False)
        self.mic.refresh();self.assertIsNone(self.mic.expected_run)
        with self.assertRaises(ValueError):self.mic.ingest(bytes(8192),'42:1')
        self.assertEqual(len(self.mic.pcm),8192)
    def test_repin_version_requires_its_own_pins(self):
        from painel_robertao.unificado import AUDIO_REPIN_VERSION,head_mapping,head_ids
        self.d.update(firmware=AUDIO_REPIN_VERSION)
        with self.assertRaises(ValueError):self.mic.validate(self.d)
        self.d.update(bclk_gpio=13,ws_gpio=14,sd_gpio=27)
        self.mic.validate(self.d)
        self.assertEqual(head_mapping(AUDIO_REPIN_VERSION),head_mapping(AUDIO_VERSION))
        self.assertEqual(head_ids(AUDIO_REPIN_VERSION),head_ids(AUDIO_VERSION))
        self.command('diagnostico');self.assertTrue(self.d['ativo'])
    def test_repin_removes_button_pin_setup_and_polling(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_29_MIC131427_2026_11_23'
        main=(root/(root.name+'.ino')).read_text();header=(root/'microfone_inmp441.h').read_text()
        self.assertNotIn('pinMode(b.pino, INPUT_PULLUP)',main)
        self.assertNotIn('pressionado(botoes[',main)
        self.assertIn('MIC_BCLK=13,MIC_WS=14,MIC_SD=27',header)
        for pin,value in [('bclk',13),('ws',14),('sd',27)]:
            self.assertIn(pin+'_gpio\\\":'+str(value),header)
    def test_firmware_boot_ota_and_fixed_pins_no_physical_calls_in_microphone_header(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_28_INMP441_2026_11_23'
        s=(root/'microfone_inmp441.h').read_text();main=(root/(root.name+'.ino')).read_text()
        for forbidden in ['Wire.begin','pwm.set','uniWrite(','driverTesta','driverCabeca']:self.assertNotIn(forbidden,s)
        boot=main.split('void setup() {')[1].split('void loop() {')[0];self.assertNotIn('inicializarMicrofone()',boot)
        self.assertIn('microfonePararOta();',main);self.assertIn('I2S_SLOT_MODE_STEREO',s);self.assertIn('micRaw[i*2]>>16',s)
        self.assertIn('xQueueCreate(16',s);self.assertIn('http.setTimeout(600)',s)

@unittest.skipIf(browser.MiniRacer is None,'V8 indisponivel')
class MicrophoneBrowser(unittest.TestCase):
    def test_only_explicit_audio_buttons_send_audio_commands_no_servo_requests(self):
        f=browser.BrowserControl();f.setUp();self.addCleanup(f.doCleanups);js=f.js
        js.eval('''const audioSent=[];const audioResult={microphone:{state:'connected',boot_id:42,ativo:false,modo:'off'},diagnostic:{buffer_bytes:0,posts:0}};api=async(path,opts={})=>{if(!path.startsWith('/microphone/'))throw Error('Servo/brain request forbidden');if(opts.body){const b=JSON.parse(opts.body);audioSent.push(b);audioResult.microphone.ativo=b.action!=='parar';audioResult.microphone.modo=b.action==='parar'?'off':b.action;}return audioResult;};callbacks.length=0;''')
        js.eval((Path(__file__).resolve().parents[1]/'painel_robertao/web/microfone.js').read_text())
        js.eval('for(const fn of callbacks)fn();');js.eval('Promise.resolve()').get(timeout=3)
        self.assertEqual(js.eval('audioSent.length'),0)
        f.run_async('nodes["mic-test"].onclick()');self.assertEqual(js.eval('audioSent[0].action'),'diagnostico')
        f.run_async('nodes["mic-stop"].onclick()');self.assertEqual(js.eval('audioSent[1].action'),'parar')
        self.assertEqual(js.eval('sent.length'),0)

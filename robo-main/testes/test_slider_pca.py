"""Slider fisico com executor simulado; nenhum pacote enviado a hardware."""
import json,re,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.hardware import HardwareDiagnostic
from painel_robertao.slider_pca import target_slider
from painel_robertao.bancada_pca import PCA_JOINT_IDS
from painel_robertao.catalogo import BY_ID


class SliderPCA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'config.json'
        self.config={'url':'http://192.168.3.107','token':'x'*32,'liberar_pwm_cabeca':True,
                     'liberar_bancada_cabeca':True,'liberar_slider_cabeca':True,'bloqueio_incidente_mandibula':True}
        self.save()
        pose={id:BY_ID['cabeca.'+id]['rest'] for id in PCA_JOINT_IDS}
        limits={id:{'min':BY_ID['cabeca.'+id]['min'],'max':BY_ID['cabeca.'+id]['max'],'neutro':BY_ID['cabeca.'+id]['rest']} for id in PCA_JOINT_IDS}
        self.device={'firmware':'V5.14-SLIDER-PCA-2026-11-16','mac':'F4:2D:C9:71:87:5C',
                     'pwm_api':1,'manual_api':3,'slider_api':1,'mandibula_bloqueada':True,'armado':False,
                     'atuadores_habilitados':True,'boot_id':42,'sessao_pwm':3,'ultimo_comando':0,
                     'manual_eixo':'nenhum','posicoes_comandadas':dict(pose),'alvos':dict(pose),'limites_pca':limits}
        def transport(cfg,path,data=None):
            if data:
                self.assertEqual(path,'/api/bancada/pca/slider')
                self.device['ultimo_comando']=data['comando_id'];self.device['manual_eixo']=data['eixo']
                self.device['alvos'][data['eixo']]=data['angulo']
            return json.loads(json.dumps(self.device))
        self.transport=Mock(side_effect=transport);self.hw=HardwareDiagnostic(self.path,self.transport)

    def save(self):self.path.write_text(json.dumps(self.config),encoding='utf-8')
    def tearDown(self):self.temp.cleanup()
    def writes(self):return [c.args[2] for c in self.transport.call_args_list if len(c.args)==3]
    def target(self,joint='olho_d_h',angle=103,boot=42,session=3):return target_slider(self.hw,joint,angle,boot,session)

    def test_all15_original_boundaries_are_inclusive(self):
        for id in PCA_JOINT_IDS:
            self.device['manual_eixo']='nenhum'
            for angle in [BY_ID['cabeca.'+id]['min'],BY_ID['cabeca.'+id]['max']]:
                self.target(id,angle)
                self.assertEqual(self.writes()[-1]['angulo'],angle)
                self.assertEqual(self.device['posicoes_comandadas'][id],BY_ID['cabeca.'+id]['rest'])

    def test_outside_bounds_and_external_joints_rejected_before_transport(self):
        for j,a in [('olho_e_v',116),('labio',4),('palpebra_sup_e',151),('mandibula',125),('pescoco_h',90),('unknown',1),('labio',True),('labio',6.0)]:
            with self.assertRaises(ValueError):self.target(j,a)
        self.transport.assert_not_called()

    def test_separate_permission_required(self):
        self.config['liberar_slider_cabeca']=False;self.save()
        with self.assertRaises(ValueError):self.target()
        self.transport.assert_not_called()

    def test_old_firmware_or_missing_capability_cannot_use_full_range(self):
        for version,api in [('V5.13-BANCADA-PCA-2026-11-16',2),('V5.14-SLIDER-PCA-2026-11-16',2)]:
            self.device.update(firmware=version,manual_api=api)
            with self.assertRaises(ValueError):self.target()
        self.assertEqual(self.writes(),[])

    def test_mismatched_catalog_is_blocked(self):
        self.device['limites_pca']['olho_d_h']['max']=104
        with self.assertRaises(ValueError):self.target()
        self.assertEqual(self.writes(),[])

    def test_stale_boot_session_axis_and_disarmed_rejected(self):
        for boot,session in [(41,3),(42,2),(True,3)]:
            with self.assertRaises(ValueError):self.target(boot=boot,session=session)
        self.device['manual_eixo']='olho_e_h'
        with self.assertRaises(ValueError):self.target()
        self.device.update(manual_eixo='nenhum',atuadores_habilitados=False)
        with self.assertRaises(ValueError):self.target()
        self.assertEqual(self.writes(),[])

    def test_keepalive_new_sequence_no_motion_queue(self):
        self.target();self.target();self.target(angle=67)
        self.assertEqual([x['comando_id'] for x in self.writes()],[1,2,3])
        self.assertEqual(self.device['alvos']['olho_d_h'],67)
        self.assertEqual(self.device['posicoes_comandadas']['olho_d_h'],85)

    def test_uncertain_delivery_is_not_retried(self):
        original=self.transport.side_effect
        def timeout(cfg,path,data=None):
            if data:raise TimeoutError()
            return original(cfg,path,data)
        self.transport.side_effect=timeout
        with self.assertRaises(ValueError):self.target()
        self.assertEqual(len(self.writes()),1)

    def test_route_strict_schema_csrf_and_origin(self):
        app=FastAPI();panel=registrar_painel(app,db_path=Path(self.temp.name)/'db.sqlite3')
        panel['hardware'].config_path=self.path;panel['hardware'].transport=self.transport
        with TestClient(app,client=('192.168.3.10',123)) as client:
            url='/painel/api/v1/hardware/head/pca/slider';csrf=client.get('/painel/api/v1/session').json()['csrf'];headers={'x-painel-csrf':csrf}
            body={'joint':'olho_d_h','angle':103,'boot_id':42,'session':3,'confirmation':'SLIDER_PCA_LIMITES_CODIGO'}
            self.assertEqual(client.post(url,json=body).status_code,403)
            self.assertEqual(client.post(url,json=body,headers={**headers,'origin':'https://example.com'}).status_code,403)
            for change in [{'angle':True},{'angle':90.5},{'joint':'mandibula'},{'extra':1}]:
                self.assertEqual(client.post(url,json={**body,**change},headers=headers).status_code,422)
            self.assertEqual(client.post(url,json=body,headers=headers).status_code,200)
        self.assertEqual(len(self.writes()),1)


class SliderFirmware(unittest.TestCase):
    def test_calibration_original_table_and_constants_preserved(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca'
        old=root/'ROBERTAO_CABECA_V5_13_BANCADA_PCA_2026_11_16';new=root/'ROBERTAO_CABECA_V5_14_SLIDER_PCA_2026_11_16'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8');b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for c in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):self.assertIn(c,b)
        pattern=r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};'
        self.assertEqual(re.search(pattern,a,re.S).group(),re.search(pattern,b,re.S).group())
        self.assertEqual((old/'bancada_h_limites.h').read_bytes(),(new/'bancada_h_limites.h').read_bytes())

    def test_slider_isolated_with_local_watchdog_and_no_session_renewal(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_14_SLIDER_PCA_2026_11_16'
        slider=(root/'slider_pca.h').read_text(encoding='utf-8');ino=(root/(root.name+'.ino')).read_text(encoding='utf-8')
        self.assertIn('proximoPassoSlider(atual,alvo)',slider)
        self.assertIn('if(uint32_t(agora-sliderUltimoPasso)<SLIDER_PASSO_MS)return;',slider)
        self.assertIn('desabilitarPwmCabeca();',slider)
        self.assertNotIn('pwmInicioSessao=',slider);self.assertNotIn('pwmInicioSessao =',slider)
        self.assertIn('if (sliderPcaAtivo) { cuidarSliderPca(agora); return; }',ino)
        self.assertIn('i == MANDIBULA && BLOQUEAR_MANDIBULA_POR_INCIDENTE',ino)
        self.assertIn('trackingArmado || sliderPcaAtivo ||',(root/'bancada_h.h').read_text(encoding='utf-8'))

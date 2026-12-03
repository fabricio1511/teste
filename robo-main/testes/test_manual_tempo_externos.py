"""Seletor de tempo e servos externos com transporte falso."""
import json,re,unittest
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
import test_slider_pca as slider_tests
from painel_robertao.api import registrar_painel
from painel_robertao.externos_manuais import control_external,EXTERNALS_V516 as EXTERNALS


class ManualTempo(slider_tests.SliderPCA):
    def setUp(self):
        super().setUp()
        self.config.update(liberar_editor_direto=True,liberar_externos_bancada=True);self.save()
        self.device.update(firmware='V5.16-MANUAL-TEMPO-2026-11-16',pwm_api=2,manual_api=5,slider_api=3,
                           sessao_max_ms=60000,velocidade_min=1,velocidade_max=10,
                           duracoes_permitidas_s=[15,30,60,120,300],externos_manual_api=1,
                           externo_manual='nenhum',manutencao=False,pca_inicializada=True,
                           externos={k:{**v,'ativo':False,'atual_comandado':v['inicial'],'alvo':v['inicial']} for k,v in EXTERNALS.items()})
        original=self.transport.side_effect
        def transport(cfg,path,data=None):
            if data and path=='/api/servos/controle':
                self.device['ultimo_comando']=data['comando_id']
                if data['acao']=='habilitar':self.device.update(atuadores_habilitados=True,manutencao=False,sessao_max_ms=data.get('duracao_s',60)*1000)
                return json.loads(json.dumps(self.device))
            if data and path=='/api/externos/controle':
                s=self.device['externos'][data['eixo']];self.device['ultimo_comando']=data['comando_id']
                if data['acao']=='habilitar':
                    self.device.update(atuadores_habilitados=True,manutencao=False,externo_manual=data['eixo'],sessao_pwm=self.device['sessao_pwm']+1,pca_inicializada=False)
                    s.update(ativo=True,atual_comandado=data['angulo'],alvo=data['angulo'])
                elif data['acao']=='alvo':s['alvo']=data['angulo']
                else:self.device.update(atuadores_habilitados=False,manutencao=True,externo_manual='nenhum');s['ativo']=False
                return json.loads(json.dumps(self.device))
            return original(cfg,path,data)
        self.transport.side_effect=transport

    def idle(self):self.device.update(atuadores_habilitados=False,manutencao=True,pca_inicializada=False)
    def external(self,axis='mandibula',action='habilitar',angle=180,**kwargs):
        return control_external(self.hw,axis,action,angle,kwargs.get('boot',42),kwargs.get('session',self.device['sessao_pwm']),kwargs.get('speed',5),kwargs.get('duration',60),kwargs.get('confirmation','EXTERNO_INICIAL_CONFERIDO' if action=='habilitar' else 'EXTERNO_MANUAL_UM_EIXO'))

    def test_each_enable_duration_is_forwarded_once(self):
        for seconds in [15,30,60,120,300]:
            self.idle();self.hw.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS',seconds)
            self.assertEqual(self.writes()[-1]['duracao_s'],seconds)
            self.assertEqual(self.hw.snapshot()['head']['sessao_max_ms'],seconds*1000)

    def test_invalid_duration_never_reaches_network(self):
        for seconds in [0,14,16,301,True,60.0]:
            with self.assertRaises(ValueError):self.hw.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS',seconds)
        self.transport.assert_not_called()

    def test_old_firmware_cannot_ignore_time_selector(self):
        self.device.update(firmware='V5.15-EDITOR-60S-2026-11-16',pwm_api=1,manual_api=4,slider_api=2)
        with self.assertRaises(ValueError):self.hw.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS',300)
        self.assertEqual(self.writes(),[])

    def test_jaw_initial_must_be_open_and_explicit(self):
        self.idle()
        for angle in [125,160,179]:
            with self.assertRaises(ValueError):self.external(angle=angle)
        self.assertEqual(self.writes(),[])
        result=self.external()
        self.assertTrue(result['head']['externos']['mandibula']['ativo'])
        self.assertEqual(self.writes()[-1]['angulo'],180)
        self.assertEqual(self.writes()[-1]['eixo'],'mandibula')
        self.assertFalse(result['head']['pca_inicializada'])

    def test_external_target_does_not_jump_or_reenable(self):
        self.idle();self.external();self.external(action='alvo',angle=125,speed=1)
        self.assertEqual(self.device['externos']['mandibula']['alvo'],125)
        self.assertEqual(self.device['externos']['mandibula']['atual_comandado'],180)
        self.assertEqual([x['acao'] for x in self.writes()],['habilitar','alvo'])

    def test_external_requires_pca_session_off(self):
        with self.assertRaises(ValueError):self.external()
        self.assertEqual(self.writes(),[])

    def test_pca_commands_are_blocked_during_external_session(self):
        self.idle();result=self.external()
        self.assertFalse(result['can_control_head_pwm']);self.assertFalse(result['can_control_head_slider'])
        with self.assertRaises(ValueError):self.hw.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertEqual(len(self.writes()),1)

    def test_rotation_test_only_and_vertical_rejected(self):
        self.idle();self.external(axis='pescoco_h',angle=90)
        self.external(axis='pescoco_h',action='alvo',angle=88)
        for angle in [20,87,91]:
            with self.assertRaises(ValueError):self.external(axis='pescoco_h',action='alvo',angle=angle)
        with self.assertRaises(ValueError):self.external(axis='pescoco_v',angle=90)
        self.assertEqual(len(self.writes()),2)

    def test_external_permissions_identity_and_metadata(self):
        self.idle();self.config['liberar_externos_bancada']=False;self.save()
        with self.assertRaises(ValueError):self.external()
        self.transport.assert_not_called()
        self.config['liberar_externos_bancada']=True;self.save()
        self.device['externos']['mandibula']['gpio']=26
        with self.assertRaises(ValueError):self.external()
        self.assertEqual(self.writes(),[])

    def test_external_stale_session_wrong_axis_and_stop(self):
        self.idle();self.external()
        with self.assertRaises(ValueError):self.external(action='alvo',angle=170,session=1)
        with self.assertRaises(ValueError):self.external(axis='pescoco_h',action='alvo',angle=89)
        result=self.external(action='desabilitar')
        self.assertFalse(result['head']['externos']['mandibula']['ativo'])
        self.assertEqual(len(self.writes()),2)

    def test_external_uncertain_delivery_not_retried(self):
        self.idle();original=self.transport.side_effect
        def timeout(cfg,path,data=None):
            if data:raise TimeoutError()
            return original(cfg,path,data)
        self.transport.side_effect=timeout
        with self.assertRaises(ValueError):self.external()
        self.assertEqual(len(self.writes()),1)

    def test_external_and_duration_routes_strict_schema_and_csrf(self):
        self.idle();app=FastAPI();panel=registrar_painel(app,db_path=Path(self.temp.name)/'manual.sqlite3')
        panel['hardware'].config_path=self.path;panel['hardware'].transport=self.transport
        with TestClient(app,client=('192.168.3.10',123)) as client:
            csrf=client.get('/painel/api/v1/session').json()['csrf'];headers={'x-painel-csrf':csrf}
            url='/painel/api/v1/hardware/head/external';body={'axis':'mandibula','action':'habilitar','angle':180,'boot_id':42,'session':3,'speed':5,'duration_s':60,'confirmation':'EXTERNO_INICIAL_CONFERIDO'}
            self.assertEqual(client.post(url,json=body).status_code,403)
            for change in [{'axis':'pescoco_v'},{'angle':True},{'duration_s':0},{'duration_s':60.0},{'extra':1}]:
                self.assertEqual(client.post(url,json={**body,**change},headers=headers).status_code,422)
            self.assertEqual(client.post(url,json=body,headers=headers).status_code,200)


class FirmwareManualTempo(unittest.TestCase):
    def test_original_calibrations_and_automatic_jaw_block_retained(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca';old=root/'ROBERTAO_CABECA_V5_15_EDITOR_60S_2026_11_16';new=root/'ROBERTAO_CABECA_V5_16_MANUAL_TEMPO_2026_11_16'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8');b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for c in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):self.assertIn(c,b)
        self.assertIn('externoManualIndice>=0) return;',b)
        ext=(new/'externos_bancada.h').read_text(encoding='utf-8')
        self.assertIn('angulo!=uint32_t(inicialManualExterno(indice))',ext)
        self.assertIn('pcaRiscoResidual',ext)
        self.assertIn('s.atual=proximoPassoSlider(s.atual,s.alvo)',ext)
        self.assertIn('agora-externoManualContato)>=1000',ext)
        self.assertNotIn('Wire.begin',ext);self.assertNotIn('ativarAtuadoresConferidos()',ext)
        pwm=(new/'servos_pwm.h').read_text(encoding='utf-8')
        self.assertIn('desabilitarPwmCabeca(!eraExterno)',pwm)
        self.assertIn('pwmDuracaoSessaoMs=duracaoS*1000',pwm)
        self.assertIn('pwmCanaisOff==16)pcaRiscoResidual=false',pwm)
        self.assertIn('prazoPwmExpirado(agora, pwmInicioSessao, pwmDuracaoSessaoMs)',pwm)

"""Bancada fisica com transporte falso; nenhum dispositivo real acessado."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.bancada_h import step_eye
from painel_robertao.hardware import HardwareDiagnostic


class BancadaH(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'config.json'
        self.config={'url':'http://192.168.3.107','token':'x'*32,
                     'liberar_pwm_cabeca':True,'liberar_bancada_olhos_h':True}
        self.save_config()
        self.device={'firmware':'V5.12-BANCADA-H-2026-11-16','mac':'F4:2D:C9:71:87:5C',
                     'pwm_api':1,'manual_api':1,'boot_id':555,'ultimo_comando':3,'sessao_pwm':2,
                     'atuadores_habilitados':True,'armado':False,'manual_eixo':'nenhum',
                     'posicoes_comandadas':{'olho_d_h':85,'olho_e_h':70},
                     'alvos':{'olho_d_h':85,'olho_e_h':70}}
        def transport(config,path,data=None):
            if data:
                self.assertEqual(path,'/api/bancada/h/alvo')
                self.assertEqual(data['comando_id'],self.device['ultimo_comando']+1)
                self.device['ultimo_comando']=data['comando_id']
                self.device['manual_eixo']=data['eixo']
                self.device['posicoes_comandadas'][data['eixo']]=data['angulo']
                self.device['alvos'][data['eixo']]=data['angulo']
            return json.loads(json.dumps(self.device))
        self.transport=Mock(side_effect=transport)
        self.hardware=HardwareDiagnostic(self.path,self.transport)

    def save_config(self):
        self.path.write_text(json.dumps(self.config),encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def writes(self):
        return [c.args[2] for c in self.transport.call_args_list if len(c.args)==3]

    def test_single_step_and_original_centers(self):
        result=step_eye(self.hardware,'olho_d_h',1)
        self.assertEqual(result['head']['posicoes_comandadas'],{'olho_d_h':86,'olho_e_h':70})
        self.assertEqual(self.writes()[0],{'eixo':'olho_d_h','angulo':86,'boot_id':555,
            'sessao_pwm':2,'comando_id':4,'confirmacao':'BANCADA_H_UM_EIXO'})

    def test_edges_and_one_axis_reservation(self):
        step_eye(self.hardware,'olho_d_h',1)
        step_eye(self.hardware,'olho_d_h',1)
        for joint,step in [('olho_d_h',1),('olho_e_h',1)]:
            with self.assertRaises(ValueError):step_eye(self.hardware,joint,step)
        self.assertEqual(len(self.writes()),2)
        step_eye(self.hardware,'olho_d_h',-1)
        self.assertEqual(self.device['posicoes_comandadas']['olho_d_h'],86)

    def test_left_lower_bound(self):
        step_eye(self.hardware,'olho_e_h',-1)
        step_eye(self.hardware,'olho_e_h',-1)
        with self.assertRaises(ValueError):step_eye(self.hardware,'olho_e_h',-1)
        self.assertEqual(self.device['posicoes_comandadas']['olho_e_h'],68)

    def test_separate_permission_required_before_network(self):
        self.config['liberar_bancada_olhos_h']=False;self.save_config()
        with self.assertRaises(ValueError):step_eye(self.hardware,'olho_d_h',1)
        self.transport.assert_not_called()

    def test_no_command_while_disabled_tracking_or_wrong_api(self):
        cases=[('atuadores_habilitados',False),('armado',True),('manual_api',None),
               ('firmware','V5.11-PWM-2026-11-16')]
        for key,value in cases:
            old=self.device[key];self.device[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):step_eye(self.hardware,'olho_d_h',1)
            self.device[key]=old
        self.assertEqual(self.writes(),[])

    def test_no_pending_queue_or_invalid_session(self):
        self.device['alvos']['olho_d_h']=86
        with self.assertRaises(ValueError):step_eye(self.hardware,'olho_d_h',1)
        self.device['alvos']['olho_d_h']=85
        self.device['sessao_pwm']=0
        with self.assertRaises(ValueError):step_eye(self.hardware,'olho_d_h',1)
        self.assertEqual(self.writes(),[])

    def test_timeout_does_not_repeat_or_reenable(self):
        original=self.transport.side_effect
        def lost(config,path,data=None):
            response=original(config,path,data)
            if data:raise TimeoutError('Resposta perdida depois de aplicar')
            return response
        self.transport.side_effect=lost
        with self.assertRaises(ValueError):step_eye(self.hardware,'olho_d_h',1)
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(self.hardware.snapshot()['head']['state'],'unavailable')
        self.assertEqual(self.device['posicoes_comandadas']['olho_d_h'],86)

    def test_routes_and_strict_payload(self):
        app=FastAPI();panel=registrar_painel(app,db_path=Path(self.temp.name)/'db.sqlite3')
        panel['hardware'].config_path=self.path;panel['hardware'].transport=self.transport
        with TestClient(app,client=('192.168.3.10',123)) as client:
            token=client.get('/painel/api/v1/session').json()['csrf']
            path='/painel/api/v1/hardware/head/eyes/step'
            for step in [0,2,True,1.5,'1']:
                r=client.post(path,json={'joint':'olho_d_h','step':step,'confirmation':'BANCADA_H_UM_EIXO'},headers={'x-painel-csrf':token})
                self.assertEqual(r.status_code,422)
            r=client.post(path,json={'joint':'olho_d_h','step':1,'confirmation':'BANCADA_H_UM_EIXO'},headers={'x-painel-csrf':token})
            self.assertEqual(r.status_code,200)
            self.assertEqual(client.get('/painel/assets/bancada_h.js').status_code,200)
        self.assertEqual(len(self.writes()),1)


class FirmwareBancadaH(unittest.TestCase):
    def test_calibrations_and_boot_preserved(self):
        base=Path(__file__).resolve().parents[1]/'firmware/cabeca'
        old=base/'ROBERTAO_CABECA_V5_11_PWM_2026_11_16'
        new=base/'ROBERTAO_CABECA_V5_12_BANCADA_H_2026_11_16'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8')
        b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for constant in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):
            self.assertIn(constant,b)
        pattern=r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};'
        self.assertEqual(re.search(pattern,a,re.S).group(),re.search(pattern,b,re.S).group())
        self.assertEqual(a.split('void setup() {')[1].split('void loop() {')[0].replace('V5.11 PWM: manutencao no boot; habilitacao temporaria explicita; sem corte de 5V','VERSION'),
                         b.split('void setup() {')[1].split('void loop() {')[0].replace('V5.12 BANCADA H: um eixo horizontal, passo 1 grau, janela 2 graus, sessao PWM 20s','VERSION'))

    def test_firmware_local_interlocks_and_no_deadline_extension(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_12_BANCADA_H_2026_11_16'
        h=(root/'bancada_h.h').read_text(encoding='utf-8')
        for guard in ['autorizarTrackingHttp()', 'sessao != pwmSessao','boot != pwmBootId',
                      'comando <= pwmUltimoComando','trackingArmado','manualIndice != indice','< 100',
                      'prazoPwmExpirado','alvoBancadaHValido']:
            self.assertIn(guard,h)
        self.assertNotIn('pwmInicioSessao =',h)
        self.assertNotIn('ativarAtuadoresConferidos',h)
        self.assertNotIn('escreverServo(',h)
        self.assertEqual((root/'bancada_h_limites.h').read_text().count('static_assert('),8)

    def test_first_step_requires_neutral_pose_without_pending_other_axes(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_12_BANCADA_H_2026_11_16'
        h=(root/'bancada_h.h').read_text(encoding='utf-8')
        for guard in ['!poseInicialNeutra','estadoPiscada == SEM_PISCADA',
                      'posicaoAtual[i] != servos[i].neutro','posicaoAlvo[i] != posicaoAtual[i]',
                      'externos[MANDIBULA].atual == MANDIBULA_NEUTRA']:
            self.assertIn(guard,h)


if __name__=='__main__':unittest.main()

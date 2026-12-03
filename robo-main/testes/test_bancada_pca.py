"""Regressao da separacao de mandibula e acesso dos15 canais via mock."""
import json,re,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.hardware import HardwareDiagnostic
from painel_robertao.bancada_pca import step_pca,PCA_JOINT_IDS
from painel_robertao.catalogo import BY_ID


class BancadaPCA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'config.json'
        self.config={'url':'http://192.168.3.107','token':'x'*32,'liberar_pwm_cabeca':True,
                     'liberar_bancada_cabeca':True,'bloqueio_incidente_mandibula':True}
        self.save()
        pose={id:BY_ID['cabeca.'+id]['rest'] for id in PCA_JOINT_IDS}
        self.device={'firmware':'V5.13-BANCADA-PCA-2026-11-16','mac':'F4:2D:C9:71:87:5C',
                     'pwm_api':1,'manual_api':2,'mandibula_bloqueada':True,'armado':False,
                     'atuadores_habilitados':True,'boot_id':42,'sessao_pwm':3,'ultimo_comando':0,
                     'manual_eixo':'nenhum','posicoes_comandadas':dict(pose),'alvos':dict(pose)}
        def transport(cfg,path,data=None):
            if data:
                self.assertEqual(path,'/api/bancada/pca/alvo')
                self.device['ultimo_comando']=data['comando_id'];self.device['manual_eixo']=data['eixo']
                self.device['posicoes_comandadas'][data['eixo']]=data['angulo']
                self.device['alvos'][data['eixo']]=data['angulo']
            return json.loads(json.dumps(self.device))
        self.transport=Mock(side_effect=transport);self.hw=HardwareDiagnostic(self.path,self.transport)

    def save(self):self.path.write_text(json.dumps(self.config),encoding='utf-8')
    def tearDown(self):self.temp.cleanup()
    def writes(self):return [c.args[2] for c in self.transport.call_args_list if len(c.args)==3]

    def test_all15_known_pca_joints_can_be_selected(self):
        self.assertEqual(len(PCA_JOINT_IDS),15)
        for id in PCA_JOINT_IDS:
            self.device['manual_eixo']='nenhum'
            j=BY_ID['cabeca.'+id];step=1 if j['rest']<j['max'] else -1
            step_pca(self.hw,id,step)
            self.assertEqual(self.writes()[-1]['eixo'],id)
            self.assertEqual(self.device['posicoes_comandadas'][id],j['rest']+step)

    def test_jaw_neck_and_unknown_never_access_transport(self):
        for id in ['mandibula','pescoco_h','pescoco_v','desconhecido']:
            with self.assertRaises(ValueError):step_pca(self.hw,id,1)
        self.transport.assert_not_called()

    def test_no_old_firmware_enable_after_incident(self):
        self.device['firmware']='V5.12-BANCADA-H-2026-11-16';self.device['manual_api']=1
        self.assertFalse(self.hw.refresh()['can_control_head_pwm'])
        with self.assertRaises(ValueError):self.hw.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertEqual(self.writes(),[])

    def test_no_enable_without_verified_jaw_lock(self):
        self.device['mandibula_bloqueada']=False
        self.assertFalse(self.hw.refresh()['can_control_head_pwm'])
        with self.assertRaises(ValueError):step_pca(self.hw,'bochecha_e',1)
        self.assertEqual(self.writes(),[])

    def test_new_permission_required_before_network(self):
        self.config['liberar_bancada_cabeca']=False;self.save()
        with self.assertRaises(ValueError):step_pca(self.hw,'bochecha_e',1)
        self.transport.assert_not_called()

    def test_low_neutral_never_moves_past_firmware_min(self):
        with self.assertRaises(ValueError):step_pca(self.hw,'labio',-1)
        step_pca(self.hw,'labio',1);step_pca(self.hw,'labio',1)
        with self.assertRaises(ValueError):step_pca(self.hw,'labio',1)
        self.assertEqual(len(self.writes()),2)

    def test_session_locks_other_joint(self):
        step_pca(self.hw,'sobrancelha_e',1)
        with self.assertRaises(ValueError):step_pca(self.hw,'testa_d',-1)
        self.assertEqual(len(self.writes()),1)

    def test_route_rejects_jaw_and_extra_fields(self):
        app=FastAPI();panel=registrar_painel(app,db_path=Path(self.temp.name)/'db.sqlite3')
        panel['hardware'].config_path=self.path;panel['hardware'].transport=self.transport
        with TestClient(app,client=('192.168.3.10',123)) as client:
            token=client.get('/painel/api/v1/session').json()['csrf']
            base={'joint':'mandibula','step':1,'confirmation':'BANCADA_PCA_UM_EIXO'}
            self.assertEqual(client.post('/painel/api/v1/hardware/head/pca/step',json=base,headers={'x-painel-csrf':token}).status_code,422)
            base['joint']='bochecha_e'
            self.assertEqual(client.post('/painel/api/v1/hardware/head/pca/step',json=base,headers={'x-painel-csrf':token}).status_code,200)
        self.assertEqual(len(self.writes()),1)


class FirmwarePCA(unittest.TestCase):
    def test_table_and_existing_calibration_constants_unchanged(self):
        base=Path(__file__).resolve().parents[1]/'firmware/cabeca'
        old=base/'ROBERTAO_CABECA_V5_12_BANCADA_H_2026_11_16';new=base/'ROBERTAO_CABECA_V5_13_BANCADA_PCA_2026_11_16'
        a=(old/(old.name+'.ino')).read_text(encoding='utf-8');b=(new/(new.name+'.ino')).read_text(encoding='utf-8')
        for c in re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',a,re.M):self.assertIn(c,b)
        pattern=r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};'
        self.assertEqual(re.search(pattern,a,re.S).group(),re.search(pattern,b,re.S).group())

    def test_jaw_block_precedes_attach_and_direct_write(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_13_BANCADA_PCA_2026_11_16'
        s=(root/(root.name+'.ino')).read_text(encoding='utf-8')
        init=s.split('void inicializarServosExternos() {')[1].split('// Interfaces para')[0]
        self.assertLess(init.index('i == MANDIBULA && BLOQUEAR_MANDIBULA_POR_INCIDENTE'),init.index('s.driver->attach('))
        self.assertIn('if (BLOQUEAR_MANDIBULA_POR_INCIDENTE) return false;',s.split('bool moverMandibula')[1])
        maint=(root/'manutencao.h').read_text(encoding='utf-8')
        self.assertLess(maint.index('aplicarFullOffPca()!=16'),maint.index('pwm.begin()'))
        self.assertIn('!driverMandibula.attached()', (root/'bancada_h.h').read_text(encoding='utf-8'))

    def test_exact_firmware_catalog_ids_and_bounded_audit(self):
        root=Path(__file__).resolve().parents[1]/'firmware/cabeca/ROBERTAO_CABECA_V5_13_BANCADA_PCA_2026_11_16'
        text=(root/'bancada_pca_ids.h').read_text(encoding='utf-8').split('};')[0]
        self.assertEqual(re.findall(r'"([a-z_]+)"',text),list(PCA_JOINT_IDS))
        events=(root/'eventos_bancada.h').read_text(encoding='utf-8')
        self.assertIn('eventosBancada[32]',events);self.assertIn('autorizarTrackingHttp()',events)


if __name__=='__main__':unittest.main()

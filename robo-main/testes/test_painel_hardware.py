"""Hardware simulado: somente GET de status e nenhuma acao de servos."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from painel_robertao.api import registrar_painel
from painel_robertao.hardware import HardwareDiagnostic


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = Path(self.temp.name) / 'config.json'
        self.config.write_text(json.dumps({'url':'http://192.168.3.107','token':'x'*32}),encoding='utf-8')
        self.transport = Mock(return_value={'firmware':'V5.10-DIAGNOSTICO-2026-11-16',
                                           'mac':'F4:2D:C9:71:87:5C','atuadores_habilitados':True})
        self.diagnostic = HardwareDiagnostic(self.config,self.transport)

    def tearDown(self):
        self.temp.cleanup()

    def test_connection_reads_only_and_never_claims_power(self):
        self.diagnostic.snapshot()
        self.transport.assert_not_called()
        result=self.diagnostic.refresh()
        self.assertEqual(self.transport.call_args.args[1:],('/api/manutencao/status',))
        self.assertEqual(result['head']['state'],'connected')
        self.assertEqual(result['power_state'],'unknown')
        self.assertFalse(result['can_enable_all'])
        self.assertFalse(result['can_disable_all_pwm'])
        self.assertNotIn('token',json.dumps(result))

    def test_failed_connection_drops_previous_state_and_secret(self):
        self.diagnostic.refresh()
        self.transport.side_effect=RuntimeError('private token: '+'x'*32)
        result=self.diagnostic.refresh()
        self.assertEqual(result['head']['state'],'unavailable')
        self.assertNotIn('atuadores_habilitados',result['head'])
        self.assertNotIn('x'*32,json.dumps(result))

    def test_wrong_device_blocked(self):
        self.transport.return_value['mac']='00:00:00:00:00:00'
        self.assertEqual(self.diagnostic.refresh()['head']['state'],'identity_mismatch')

    def test_arbitrary_url_is_not_used(self):
        self.config.write_text(json.dumps({'url':'http://example.com','token':'x'*32}),encoding='utf-8')
        self.assertEqual(self.diagnostic.refresh()['head']['state'],'unavailable')
        self.transport.assert_not_called()

    def test_api_blocks_all_power_requests_without_transport(self):
        app=FastAPI()
        panel=registrar_painel(app,db_path=Path(self.temp.name)/'test.sqlite3')
        panel['hardware'].transport=self.transport
        with TestClient(app) as client:
            token=client.get('/painel/api/v1/session').json()['csrf']
            for action in ['enable','disable','power_on','power_off']:
                response=client.post('/painel/api/v1/hardware/servos',json={'action':action},headers={'x-painel-csrf':token})
                self.assertEqual(response.status_code,409)
            self.transport.assert_not_called()

    def prepare_v511(self):
        self.config.write_text(json.dumps({'url':'http://192.168.3.107','token':'x'*32,
                                          'liberar_pwm_cabeca':True}),encoding='utf-8')
        device={'firmware':'V5.11-PWM-2026-11-16','mac':'F4:2D:C9:71:87:5C',
                'pwm_api':1,'boot_id':123,'ultimo_comando':0,'estado_pwm':'desconhecido',
                'atuadores_habilitados':False,'sessao_max_ms':20000}
        def transport(config,path,data=None):
            if data:
                self.assertEqual(path,'/api/servos/controle')
                self.assertEqual(data['boot_id'],123)
                self.assertEqual(data['comando_id'],device['ultimo_comando']+1)
                device['ultimo_comando']=data['comando_id']
                device['atuadores_habilitados']=data['acao']=='habilitar'
                device['estado_pwm']='habilitado_sem_feedback_fisico' if device['atuadores_habilitados'] else 'off_registradores_confirmados'
            return dict(device)
        self.transport.side_effect=transport

    def test_enable_and_disable_only_head_with_boot_and_sequence(self):
        self.prepare_v511()
        result=self.diagnostic.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertTrue(result['head']['atuadores_habilitados'])
        result=self.diagnostic.control_head('desabilitar_pwm','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertEqual(result['head']['estado_pwm'],'off_registradores_confirmados')
        self.assertFalse(result['can_cut_power'])
        self.assertFalse(result['can_enable_all'])
        writes=[call.args[2] for call in self.transport.call_args_list if len(call.args)==3]
        self.assertEqual([w['comando_id'] for w in writes],[1,2])

    def test_no_permission_never_even_contacts_device(self):
        with self.assertRaises(ValueError):
            self.diagnostic.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.transport.assert_not_called()

    def test_v510_never_gets_pwm_write_even_with_local_permission(self):
        self.config.write_text(json.dumps({'url':'http://192.168.3.107','token':'x'*32,
                                          'liberar_pwm_cabeca':True}),encoding='utf-8')
        with self.assertRaises(ValueError):
            self.diagnostic.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertTrue(all(len(call.args)==2 for call in self.transport.call_args_list))

    def test_no_retry_if_write_response_is_lost(self):
        self.prepare_v511()
        safe_transport=self.transport.side_effect
        def lost(config,path,data=None):
            if data: raise TimeoutError('Nao expor configuracao privada')
            return safe_transport(config,path,data)
        self.transport.side_effect=lost
        with self.assertRaises(ValueError):
            self.diagnostic.control_head('habilitar','PCA_E_MANDIBULA_CONFERIDAS')
        self.assertEqual(sum(len(call.args)==3 for call in self.transport.call_args_list),1)
        self.assertEqual(self.diagnostic.snapshot()['head']['state'],'unavailable')

    def test_head_route_rejects_remote_client_and_missing_gate(self):
        app=FastAPI()
        panel=registrar_painel(app,db_path=Path(self.temp.name)/'test.sqlite3')
        panel['hardware'].transport=self.transport
        panel['hardware'].config_path=self.config
        payload={'action':'habilitar','confirmation':'PCA_E_MANDIBULA_CONFERIDAS'}
        with TestClient(app,client=('192.168.3.55',1234)) as client:
            token=client.get('/painel/api/v1/session').json()['csrf']
            self.assertEqual(client.post('/painel/api/v1/hardware/head/pwm',json=payload,headers={'x-painel-csrf':token}).status_code,403)
        with TestClient(app,client=('192.168.3.10',1234)) as client:
            token=client.get('/painel/api/v1/session').json()['csrf']
            self.assertEqual(client.post('/painel/api/v1/hardware/head/pwm',json=payload,headers={'x-painel-csrf':token}).status_code,409)
        self.transport.assert_not_called()


if __name__=='__main__':
    unittest.main()

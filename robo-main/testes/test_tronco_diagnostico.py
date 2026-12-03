import io,json,unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError,URLError
import test_tronco as fixture
from painel_robertao.tronco import TrunkHardwareError,TrunkDeviceRejected,TrunkCommunicationError,transport

class TrunkDiagnosis(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_connected_board_with_latched_pca_failure_blocks_arm_without_post(self):
        self.f.d.update(falha_pca_travada=True,pca_online=False)
        state=self.f.trunk.refresh()
        self.assertEqual(state['trunk']['state'],'connected');self.assertFalse(state['can_control']);self.assertIn('PCA',state['hardware_block_reason'])
        with self.assertRaises(TrunkHardwareError):self.f.enable()
        self.assertEqual(self.f.writes(),[])
    def test_explicit_device_rejection_is_not_network_loss_or_retried(self):
        original=self.f.tx.side_effect
        def reject(cfg,path,data=None):
            if data:
                self.f.d.update(falha_pca_travada=True,pca_online=False)
                raise TrunkDeviceRejected('A ESP32 respondeu; falha da PCA.')
            return original(cfg,path,data)
        self.f.tx.side_effect=reject
        with self.assertRaisesRegex(TrunkHardwareError,'PCA'):self.f.enable()
        self.assertEqual(len(self.f.writes()),1)
        state=self.f.trunk.snapshot();self.assertEqual(state['trunk']['state'],'connected');self.assertFalse(state['can_control'])
        self.assertIsNone(self.f.trunk.owned)
    def test_timeout_remains_uncertain_and_is_not_mislabeled_as_pca_fault(self):
        self.f.tx.side_effect=URLError('private:'+self.f.cfg['token'])
        with self.assertRaises(TrunkCommunicationError) as error:self.f.enable()
        self.assertNotIn(self.f.cfg['token'],str(error.exception));self.assertEqual(self.f.trunk.snapshot()['trunk']['state'],'unavailable')
        self.assertEqual(self.f.writes(),[])
    def test_known_http503_body_is_sanitized_and_classified_as_board_rejection(self):
        payload=json.dumps({'erro':'pca_ausente_ou_travada','other':self.f.cfg['token']}).encode()
        error=HTTPError('http://192.168.3.108/api/manual/controle',503,'failed',{},io.BytesIO(payload))
        with patch('painel_robertao.tronco.build_opener',return_value=Mock(open=Mock(side_effect=error))):
            with self.assertRaises(TrunkDeviceRejected) as result:transport(self.f.cfg,'/api/manual/controle',{'acao':'habilitar'})
        self.assertIn('PCA',str(result.exception));self.assertNotIn(self.f.cfg['token'],str(result.exception))
    def test_unknown_http_error_is_not_reflected_as_trusted_diagnosis(self):
        for value in ['unrecognized',{},['pca_ausente_ou_travada']]:
            error=HTTPError('http://192.168.3.108/api/manual/controle',503,'failed',{},io.BytesIO(json.dumps({'erro':value}).encode()))
            with patch('painel_robertao.tronco.build_opener',return_value=Mock(open=Mock(side_effect=error))):
                with self.assertRaises(HTTPError):transport(self.f.cfg,'/api/manual/controle',{'acao':'habilitar'})
    def test_maintenance_without_initialized_pca_is_not_a_latched_fault(self):
        self.f.d.update(falha_pca_travada=False,pca_online=False)
        state=self.f.trunk.refresh();self.assertTrue(state['can_control']);self.assertIsNone(state['hardware_block_reason'])

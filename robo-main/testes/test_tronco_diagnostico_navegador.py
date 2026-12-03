import unittest
import test_tronco_navegador as fixture

@unittest.skipIf(fixture.fixture.MiniRacer is None,'V8 opcional indisponivel')
class DiagnosisBrowser(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
    def test_board_connected_pca_latched_shows_pca_reason_and_blocks_release(self):
        self.js.eval('tr.hardware_block_reason="ESP32 conectada, falha da PCA travada.";tr.can_control=false;tr.trunk.falha_pca_travada=true;paintTrunk(tr);')
        self.assertTrue(self.js.eval('nodes["trunk-enable"].disabled'))
        self.assertIn('PCA',self.js.eval('nodes["trunk-status"].textContent'))
        self.assertEqual(self.js.eval('trunkSnapshot.trunk.state'),'connected')
    def test_failed_release_reads_snapshot_without_retrying_motion(self):
        self.js.eval('''let attempted=0,snapshots=0;const previousApi=api;api=async(path,options)=>{
          if(path==='/trunk/control'){attempted++;tr.can_control=false;tr.hardware_block_reason='Falha da PCA; ESP32 conectada.';throw Error('PCA ausente');}
          if(path==='/trunk/status'){snapshots++;return tr;}
          return previousApi(path,options);
        };''')
        self.f.enable(0)
        self.assertEqual(self.js.eval('attempted'),1);self.assertEqual(self.js.eval('snapshots'),1)
        self.assertTrue(self.js.eval('nodes["trunk-enable"].disabled'))
        self.assertFalse(self.js.eval('trunkContact'))

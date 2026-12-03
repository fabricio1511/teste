"""A interface de bancada foi aposentada; backend legado ainda tem regressao propria."""
import unittest
import test_tronco_navegador as fixture

@unittest.skipIf(fixture.fixture.MiniRacer is None,'V8 indisponivel')
class NormalOnlyBrowser(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
    def test_no_axis_or_amplitude_fields_exist_even_offline(self):
        self.js.eval("tr.trunk.state='unavailable';paintTrunk(tr);")
        for id in ['trunk-axis','trunk-amplitude','trunk-editor-amplitude','trunk-amplitude-slider']:
            self.assertTrue(self.js.eval('document.getElementById('+repr(id)+')===null'))
        self.assertEqual(self.js.eval('sentTrunk.length'),0)
    def test_old_board_never_offers_one_axis_release(self):
        self.js.eval("tr.standard_mode=false;paintTrunk(tr);")
        self.assertTrue(self.js.eval('nodes["trunk-enable"].disabled'))
        self.f.enable();self.assertEqual(self.js.eval('sentTrunk.length'),0)
    def test_speed_zero_is_sent_as_direct_with_no_axis_or_amplitude(self):
        self.js.eval('nodes["trunk-speed"].value="0";')
        self.f.enable();self.f.run_async('trunkPump()')
        self.assertEqual(self.js.eval('sentTrunk.at(-1).speed'),0)
        self.assertTrue(self.js.eval('sentTrunk.every(b=>b.axis===undefined&&b.amplitude===undefined)'))

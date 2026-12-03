import json,unittest
from pathlib import Path
import test_tronco_navegador as fixture
from painel_robertao.bracos_spec import axes_for,LEFT_NORMAL_FIRMWARE,RIGHT_NORMAL_FIRMWARE

@unittest.skipIf(fixture.fixture.MiniRacer is None,'V8 indisponivel')
class ArmBrowser(unittest.TestCase):
    def setUp(self):
        self.f=fixture.TrunkBrowser();self.f.setUp();self.addCleanup(self.f.doCleanups);self.js=self.f.js
        axes=json.dumps({s:axes_for(s,v) for s,v in [('e',LEFT_NORMAL_FIRMWARE),('d',RIGHT_NORMAL_FIRMWARE)]});version=json.dumps(LEFT_NORMAL_FIRMWARE)
        self.js.eval('const armAxesFixture='+axes+';const armVersionFixture='+version+''';const sentArms=[];
        const armResults=Object.fromEntries(['e','d'].map(side=>[side,{can_control:side==='e',standard_mode:true,axes:armAxesFixture[side],arm:{state:'connected',firmware:armVersionFixture,boot_id:72,sessao:0,ultimo_comando:0,armado:false,ativa:false,pausada:false,eixo_ativo:-1,eixos:armAxesFixture[side].map(a=>({limite_min:a.min,limite_max:a.max,atual_comandado:-1,destino:-1}))}}]));
        const earlierApi=api;api=async(path,opts={})=>{
          if(!path.startsWith('/arms/'))return earlierApi(path,opts);
          const side=path.split('/')[2],r=armResults[side];
          if(path.endsWith('/control')){const b=JSON.parse(opts.body);sentArms.push({side,...b});r.arm.ultimo_comando++;
            if(b.action==='habilitar'){r.arm.armado=true;r.arm.ativa=true;r.arm.sessao++;r.arm.eixo_ativo=-1;for(const a of r.axes){r.arm.eixos[a.id].atual_comandado=a.rest;r.arm.eixos[a.id].destino=a.rest;}}
            if(b.action==='alvos')for(const [id,value] of Object.entries(b.targets))r.arm.eixos[id].destino=value;
          }return JSON.parse(JSON.stringify(r));
        };
        callbacks.length=0;for(const side of ['e','d']){nodes['arm-'+side+'-speed'].value='10';nodes['arm-'+side+'-duration'].value='60';}
        ''')
        self.js.eval((Path(__file__).resolve().parents[1]/'painel_robertao/web/bracos.js').read_text(encoding='utf-8'))
        self.js.eval('for(const fn of callbacks)fn();');self.js.eval('Promise.resolve()').get(timeout=3)
    def enable(self,i=0):self.f.run_async('nodes["arm-e-enable"].onclick()')
    def test_startup_and_connect_do_not_actuate(self):
        self.f.run_async('nodes["arm-e-connect"].onclick()')
        self.assertEqual(self.js.eval('sentArms.length+sentTrunk.length+sent.length'),0)
    def test_release_whole_arm_sliders_batch_and_own_speed(self):
        self.enable()
        self.assertTrue(self.js.eval('armLive("braco_e")'))
        self.assertTrue(self.js.eval('document.querySelectorAll("[data-physical-joint]").filter(n=>n.dataset.physicalJoint.startsWith("braco_e.")).every(n=>!n.disabled)'))
        self.js.eval('const elbowField=document.querySelectorAll("[data-physical-joint]").find(n=>n.dataset.physicalJoint==="braco_e.biceps"&&n.type==="range");elbowField.value="80";elbowField.oninput();armPanels.e.queue("braco_e.rotacao",100);nodes["arm-e-speed"].value="0";')
        self.f.run_async('armPanels.e.pump()')
        self.assertEqual(self.js.eval('JSON.stringify(sentArms.at(-1).targets)'),'{"6":80,"7":100}')
        self.assertEqual(self.js.eval('sentArms.at(-1).speed'),0)
        self.assertTrue(self.js.eval('sentArms.every(b=>b.axis===undefined&&b.amplitude===undefined)'))
        self.assertEqual(self.js.eval('sentTrunk.length+sent.length'),0)
    def test_migrated_rotation_and_invalid_angles_blocked(self):
        self.enable()
        self.assertEqual(self.js.eval('armPanels.e.snapshot.axes[7].channel'),8)
        self.assertTrue(self.js.eval('(()=>{try{armPanels.e.queue("braco_e.rotacao",89);return false;}catch{return true;}})()'))
        self.assertTrue(self.js.eval('(()=>{try{armPanels.e.queue("braco_e.biceps",79);return false;}catch{return true;}})()'))
    def test_legacy_firmware_cannot_release_whole_arm(self):
        self.js.eval('armResults.e.standard_mode=false;armPanels.e.paint(armResults.e);')
        self.f.run_async('nodes["arm-e-enable"].onclick()')
        self.assertEqual(self.js.eval('sentArms.length'),0)
        self.assertTrue(self.js.eval('nodes["arm-e-enable"].disabled'))
    def test_late_ack_after_cancel_never_restarts_contact(self):
        self.enable()
        self.js.eval('let armReply;api=()=>new Promise(resolve=>armReply=resolve);')
        pending=self.js.eval('armPanels.e.pump()');self.js.eval('armPanels.e.cancel();armReply(armResults.e);');pending.get(timeout=3)
        self.assertFalse(self.js.eval('armLive("braco_e")'))
    def test_independent_arms_and_speeds(self):
        self.enable()
        self.js.eval('armResults.d.can_control=true;armPanels.d.paint(armResults.d);nodes["arm-d-speed"].value="180";nodes["arm-e-speed"].value="32";')
        self.f.run_async('nodes["arm-d-enable"].onclick()')
        self.js.eval('armPanels.e.queue("braco_e.biceps",100);armPanels.d.queue("braco_d.biceps",20);')
        self.f.run_async('armPanels.e.pump()');self.f.run_async('armPanels.d.pump()')
        self.assertEqual(self.js.eval('sentArms.at(-2).side+":"+sentArms.at(-2).speed'),'e:32')
        self.assertEqual(self.js.eval('sentArms.at(-1).side+":"+sentArms.at(-1).speed'),'d:180')
        self.assertTrue(self.js.eval('armLive("braco_e")&&armLive("braco_d")'))
        html=(Path(__file__).resolve().parents[1]/'painel_robertao/web/index.html').read_text(encoding='utf-8')
        self.assertNotIn('id="arm-e-axis"',html);self.assertNotIn('id="arm-d-axis"',html)

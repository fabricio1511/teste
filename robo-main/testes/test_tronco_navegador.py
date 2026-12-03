import json,unittest,re
from pathlib import Path
import test_controle_navegador as fixture
from painel_robertao.tronco_spec import AXES
from painel_robertao.tronco_normal import DIRECT_FIRMWARE as FIRMWARE

@unittest.skipIf(fixture.MiniRacer is None,'V8 opcional indisponivel')
class TrunkBrowser(unittest.TestCase):
    def setUp(self):
        base=fixture.BrowserControl();base.setUp();self.addCleanup(base.doCleanups);self.js=base.js
        result={'axes':[{**a,'test_min':a['min'],'test_max':a['max']} for a in AXES],'standard_mode':True,'speed_min':0,'speed_max':180,'can_control':True,'trunk':{'state':'connected','firmware':FIRMWARE,'boot_id':42,'sessao':0,'ativa':False,'pausada':False,'armado':False,'eixo_ativo':-1,
            'eixos':[{'atual_comandado':-1,'destino':-1} for a in AXES]}}
        self.js.eval('const tr='+json.dumps(result)+''';const sentTrunk=[];const headApi=api;
          api=async(path,options={})=>{
            if(!path.startsWith('/trunk/'))return headApi(path,options);
            if(options.body){const b=JSON.parse(options.body);sentTrunk.push(b);
              if(b.action==='habilitar'){tr.trunk.ativa=true;tr.trunk.armado=true;tr.trunk.eixo_ativo=-1;tr.trunk.sessao++;for(const a of tr.axes)tr.trunk.eixos[a.id].atual_comandado=a.rest;}
            }return JSON.parse(JSON.stringify(tr));
          };
          function flat(node){return typeof node==='object'?[node,...(node.children||[]).flatMap(flat)]:[];}
          document.querySelectorAll=selector=>selector==='[data-physical-joint]'?flat(nodes.joints).filter(x=>x.dataset?.physicalJoint):[];
          callbacks.length=0;nodes['trunk-speed'].value='1';nodes['trunk-duration'].value='60';
        ''')
        self.js.eval((Path(__file__).resolve().parents[1]/'painel_robertao/web/tronco.js').read_text(encoding='utf-8'))
        attrs=re.search(r'<input id="trunk-speed"[^>]+>',(Path(__file__).resolve().parents[1]/'painel_robertao/web/index.html').read_text(encoding='utf-8')).group()
        for key in ['min','max']:self.js.eval('nodes["trunk-speed"].'+key+'='+re.search(key+r'="(\d+)"',attrs)[1])
        self.js.eval('for(const fn of callbacks)fn();')
        self.js.eval('Promise.resolve()').get(timeout=3)
    def run_async(self,code):return self.js.eval(code).get(timeout=3)
    def enable(self,axis=0):self.run_async('nodes["trunk-enable"].onclick()')
    def test_startup_and_preview_do_not_send_motion(self):
        self.js.eval('nodes.device.value="estomago";nodes.device.onchange();')
        self.assertEqual(self.js.eval('sentTrunk.length+sent.length'),0)
        self.assertEqual(self.js.eval('JSON.stringify(document.querySelectorAll("[data-physical-joint]").filter(n=>n.type==="range").map(n=>[n.min,n.max]))'),'[[120,180],[120,180],[105,150],[90,180],[90,180],[0,180]]')
        self.js.eval('const field=document.querySelectorAll("[data-physical-joint]").find(n=>n.dataset.physicalJoint==="estomago.tronco"&&n.type==="number");field.value="130";field.onchange();')
        self.assertEqual(self.js.eval('state.pose["estomago.tronco"]'),130)
        self.assertEqual(self.js.eval('sentTrunk.length'),0)
        self.js.eval('field.value="151";field.onchange();')
        self.assertEqual(self.js.eval('state.pose["estomago.tronco"]'),130)
    def test_release_six_and_route_sliders_only_to_trunk(self):
        self.enable(4)
        self.assertTrue(self.js.eval('trunkLive()'))
        self.assertEqual(self.js.eval('sentTrunk.length'),1)
        self.assertTrue(self.js.eval('document.querySelectorAll("[data-physical-joint]").filter(n=>n.dataset.physicalJoint.startsWith("estomago.")).every(n=>!n.disabled)'))
        self.js.eval('const selected=document.querySelectorAll("[data-physical-joint]").find(n=>n.dataset.physicalJoint==="estomago.tronco"&&n.type==="range");selected.value="130";selected.oninput();')
        self.run_async('trunkPump()')
        self.assertEqual(self.js.eval('sentTrunk.at(-1).targets[4]'),130)
        self.assertTrue(self.js.eval('sentTrunk.at(-1).axis===undefined'))
        self.assertEqual(self.js.eval('sent.length'),0)
    def test_out_of_hard_limits_are_blocked_before_queue(self):
        self.enable(0)
        for id,angle in [('estomago.lateral_e',119),('estomago.lateral_d',119),('estomago.lateral_d',181)]:
            self.assertTrue(self.js.eval('(()=>{try{queueTrunk('+json.dumps(id)+','+str(angle)+');return false;}catch{return true;}})()'))
        self.assertTrue(self.js.eval('trunkPending===null'))
    def test_late_ack_does_not_reopen_cancelled_session(self):
        self.enable(5)
        self.js.eval('let resolveTrunk;api=()=>new Promise(resolve=>resolveTrunk=resolve);let paintsTrunk=0;const originalTrunk=paintTrunk;paintTrunk=r=>{paintsTrunk++;return originalTrunk(r);};')
        pending=self.js.eval('trunkPump()');self.js.eval('cancelTrunk();resolveTrunk(tr);');pending.get(timeout=3)
        self.assertFalse(self.js.eval('trunkLive()'))
        self.assertEqual(self.js.eval('paintsTrunk'),0)

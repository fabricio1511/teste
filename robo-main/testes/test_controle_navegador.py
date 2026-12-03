"""Executa os controladores reais em V8; transporte e DOM simulados, sem hardware."""
import json,re,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
try:
    from py_mini_racer import MiniRacer
except ImportError:
    sys.path.insert(0,str(ROOT/'logs_locais/painel_qa_python'))
    try:from py_mini_racer import MiniRacer
    except ImportError:MiniRacer=None
from painel_robertao.catalogo import BY_ID

@unittest.skipIf(MiniRacer is None,'V8 opcional indisponivel; testes Python de contratos permanecem ativos')
class BrowserControl(unittest.TestCase):
    def setUp(self):
        self.js=MiniRacer();self.addCleanup(self.js.close)
        self.js.eval('''
        const callbacks=[],windowEvents={},documentEvents={},sent=[];let fetchCount=0;
        class Node{constructor(id=''){this.id=id;this.parentElement={hidden:false};this.value='';this.checked=false;this.dataset={};this.attrs={};this.children=[];this.hidden=false;this.classList={toggle(){},add(){},remove(){}};}
        setAttribute(k,v){this.attrs[k]=String(v);}getAttribute(k){return this.attrs[k];}addEventListener(){}append(...x){this.children.push(...x);}replaceChildren(...x){this.children=x;}setCustomValidity(){}reportValidity(){}click(){if(this.onclick)return this.onclick();}}
        const nodes={};const document={hidden:false,getElementById:id=>nodes[id]||null,querySelectorAll:()=>[],createElement:()=>new Node(),createTextNode:s=>s,addEventListener:(event,fn)=>{if(event==='DOMContentLoaded')callbacks.push(fn);else documentEvents[event]=fn;}};
        const window={addEventListener:(event,fn)=>windowEvents[event]=fn};const location={protocol:'http:',host:'localhost:3000'};
        function fetch(){fetchCount++;throw Error('Network forbidden');}
        function setInterval(){return 1;}function clearInterval(){}function setTimeout(){return 1;}function clearTimeout(){}
        const performance={now:()=>0};function requestAnimationFrame(){return 1;}function cancelAnimationFrame(){}function confirm(){return true;}
        ''')
        web=ROOT/'painel_robertao/web'
        ids=re.findall(r'id="([^"]+)"',(web/'index.html').read_text(encoding='utf-8'))
        self.js.eval('for(const id of '+json.dumps(ids)+')nodes[id]=new Node(id);nodes.device.value="cabeca";nodes["robot-preview"].attrs.viewBox="0 0 460 360";nodes["unified-confirm"].checked=true;nodes["unified-speed"].value="10";nodes["unified-duration"].value="60";')
        for name in ['bancada_h','slider_pca','externos','app','unificado','visual_controle']:
            code=(web/(name+'.js')).read_text(encoding='utf-8')
            if name=='app':code=re.sub(r'\ninit\(\);\s*$','',code)
            if name=='unificado':code=code.replace(' initExtras();',' // no network initialization in test')
            self.js.eval(code)
        self.js.eval('state.joints='+json.dumps(list(BY_ID.values()))+';state.pose=Object.fromEntries(state.joints.filter(j=>j.rest!==null).map(j=>[j.id,j.rest]));for(const fn of callbacks)fn();')
        self.js.eval('''
        const result={head:{state:'connected',firmware:'V5.23-MANUTENCAO25-2026-11-18',boot_id:42,sessao_pwm:0,atuadores_habilitados:false,unificado:{api:3,ativo:false,pausado:false,posicoes:{mandibula:125}}},can_control_head_unified:true,can_disable_all_pwm:false};
        const preset={id:'neutra',name:'Neutra',checksum:'a'.repeat(64),targets:{'cabeca.mandibula':125}};
        api=async(path,options={})=>{
          if(path==='/control/catalog')return {joints:Object.fromEntries(state.joints.map(j=>[j.id,j]))};
          if(path==='/presets')return [preset];
          if(options.body){const b=JSON.parse(options.body);sent.push({path,...b});if(b.action==='habilitar'){result.head.atuadores_habilitados=true;result.head.unificado.ativo=true;result.head.sessao_pwm=1;}}
          return JSON.parse(JSON.stringify(result));
        };paintUnified(result);
        ''')
    def run_async(self,source):return self.js.eval(source).get(timeout=3)
    def enable(self):self.run_async('nodes["unified-enable"].onclick()')
    def test_one_release_controls_sliders_and_presets_even_after_expression_edit(self):
        self.enable()
        self.assertTrue(self.js.eval('unifiedContact&&nodes["unified-live"].checked'))
        self.run_async('loadExpression("neutra")')
        self.assertEqual(self.js.eval('sent.length'),1)  # loading never actuates
        self.assertTrue(self.js.eval('unifiedContact&&nodes["unified-live"].checked'))
        self.js.eval('queueUnified("cabeca.mandibula",120)')
        self.assertEqual(self.js.eval('unifiedPending.mandibula'),120)
        self.run_async('reloadPresets()')
        self.run_async('nodes["preset-buttons"].children[0].children[0].onclick()')
        self.assertEqual(self.js.eval('unifiedPresetPending'),'neutra')
        self.assertEqual(self.js.eval('Object.keys(unifiedPending).length'),0)
    def test_cancelled_session_discards_late_ack_and_does_not_restart_contact(self):
        self.enable()
        self.js.eval('let resolveAck;api=()=>new Promise(resolve=>resolveAck=resolve);let paints=0;const realPaint=paintUnified;paintUnified=r=>{paints++;return realPaint(r);};')
        pending=self.js.eval('unifiedPump()')
        self.js.eval('cancelUnified();syncEditorPhysical();resolveAck(result);')
        pending.get(timeout=3)
        self.assertEqual(self.js.eval('paints'),0)
        self.assertFalse(self.js.eval('unifiedContact||nodes["unified-live"].checked'))
        self.assertTrue(self.js.eval('unifiedTimer===null'))
    def test_individual_adjustment_cannot_queue_without_contact(self):
        self.enable();self.js.eval('cancelUnified();nodes["unified-live"].checked=true;')
        self.assertTrue(self.js.eval('(()=>{try{queueUnified("cabeca.mandibula",120);return false;}catch{return true;}})()'))
    def test_focus_change_alone_does_not_split_control_but_hidden_page_cancels(self):
        self.enable()
        self.js.eval('if(windowEvents.blur)windowEvents.blur();leaveEditorPhysical();')
        self.assertTrue(self.js.eval('unifiedContact&&nodes["unified-live"].checked'))
        self.js.eval('document.hidden=true;documentEvents.visibilitychange();')
        self.assertFalse(self.js.eval('unifiedContact||nodes["unified-live"].checked'))
    def test_old_firmware_cannot_present_pause_as_cancelled_signals(self):
        self.assertTrue(self.js.eval('nodes["unified-off"].disabled'))
        self.assertIn('V5.25',self.js.eval('nodes["unified-off-note"].textContent'))
    def test_camera_preview_defaults_on_but_never_fetches_when_stale_or_hidden(self):
        self.assertTrue(self.js.eval('state.camera'))
        self.run_async('refreshCamera()')
        self.js.eval('state.cameraRecent=true;nodes["tab-dashboard"].hidden=true;')
        self.run_async('refreshCamera()')
        self.assertEqual(self.js.eval('fetchCount'),0)

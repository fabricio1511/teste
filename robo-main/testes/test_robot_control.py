"""Regressoes da biblioteca e do encadeamento de poses, sem movimentar o robo."""
import json
import tempfile
import unittest
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

import test_controle_navegador as browser
from painel_robertao.persistencia import Library
from painel_robertao.robot_programs import register_robot_programs


class RobotPrograms(unittest.TestCase):
    def test_poses_and_ordered_sequences_persist_without_hardware(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            router = APIRouter()
            register_robot_programs(router, Library(Path(folder) / "programas.sqlite3"))
            app.include_router(router)
            with TestClient(app) as client:
                base = "/painel/api/v1/robot-programs"
                pose = client.post(base + "/poses", json={"name": "Pose", "targets": {"cabeca.pescoco_v": 60}})
                self.assertEqual(pose.status_code, 201)
                pose_id = pose.json()["id"]
                invalid = client.post(base + "/sequences", json={"name": "Seq", "steps": ["missing"]})
                self.assertEqual(invalid.status_code, 409)
                seq = client.post(base + "/sequences", json={"name": "Seq", "steps": [pose_id, pose_id]})
                self.assertEqual(seq.status_code, 201)
                self.assertEqual(client.get(base).json()[1]["steps"], [pose_id, pose_id])


@unittest.skipIf(browser.MiniRacer is None, "V8 indisponivel")
class RobotControlBrowser(unittest.TestCase):
    def test_camera_recovery_requires_opt_in_same_boot_and_fresh_video(self):
        for scenario in ("resume", "reboot", "disabled", "no_video", "paused_changed"):
            with self.subTest(scenario=scenario):
                self.check_camera_recovery(scenario)

    def check_camera_recovery(self, scenario):
        f = browser.BrowserControl()
        f.setUp()
        self.addCleanup(f.doCleanups)
        js = f.js
        js.eval(f"const scenario={json.dumps(scenario)};")
        js.eval("""
          const scheduled=[];
          let clock=0, dropped=false;
          performance.now=()=>clock;
          setTimeout=fn=>{scheduled.push(fn);return scheduled.length;};
          const armPanels={};const trunkLive=()=>false;let trunkContact=false;
          const limits={'cabeca.pescoco_v':{min:0,max:120,rest:60}};
          const membersForTest=[
           ['/hardware/','head'],['/arms/e/','arm'],['/arms/d/','arm'],['/trunk/','trunk']
          ].map(([path,key],index)=>({
           path,key,data:{state:'connected',boot_id:40+index,sessao:0,sessao_pwm:0,ultimo_comando:0,
            firmware:'V5.30-HORIZONTAL9-2026-11-24',seguranca:{contato:true,wifi:true},
            ativa:false,pausada:false,armado:false,pca_online:true,falha_pca_travada:false,
            atuadores_habilitados:false,pca_inicializada:true,
            unificado:{api:7,ativo:false,pausado:false,posicoes:{pescoco_v:60},alvos:{pescoco_v:60},
             mapa:{pescoco_v:{canal_pca:10,calibrado:true,habilitado:true}}}}
          }));
          state.joints=state.joints.filter(j=>j.id==='cabeca.pescoco_v');
          const clone=x=>JSON.parse(JSON.stringify(x));
          api=async(path,opts={})=>{
           if(path==='/control/catalog')return {revision:3,joints:Object.fromEntries(state.joints.map(j=>[j.id,j]))};
           if(path==='/camera-control/limits')return {revision:3,axes:limits};
           if(path==='/robot-programs')return [];
           const {key,data:d}=membersForTest.find(m=>path.startsWith(m.path));
           if(!path.endsWith('/connect')){
            const b=JSON.parse(opts.body);
            sent.push({path,...b,headers:opts.headers});
            if(key==='trunk'&&b.action==='contato'&&!dropped){
             dropped=true;
             d.ativa=false;d.pausada=true;d.motivo='perda_contato';
             if(scenario==='reboot')d.boot_id++;
             throw Object.assign(Error('Tronco sem confirmação'),{status:503});
            }
            if(b.action==='parar'){
             if(key==='trunk')throw Object.assign(Error('Sem confirmação'),{status:503});
             d.ativa=d.unificado.ativo=false;d.pausada=d.unificado.pausado=true;
             if(key==='head')d.unificado.alvos.pescoco_v=d.unificado.posicoes.pescoco_v;
            }else if(b.action==='habilitar'||b.action==='retomar'){
             d.sessao++;d.sessao_pwm++;
             d.ativa=d.unificado.ativo=d.atuadores_habilitados=d.armado=true;
             d.pausada=d.unificado.pausado=false;
            }
            d.ultimo_comando++;
           }
           return clone({[key]:d,can_enable_all:true,can_control:true,standard_mode:true});
          };
          callbacks.length=0;
        """)
        js.eval((browser.ROOT / "painel_robertao/web/robot_control.js").read_text(encoding="utf-8"))
        js.eval("callbacks[0]();nodes['robot-duration'].value='60';nodes['robot-speed'].value='40';")
        f.run_async("window.robotCamera.releaseAll()")
        js.eval("window.robotCamera.start(limits,3,40,()=>scenario!=='disabled');")
        js.eval("window.robotCamera.frame({'cabeca.pescoco_v':1})")
        f.run_async("scheduled.shift()()")
        self.assertFalse(js.eval("window.robotCamera.status().active"))
        self.assertEqual(js.eval("window.robotCamera.status().reconnecting"), scenario != "disabled")
        js.eval("if(scenario==='paused_changed')membersForTest[0].data.ultimo_comando++;")
        f.run_async("window.robotCamera.recover(()=>scenario!=='no_video')")
        self.assertEqual(js.eval("sent.filter(b=>b.resume_command!==undefined).length"), 4 if scenario == "resume" else 0)
        if scenario == "resume":
            self.assertTrue(js.eval("window.robotCamera.status().active"))
            f.run_async("scheduled.shift()()")
            self.assertTrue(js.eval("sent.slice(-4).every(b=>b.action==='contato'&&b.speed===40)"))
            self.assertTrue(js.eval("sent.filter(b=>b.resume_command!==undefined).every(b=>b.headers['X-Robertao-Camera-Revision']==='3')"))
        elif scenario == "no_video":
            js.eval("clock=9000")
            f.run_async("window.robotCamera.recover(()=>true)")
            self.assertFalse(js.eval("window.robotCamera.status().reconnecting"))
            self.assertFalse(js.eval("sent.some(b=>b.resume_command!==undefined)"))

    def test_multi_member_sequence_waits_for_confirmed_pose(self):
        f = browser.BrowserControl()
        f.setUp()
        self.addCleanup(f.doCleanups)
        js = f.js
        js.eval("""
          const scheduled=[];let trunkContact=false;const armPanels={};
          setTimeout=fn=>{scheduled.push(fn);return scheduled.length;};
          const headState={head:{state:'connected',firmware:'V5.30-HORIZONTAL9-2026-11-24',
              boot_id:42,sessao_pwm:0,seguranca:{contato:true,wifi:true},
              unificado:{api:7,ativo:false,pausado:false,posicoes:{pescoco_v:60},alvos:{pescoco_v:60},
              mapa:{pescoco_v:{canal_pca:10,calibrado:true,habilitado:true}}}},can_enable_all:true};
          const armState={arm:{state:'connected',boot_id:43,sessao:0,ativa:false,
              seguranca:{contato:true,wifi:true},eixos:[{atual_comandado:100,destino:100,limite_min:0,limite_max:180}]},
              axes:[{id:0,joint:'braco_e.biceps'}],can_control:true,standard_mode:true,speed_min:0};
          const poses=[
              {kind:'pose',id:'a',name:'A',targets:{'cabeca.pescoco_v':61,'braco_e.biceps':101}},
              {kind:'pose',id:'b',name:'B',targets:{'cabeca.pescoco_v':62,'braco_e.biceps':102}},
              {kind:'sequence',id:'s',name:'AB',steps:['a','b'],settle_ms:0}];
          state.joints=state.joints.filter(j=>['cabeca.pescoco_v','braco_e.biceps'].includes(j.id));
          let reached=false;
          api=async(path,opts={})=>{
              if(path==='/control/catalog')return {joints:Object.fromEntries(state.joints.map(j=>[j.id,j]))};
              if(path==='/robot-programs')return poses;
              const r=path.includes('/hardware/')?headState:path.includes('/arms/e/')?armState:null;
              if(path.endsWith('/connect'))return r||{};
              const b=JSON.parse(opts.body);sent.push({path,...b});
              if(r===headState){
                  if(b.action==='habilitar'){r.head.sessao_pwm++;r.head.unificado.ativo=true;}
                  if(b.targets?.pescoco_v!==undefined)r.head.unificado.alvos.pescoco_v=b.targets.pescoco_v;
                  if(reached)r.head.unificado.posicoes.pescoco_v=r.head.unificado.alvos.pescoco_v;
              }else{
                  if(b.action==='habilitar'){r.arm.sessao++;r.arm.ativa=true;}
                  if(b.targets?.['0']!==undefined)r.arm.eixos[0].destino=b.targets['0'];
                  if(reached)r.arm.eixos[0].atual_comandado=r.arm.eixos[0].destino;
              }
              return JSON.parse(JSON.stringify(r));
          };
          callbacks.length=0;
        """)
        js.eval((browser.ROOT / "painel_robertao/web/robot_control.js").read_text(encoding="utf-8"))
        js.eval('callbacks[0]();nodes["robot-members"].children[2].children[0].checked=false;nodes["robot-members"].children[3].children[0].checked=false;')
        js.eval('nodes["robot-speed"].value="10";')
        f.run_async('nodes["robot-enable"].onclick()')
        self.assertEqual(js.eval('scheduled.length'), 1, js.eval('nodes["robot-main-status"].textContent'))
        f.run_async('nodes["robot-load-main"].onclick()')
        js.eval('nodes["robot-main-programs"].children[2].children[0].onclick()')
        f.run_async('scheduled.shift()()')
        self.assertEqual(js.eval('sent.filter(x=>x.action==="alvos").length'), 2)
        f.run_async('scheduled.shift()()')
        self.assertEqual(js.eval('sent.filter(x=>x.action==="alvos").length'), 2)
        js.eval('reached=true;nodes["robot-speed"].value="40";nodes["robot-speed"].oninput()')
        f.run_async('scheduled.shift()()')
        f.run_async('scheduled.shift()()')
        self.assertEqual(js.eval('sent.filter(x=>x.action==="alvos").length'), 4)
        self.assertEqual(js.eval('JSON.stringify(sent.filter(x=>x.action==="alvos").map(x=>x.speed))'), '[10,10,40,40]')
        self.assertTrue(js.eval('nodes["robot-main-status"].textContent.includes("confirmadas")'))
        js.eval("""window.robotCamera.start({
          'cabeca.pescoco_v':{min:0,max:120,rest:60},
          'braco_e.biceps':{min:80,max:170,rest:130}
        },undefined,0);
        window.robotCamera.frame({'cabeca.pescoco_v':1,'braco_e.biceps':1});""")
        f.run_async("scheduled.shift()()")
        self.assertEqual(js.eval("sent.at(-2).targets.pescoco_v"),91)
        self.assertEqual(js.eval("sent.at(-1).targets['0']"),136)
        self.assertTrue(js.eval("sent.slice(-2).every(x=>x.speed===0)"))
        js.eval("window.robotCamera.frame({'cabeca.pescoco_v':1})")
        f.run_async("scheduled.shift()()")
        self.assertEqual(js.eval("sent.at(-1).action"),"contato")
        self.assertEqual(js.eval("armState.arm.eixos[0].destino"),136)


    def test_camera_takes_over_right_arm_and_holds_targets_when_axis_is_hidden(self):
        f = browser.BrowserControl()
        f.setUp()
        self.addCleanup(f.doCleanups)
        js = f.js
        js.eval("""
          const scheduled=[];
          setTimeout=fn=>{scheduled.push(fn);return scheduled.length;};
          const right={
            arm:{state:'connected',boot_id:43,sessao:1,ativa:true,
              seguranca:{contato:true,wifi:true},
              eixos:[{atual_comandado:100,destino:100,limite_min:20,limite_max:120}]},
            axes:[{id:0,joint:'braco_d.biceps'}],can_control:true,standard_mode:true,speed_min:0
          };
          let trunkContact=false, stopped=false;
          const trunkLive=()=>false;
          const armPanels={d:{
            live:()=>!stopped,busy:false,pending:null,snapshot:right,
            cancel:()=>{stopped=true;}
          }};
          state.joints=state.joints.filter(j=>j.id==='braco_d.biceps');
          api=async(path,opts={})=>{
            const b=JSON.parse(opts.body);
            sent.push({path,headers:opts.headers,...b});
            if(b.targets?.['0']!==undefined){
              right.arm.eixos[0].destino=b.targets['0'];
              right.arm.eixos[0].atual_comandado=b.targets['0'];
            }
            return JSON.parse(JSON.stringify(right));
          };
          callbacks.length=0;
        """)
        js.eval((browser.ROOT / "painel_robertao/web/robot_control.js").read_text(encoding="utf-8"))
        js.eval("""callbacks[0]();nodes['robot-duration'].value='60';
          window.robotCamera.start({'braco_d.biceps':{min:20,max:120,rest:100}},3,90);
          window.robotCamera.frame(null);""")
        self.assertTrue(js.eval("stopped"))
        f.run_async("scheduled.shift()()")
        self.assertEqual(js.eval("sent.at(-1).action"),"contato")
        self.assertEqual(js.eval("sent.at(-1).session"),1)
        js.eval("window.robotCamera.frame({'braco_d.biceps':-1})")
        f.run_async("scheduled.shift()()")
        self.assertEqual(js.eval("sent.at(-1).targets['0']"),60)
        self.assertEqual(js.eval("sent.at(-1).headers['X-Robertao-Camera-Revision']"),"3")
        js.eval("window.robotCamera.frame({'braco_d.biceps':-1});window.robotCamera.frame(null)")
        f.run_async("scheduled.shift()()")
        self.assertEqual(js.eval("sent.at(-1).action"),"contato")
        self.assertEqual(js.eval("right.arm.eixos[0].destino"),60)
        self.assertTrue(js.eval("window.robotCamera.status().active"))
        self.assertFalse(js.eval("sent.some(x=>x.action==='habilitar')"))

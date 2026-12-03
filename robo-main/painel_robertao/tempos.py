"""Preferencia global autenticada; alteracoes de flags nunca habilitam atuadores."""
import json,sqlite3,threading
from contextlib import closing
from .unificado import GLOBAL_VERSIONS
from .tronco_normal import NORMAL_APIS

class TimingPolicy:
    def __init__(self,path,hardware,coordinator,trunk_binding):
        self.path=path;self.hardware=hardware;self.coordinator=coordinator
        self.trunk_binding=trunk_binding;self.extra_members={};self.lock=threading.RLock()
    def register_member(self,name,device):
        if name not in {'braco_e','braco_d'}:raise ValueError('Membro invalido.')
        self.extra_members[name]=device
    def integrated(self):return ['cabeca','tronco',*self.extra_members]
    def read(self):
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('CREATE TABLE IF NOT EXISTS timing_policy(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,data TEXT NOT NULL)')
                row=db.execute('SELECT revision,data FROM timing_policy WHERE id=1').fetchone()
            return {'revision':row[0] if row else 0,'configured':bool(row),**(json.loads(row[1]) if row else dict(connection_timeout=True,pwm_timeout=True))}
    @staticmethod
    def flags(p):return dict(contato=p['connection_timeout'],wifi=p['connection_timeout'],prazo=p['pwm_timeout'])
    def observed(self,device,refresh=False):
        if device=='cabeca':return (self.hardware.refresh() if refresh else self.hardware.snapshot())['head']
        if device in self.extra_members:
            arm=self.extra_members[device];return (arm.refresh() if refresh else arm.snapshot())['arm']
        trunk=self.trunk_binding.get('device')
        return (trunk.refresh() if refresh else trunk.snapshot())['trunk'] if trunk else {}
    def matches(self,p,h):
        flags=self.flags(p);s=h.get('seguranca') or {}
        return h.get('state')=='connected' and isinstance(h.get('age_s'),(int,float)) and h['age_s']<=5 and all(s.get(k) is v for k,v in flags.items()) and (all(flags.values()) or not str(h.get('firmware','')).startswith('V5.') or (h.get('firmware') in GLOBAL_VERSIONS and s.get('sem_prazo') is True))
    def snapshot(self):
        p=self.read();members={}
        for name in self.integrated():
            h=self.observed(name);members[name]={'state':h.get('state','not_configured'),'firmware':h.get('firmware'),'confirmed':self.matches(p,h),'timers':h.get('seguranca'),'age_s':h.get('age_s')}
        for name in {'braco_e','braco_d'}-set(self.extra_members):members[name]={'state':'not_integrated','confirmed':False,'reason':'Sem transporte fisico integrado; a politica global sera exigida ao integrar.'}
        return {**p,'members':members}
    def ensure(self,device):
        if device not in self.integrated():raise ValueError('Membro ainda nao integrado.')
        with self.lock:
            p=self.read()
            if not p['configured']:return
            h=self.observed(device,True);flags=self.flags(p)
            if self.matches(p,h):return
            if h.get('state')!='connected':raise ValueError('Membro sem resposta; politica de tempos nao confirmada.')
            if device=='cabeca':
                if h.get('firmware') not in GLOBAL_VERSIONS and not all(flags.values()):raise ValueError('Cabeca exige V5.26 para suspender tempos sem prazo.')
                if not h.get('seguranca') and all(flags.values()):return
                self.coordinator.control('seguranca',boot=h['boot_id'],session=h['sessao_pwm'],safety={**flags,'ttl_s':0 if all(flags.values()) else -1})
            elif device in self.extra_members:
                self.extra_members[device].control('seguranca',boot=h['boot_id'],session=h['sessao'],confirmed=True,safety=flags)
            else:
                trunk=self.trunk_binding['device']
                if h.get('firmware') not in NORMAL_APIS:raise ValueError('Tronco exige modo padrao para politica global.')
                trunk.control('seguranca',boot=h['boot_id'],session=h['sessao'],confirmed=True,safety=flags)
            if not self.matches(p,self.observed(device)):raise ValueError('Tempos nao confirmados pelo membro; nao houve repeticao.')
    def save(self,connection_timeout,pwm_timeout,revision):
        if type(connection_timeout) is not bool or type(pwm_timeout) is not bool:raise ValueError('Opcoes booleanas exigidas.')
        with self.lock:
            p=self.read()
            if type(revision) is not int or revision!=p['revision']:raise ValueError('Configuracao mudou; consulte antes de salvar.')
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('INSERT OR REPLACE INTO timing_policy(id,revision,data) VALUES(1,?,?)',(revision+1,json.dumps(dict(connection_timeout=connection_timeout,pwm_timeout=pwm_timeout))))
            results={}
            for device in self.integrated():
                try:self.ensure(device);results[device]='confirmed'
                except ValueError as e:results[device]=str(e)
                except Exception:results[device]='Sem confirmacao. Nao houve repeticao; reconecte explicitamente.'
            return {**self.snapshot(),'application':results}

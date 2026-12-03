"""Calibracoes versionadas no Python; senha derivada, sem texto claro."""
import hashlib,hmac,json,secrets,sqlite3,time,threading
from contextlib import closing
from pathlib import Path
from .catalogo import JOINTS

class Calibration:
    def __init__(self,path,auth_path):
        self.path=Path(path);self.auth_path=Path(auth_path);self.sessions={};self.attempts={};self.lock=threading.RLock()
    def login(self,password,peer):
        now=time.monotonic()
        with self.lock:
            trials=[x for x in self.attempts.get(peer,[]) if now-x<300]
            if len(trials)>=5:raise ValueError('Aguarde5 minutos antes de tentar novamente.')
            self.attempts[peer]=trials+[now]
            cfg=json.loads(self.auth_path.read_text())
            digest=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(cfg['salt']),cfg['iterations']).hex()
            if not hmac.compare_digest(digest,cfg['hash']):raise ValueError('Credencial invalida.')
            self.attempts.pop(peer,None);token=secrets.token_urlsafe(32);self.sessions[token]=now+600
            return token
    def authorized(self,token):return bool(token and self.sessions.get(token,0)>time.monotonic())
    def defaults(self):
        return {j['id']:{'min':j['min'],'max':j['max'],'rest':j['rest'],'initial':j['rest']} for j in JOINTS}
    def read(self):
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('CREATE TABLE IF NOT EXISTS calibration_revisions(revision INTEGER PRIMARY KEY,data TEXT NOT NULL,created_at TEXT DEFAULT CURRENT_TIMESTAMP)')
                row=db.execute('SELECT revision,data FROM calibration_revisions ORDER BY revision DESC LIMIT1'.replace('LIMIT1','LIMIT 1')).fetchone()
            values=self.defaults()
            if row:
                for id,fields in json.loads(row[1]).items():
                    if id in values:values[id].update({k:v for k,v in fields.items() if v is not None or values[id].get(k) is None})
            return {'revision':row[0] if row else 0,'joints':values}
    def approved_bounds(self):
        if not self.path.exists():return {}
        with self.lock,closing(sqlite3.connect(self.path)) as db:
            exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='servo_limit_overrides'").fetchone()
            return {id:dict(min=lo,max=hi) for id,lo,hi in db.execute('SELECT joint,min,max FROM servo_limit_overrides')} if exists else {}
    def save(self,changes,expected,extended=False):
        with self.lock:
            current=self.read();values=current['joints']
            if type(expected) is not int or expected!=current['revision']:raise ValueError('Revisao mudou; recarregue a calibracao.')
            if not isinstance(changes,dict) or not changes:raise ValueError('Informe articulacoes para alterar.')
            bounds=self.approved_bounds()
            for id,fields in changes.items():
                if id not in values or not isinstance(fields,dict) or set(fields)-{'min','max','rest','initial'}:raise ValueError('Junta/campo invalido; pinagem nao editavel.')
                if extended and (not fields or set(fields)-{'min','max'}):raise ValueError('Seguranca altera somente minimo e maximo.')
                v={**values[id],**fields}
                if any(type(x) is not int or not 0<=x<=180 for x in v.values()):raise ValueError('Angulos inteiros de0 a180 exigidos.')
                if not v['min']<=v['rest']<=v['max'] or not v['min']<=v['initial']<=v['max']:raise ValueError('Centro/inicial fora dos limites.')
                if not extended and id in bounds:
                    if v['min']<bounds[id]['min'] or v['max']>bounds[id]['max']:raise ValueError('Ajuste a cerca na aba Seguranca antes de ampliar a calibracao.')
                elif not extended and id.startswith('estomago.'):
                    from .tronco_spec import BY_JOINT
                    a=BY_JOINT[id]
                    if v['min']<a['min'] or v['max']>a['max']:raise ValueError('Limites do tronco nao podem ultrapassar a calibracao mecanica original.')
                elif not extended and id.startswith(('braco_e.','braco_d.')):
                    from .bracos_spec import calibration_axes
                    a=next(x for x in calibration_axes(id.split('.')[0][-1]) if x['joint']==id)
                    if v['min']<a['min'] or v['max']>a['max']:raise ValueError('Faixa do braco nao pode ultrapassar o codigo original.')
                values[id]=v
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('BEGIN IMMEDIATE')
                actual=db.execute('SELECT COALESCE(MAX(revision),0) FROM calibration_revisions').fetchone()[0]
                if actual!=expected:raise ValueError('Conflito de revisao.')
                if extended:
                    db.execute('CREATE TABLE IF NOT EXISTS servo_limit_overrides(joint TEXT PRIMARY KEY,min INTEGER NOT NULL,max INTEGER NOT NULL)')
                    db.executemany('INSERT INTO servo_limit_overrides(joint,min,max) VALUES(?,?,?) ON CONFLICT(joint) DO UPDATE SET min=excluded.min,max=excluded.max',[(id,values[id]['min'],values[id]['max']) for id in changes])
                db.execute('INSERT INTO calibration_revisions(revision,data) VALUES(?,?)',(actual+1,json.dumps(values)))
            return self.read()

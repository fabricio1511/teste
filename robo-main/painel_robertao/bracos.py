"""Bancada de um servo por sessao; somente alvos solicitados pelo operador."""
import ipaddress,json,re,threading,time
from pathlib import Path
from urllib.parse import urlsplit
from .bracos_spec import FIRMWARES,NORMAL_FIRMWARES,LIMIT_FIRMWARES,axes_for,calibration_axes
from .tronco import transport,TrunkDeviceRejected

class ArmError(ValueError):pass
class ArmCommunicationError(ArmError):pass

class Arm:
    def __init__(self,side,path,tx=transport):
        self.side=side;self.member='braco_'+side;self.path=Path(path);self.tx=tx
        self.lock=threading.Lock();self.owned=None;self.calibration=None
        self.observation={'state':'not_checked','observed_at':None}
    def config(self):
        c=json.loads(self.path.read_text(encoding='utf-8-sig'));u=urlsplit(c.get('url') or '');ip=ipaddress.IPv4Address(u.hostname or '')
        if ip not in ipaddress.IPv4Network('192.168.3.0/24') or ip.packed[-1] in {0,10,21,100,107,110,255} or u.scheme!='http' or u.port not in {None,80} or u.path not in {'','/'} or u.query or u.fragment or u.username or u.password or not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',c.get('mac') or '') or len(c.get('token',''))<32:raise ArmError('Identidade e IP reais do braco ainda nao configurados.')
        c['url']='http://'+str(ip);return c
    def validate(self,p,c):
        if not isinstance(p,dict) or p.get('firmware') not in FIRMWARES[self.side] or p.get('mac','').upper()!=c['mac'].upper() or p.get('membro')!=self.member or p.get('braco_api')!=FIRMWARES[self.side].get(p.get('firmware')):raise ArmError('Identidade/protocolo do braco divergente.')
        if any(type(p.get(k)) is not int for k in ['boot_id','sessao','ultimo_comando','eixo_ativo']) or any(type(p.get(k)) is not bool for k in ['armado','ativa','pausada','falha_pca_travada']):raise ArmError('Estado incompleto.')
        if p.get('pca_endereco')!=64 or p.get('frequencia_hz')!=50 or p.get('oscilador_hz')!=27000000 or p.get('pwm_direto') is not False:raise ArmError('Configuracao de sinal divergente.')
        s=p.get('seguranca',{})
        if s.get('api')!=1 or any(type(s.get(k)) is not bool for k in ['contato','wifi','prazo']):raise ArmError('Seguranca incompleta.')
        if not p['armado'] and (p['ativa'] or p['pausada']):raise ArmError('Controle ativo sem sessao armada.')
        rows=p.get('eixos',[])
        if len(rows)!=8:raise ArmError('Mapa incompleto.')
        extended=p['firmware'] in LIMIT_FIRMWARES
        if extended and p.get('limites_configuraveis_api')!=1:raise ArmError('Capacidade de limites configuraveis nao confirmada.')
        normal=p['firmware'] in NORMAL_FIRMWARES
        if normal and (p.get('modo_padrao') is not True or p['eixo_ativo']!=-1):raise ArmError('Modo completo divergente.')
        if p['armado'] and ((not normal and not 0<=p['eixo_ativo']<8) or p['ativa']==p['pausada']):raise ArmError('Sessao inconsistente.')
        for a,r in zip(axes_for(self.side,p['firmware']),rows):
            fields=dict(id=a['id'],nome=a['firmware_name'],canal=a['channel'],min=a['min'],max=a['max'],neutro=a['rest'])
            fields.update(dict(pulso_min_us=544,pulso_max_us=2400) if self.side=='e' else dict(pulso_unidade=a['pulse_unit'],pulso_min=a['pulse_min'],pulso_max=a['pulse_max'],pulso_invertido=a['inverted']))
            if any(r.get(k)!=v or type(r.get(k)) is not type(v) for k,v in fields.items()):raise ArmError('Canal, pulso ou calibracao divergente.')
            if p['armado'] and (normal or p['eixo_ativo']==a['id']):
                lo,hi=r.get('limite_min'),r.get('limite_max')
                if type(lo) is not int or type(hi) is not int or not (0 if extended else a['min'])<=lo<=hi<=(180 if extended else a['max']) or any(type(r.get(k)) is not int or not lo<=r[k]<=hi for k in ['atual_comandado','destino']):raise ArmError('Posicao fora da sessao.')
            elif r.get('atual_comandado')!=-1 or r.get('destino')!=-1:raise ArmError('Saida fora do eixo escolhido.')
        return p
    def snapshot(self):
        h=dict(self.observation);h['age_s']=round(time.time()-h['observed_at'],2) if h.get('observed_at') else None
        try:c=self.config();approved=c.get('liberar_bancada') is True and c.get('sinais_pca_confirmados') is True
        except (OSError,ValueError,TypeError):approved=False
        ready=approved and h.get('state')=='connected' and h['age_s'] is not None and h['age_s']<=5 and not h.get('falha_pca_travada')
        return {'arm':h,'axes':axes_for(self.side,h.get('firmware')),'can_control':bool(ready),'one_axis_only':h.get('firmware') not in NORMAL_FIRMWARES,'standard_mode':h.get('firmware') in NORMAL_FIRMWARES,'physical_power_cut':False,'right_pending':self.side=='d' and not ready,'speed_min':0,'speed_max':180}
    def refresh(self,blocking=True):
        if not self.lock.acquire(blocking=blocking):return self.snapshot()
        try:
            try:c=self.config()
            except (OSError,ValueError,TypeError):self.observation={'state':'not_configured','observed_at':time.time()};return self.snapshot()
            try:self.observation={**self.validate(self.tx(c,'/api/servos/status'),c),'state':'connected','observed_at':time.time()}
            except json.JSONDecodeError:self.observation={'state':'invalid_response','observed_at':time.time()}
            except ValueError:self.observation={'state':'identity_mismatch','observed_at':time.time()}
            except Exception:self.observation={'state':'unavailable','observed_at':time.time(),'incerto':self.observation.get('incerto',False)}
            return self.snapshot()
        finally:self.lock.release()
    def failure(self,incerto=False):
        self.owned=None;self.observation={'state':'unavailable','observed_at':time.time(),'incerto':incerto}
        raise ArmCommunicationError('Braco sem confirmacao. Nenhum comando sera repetido; conecte e libere explicitamente.') from None
    def control(self,action,axis=0,angle=None,speed=10,duration=60,boot=None,session=None,confirmed=False,safety=None,targets=None,resume_command=None):
        if self.observation.get('firmware') in NORMAL_FIRMWARES:
            from .bracos_normal import control_normal
            return control_normal(self,action,axis,angle,speed,duration,boot,session,confirmed,safety,targets,resume_command)
        if resume_command is not None:raise ArmError('Retomada exige firmware de controle conjunto.')
        if targets is not None:raise ArmError('Controle conjunto requer firmware padrao; conecte novamente.')
        if action not in {'habilitar','alvo','contato','parar','desabilitar_pwm','seguranca'} or type(axis) is not int or not 0<=axis<8 or type(speed) is not int or not 0<=speed<=180 or type(duration) is not int or duration not in {15,30,60,120,300}:raise ArmError('Comando invalido.')
        if action in {'habilitar','desabilitar_pwm','seguranca'} and confirmed is not True:raise ArmError('Conferencia presencial obrigatoria.')
        a=calibration_axes(self.side)[axis]
        if action=='alvo':
            if type(angle) is not int or not a['min']<=angle<=a['max']:raise ArmError('Angulo fora dos limites reais.')
        elif angle is not None:raise ArmError('Esta acao nao recebe angulo.')
        if action=='seguranca':
            if not isinstance(safety,dict) or set(safety)!={'contato','wifi','prazo'} or any(type(v) is not bool for v in safety.values()):raise ArmError('Configuracao de tempos invalida.')
        elif safety is not None:raise ArmError('Seguranca fora da acao restrita.')
        with self.lock:
            c=self.config()
            if c.get('liberar_bancada') is not True or c.get('sinais_pca_confirmados') is not True:raise ArmError('Bancada fisica ainda nao liberada.')
            try:p=self.validate(self.tx(c,'/api/servos/status'),c)
            except Exception:self.failure()
            self.observation={**p,'state':'connected','observed_at':time.time()}
            if type(boot) is not int or type(session) is not int or p['boot_id']!=boot or p['sessao']!=session:raise ArmError('Boot/sessao mudou; conecte novamente.')
            a=axes_for(self.side,p['firmware'])[axis]
            if action in {'habilitar','alvo','contato'} and p['falha_pca_travada']:raise ArmError('Falha da PCA travada. Nao repetir liberacao; conferir hardware com potencia desligada.')
            if action=='habilitar' and p['armado'] and (not p['pausada'] or p['eixo_ativo']!=axis):raise ArmError('Desligue os sinais antes de trocar o servo.')
            if action in {'alvo','contato'} and (not p['ativa'] or self.owned!=(boot,session,axis) or p['eixo_ativo']!=axis):raise ArmError('Servo nao pertence a sessao liberada.')
            data=dict(acao='alvos' if action=='alvo' else action,eixo=axis,boot_id=boot,sessao_pwm=session,comando_id=p['ultimo_comando']+1,velocidade=speed,duracao_s=duration)
            if action=='habilitar':
                v=self.calibration.read()['joints'][a['joint']] if self.calibration else dict(min=a['min'],max=a['max'],initial=a['rest'])
                hard=calibration_axes(self.side)[axis]
                if not hard['min']<=v['min']<=v['initial']<=v['max']<=hard['max']:raise ArmError('Calibracao fora da cerca autorizada.')
                v={**v,'min':max(a['min'],v['min']),'max':min(a['max'],v['max'])}
                if not v['min']<=v['initial']<=v['max']:raise ArmError('Inicial incompativel com o firmware instalado.')
                if p['armado'] and not v['min']<=p['eixos'][axis]['atual_comandado']<=v['max']:raise ArmError('Faixa exclui posicao atual; sem retorno automatico.')
                data.update(confirmacao='BRACO_'+('ESQUERDO' if self.side=='e' else 'DIREITO')+'_UM_SERVO_CONFERIDO',limite_min=v['min'],limite_max=v['max'],inicial=v['initial'])
            if action=='alvo':
                r=p['eixos'][axis]
                if not r['limite_min']<=angle<=r['limite_max']:raise ArmError('Alvo fora da calibracao da sessao.')
                data['t_'+str(axis)]=angle
            if action=='seguranca':data.update({'seg_'+k:int(v) for k,v in safety.items()})
            if action in {'parar','desabilitar_pwm'}:self.owned=None
            try:
                ack=self.validate(self.tx(c,'/api/manual/controle',data),c)
                if ack['boot_id']!=boot or ack['sessao']!=session+(action=='habilitar') or ack['ultimo_comando']!=data['comando_id']:raise ArmError('ACK divergente.')
                if action in {'habilitar','alvo','contato'} and (not ack['ativa'] or not ack['armado'] or ack['eixo_ativo']!=axis):raise ArmError('Sessao nao confirmada.')
                if action=='habilitar' and (ack['eixos'][axis]['limite_min']!=data['limite_min'] or ack['eixos'][axis]['limite_max']!=data['limite_max']):raise ArmError('Faixa nao confirmada.')
                if action=='alvo' and ack['eixos'][axis]['destino']!=angle:raise ArmError('Alvo nao confirmado.')
                if action=='desabilitar_pwm' and (ack['armado'] or ack['ativa'] or ack.get('pwm_off_confirmados')!=16):raise ArmError('FULL-OFF nao confirmado.')
                if action=='parar' and ack['ativa']:raise ArmError('Pausa nao confirmada.')
                if action=='seguranca' and any(ack['seguranca'].get(k)!=v for k,v in safety.items()):raise ArmError('Tempos nao confirmados.')
            except TrunkDeviceRejected as e:
                self.owned=None
                try:self.observation={**self.validate(self.tx(c,'/api/servos/status'),c),'state':'connected','observed_at':time.time()}
                except Exception:self.observation={'state':'unavailable','observed_at':time.time()}
                raise ArmError(str(e)) from None
            except Exception:self.failure(True)
            if action=='habilitar':self.owned=(boot,ack['sessao'],axis)
            self.observation={**ack,'state':'connected','observed_at':time.time()};return self.snapshot()

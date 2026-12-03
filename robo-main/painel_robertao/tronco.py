"""Executor de bancada do tronco, independente do lock da cabeca; sem retries."""
import json,ipaddress,re,threading,time
from pathlib import Path
from urllib.parse import urlsplit,urlencode
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from .tronco_normal import NORMAL_APIS,DIRECT_FIRMWARES,validate_normal,control_normal
from .tronco_spec import AXES,FIRMWARE,AMPLITUDE_FIRMWARE,amplitude_max,window
from firmware_equivalente import normalizar

class TrunkCommunicationError(ValueError):pass
class TrunkRangeError(ValueError):pass
class TrunkHardwareError(ValueError):pass
class TrunkDeviceRejected(ValueError):pass

PCA_BLOCK_REASON='ESP32 conectada, mas ha uma falha da PCA travada. Confira VCC logico, GND, SDA/SCL e endereco0x40; apos conferir, reinicie somente a ESP32 com a potencia dos servos desligada. Conectar nao limpa esse bloqueio.'
OE_BLOCK_REASON='OE do tronco desconectado ou nao confirmado. O firmware precisa do OE para bloquear as saidas em falhas da PCA.'
PCA_REJECTIONS={
    'pca_off_nao_confirmado':'A placa respondeu, mas nao confirmou FULL-OFF na PCA. Nao comprova cancelamento dos sinais; use o corte fisico.',
    'pca_ausente_ou_travada':'A ESP32 respondeu, mas recusou a liberacao: PCA ausente ou com falha travada. Confira a comunicacao da PCA; nao repita a liberacao.',
    'falha_habilitacao':'A ESP32 respondeu, mas nao concluiu a habilitacao da PCA. Nao houve repeticao; confira o estado antes de retomar.',
    'falha_pca':'A ESP32 respondeu e detectou falha na PCA. Movimento bloqueado; confira o estado e a comunicacao da placa.',
    'pca_off_nao_confirmado_oe_bloqueado':'A ESP32 respondeu, mas nao confirmou FULL-OFF na PCA. O estado do sinal OE na placa nao comprova corte de potencia.'}

def transport(config,path,data=None):
    req=Request(config['url']+path,data=urlencode(data).encode('ascii') if data is not None else None,
                headers={'X-Robertao-Token':config['token'],'Content-Type':'application/x-www-form-urlencoded'})
    try:
        with build_opener(ProxyHandler({})).open(req,timeout=.8) as response:
            return normalizar(json.loads(response.read(24000)))
    except HTTPError as error:
        if data is not None and error.code==503:
            try:code=json.loads(error.read(2048)).get('erro')
            except (ValueError,AttributeError):code=None
            if isinstance(code,str) and code in PCA_REJECTIONS:
                error.close()
                raise TrunkDeviceRejected(PCA_REJECTIONS[code]) from None
        error.close()
        raise

class Trunk:
    def __init__(self,path,tx=transport):
        self.path=Path(path);self.tx=tx;self.lock=threading.Lock();self.observation={'state':'not_checked','observed_at':None}
        self.owned=None
    def config(self):
        cfg=json.loads(self.path.read_text(encoding='utf-8-sig'));url=urlsplit(cfg.get('url') or '')
        ip=ipaddress.IPv4Address(url.hostname or '')
        if (ip not in ipaddress.IPv4Network('192.168.3.0/24') or ip.packed[-1] in {0,10,21,100,107,255}
            or url.scheme!='http' or url.port not in {None,80} or url.path not in {'','/'} or url.query or url.fragment or url.username or url.password
            or not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',cfg.get('mac') or '') or len(cfg.get('token',''))<32):
            raise ValueError('Configurar IP e MAC reais do tronco no backend.')
        cfg['url']='http://'+str(ip);return cfg
    def validate(self,p,cfg):
        if isinstance(p,dict) and p.get('firmware') in NORMAL_APIS:return validate_normal(p,cfg)
        apis={FIRMWARE:1,AMPLITUDE_FIRMWARE:2}
        if not isinstance(p,dict) or p.get('firmware') not in apis or p.get('mac','').upper()!=cfg['mac'].upper() or p.get('bancada_api')!=apis[p['firmware']] or p.get('somente_bancada') is not True:
            raise ValueError('Identidade/firmware de bancada do tronco nao confirmado.')
        if any(type(p.get(k)) is not int for k in ['boot_id','sessao','ultimo_comando','eixo_ativo']) or type(p.get('armado')) is not bool or type(p.get('ativa')) is not bool or type(p.get('pausada')) is not bool:
            raise ValueError('Estado incompleto do tronco.')
        rows=p.get('eixos',[])
        if len(rows)!=6:raise ValueError('Mapa incompleto do tronco.')
        for a,row in zip(AXES,rows):
            amp=row.get('amplitude') if p['firmware']==AMPLITUDE_FIRMWARE else 2
            low,high=window(a,amp)
            if any(row.get(k)!=v for k,v in {'id':a['id'],'canal':a['channel'],'nome':a['firmware_name'],'min':a['min'],'max':a['max'],'neutro':a['rest'],'teste_min':low,'teste_max':high}.items()):
                raise ValueError('Mapa/limites do tronco divergentes; controle bloqueado.')
            if p['armado']:
                if not 0<=p['eixo_ativo']<6 or p['ativa']==p['pausada']:raise ValueError('Estado de bancada inconsistente.')
                if a['id']==p['eixo_ativo']:
                    if any(type(row.get(k)) is not int or not low<=row[k]<=high for k in ['atual_comandado','destino']):raise ValueError('Posicao comandada fora da bancada.')
                elif row.get('atual_comandado')!=-1 or row.get('destino')!=-1:raise ValueError('Mais de um eixo com PWM no tronco.')
        return p
    def snapshot(self):
        o=dict(self.observation);o['age_s']=round(time.time()-o['observed_at'],2) if o.get('observed_at') else None
        try:
            c=self.config()
            oe_confirmado=c.get('oe_gpio27_confirmado') is True
            approved=c.get('liberar_bancada') is True and oe_confirmado
        except (ValueError,OSError,TypeError):
            approved=False
            oe_confirmado=None
        ready=o.get('state')=='connected' and o['age_s'] is not None and o['age_s']<=5 and approved and o.get('falha_pca_travada') is not True
        axes=[]
        for a in AXES:
            row=(o.get('eixos') or [None]*6)[a['id']] if o.get('state')=='connected' else None
            amp=(row or {}).get('amplitude',2);lo,hi=window(a,amp)
            if o.get('firmware') in NORMAL_APIS:lo,hi=row['teste_min'],row['teste_max']
            axes.append({**a,'amplitude':amp,'amplitude_max':amplitude_max(a),'test_min':lo,'test_max':hi})
        return {'trunk':o,'axes':axes,'can_control':ready,'hardware_block_reason':PCA_BLOCK_REASON if o.get('falha_pca_travada') is True else OE_BLOCK_REASON if oe_confirmado is False else None,'can_adjust_amplitude':o.get('firmware')==AMPLITUDE_FIRMWARE and o.get('state')=='connected','standard_mode':o.get('firmware') in NORMAL_APIS,'bench_only':o.get('firmware') not in NORMAL_APIS,'speed_min':0 if o.get('firmware') in DIRECT_FIRMWARES else 1,'speed_max':180 if o.get('firmware') in NORMAL_APIS else 5,'physical_power_cut':False}
    def refresh(self,blocking=True):
        if not self.lock.acquire(blocking=blocking):return self.snapshot()
        try:
            try:cfg=self.config()
            except (ValueError,OSError,TypeError):self.observation={'state':'not_configured','observed_at':time.time()};return self.snapshot()
            try:
                p=self.validate(self.tx(cfg,'/api/servos/status'),cfg)
                self.observation={**p,'state':'connected','observed_at':time.time()}
            except json.JSONDecodeError:self.observation={'state':'invalid_response','observed_at':time.time()}
            except ValueError:self.observation={'state':'identity_mismatch','observed_at':time.time()}
            except Exception:self.observation={'state':'unavailable','observed_at':time.time(),'incerto':self.observation.get('incerto',False)}
            return self.snapshot()
        finally:self.lock.release()
    def failure(self,incerto=False):
        self.owned=None;self.observation={'state':'unavailable','observed_at':time.time(),'incerto':incerto}
        raise TrunkCommunicationError('Tronco sem confirmacao. Nenhum comando sera repetido; conecte e libere explicitamente.') from None
    def control(self,action,axis=0,angle=None,speed=1,duration=60,boot=None,session=None,confirmed=False,amplitude=None,targets=None,safety=None,resume_command=None):
        if self.observation.get('firmware') in NORMAL_APIS:return control_normal(self,action,axis,angle,speed,duration,boot,session,confirmed,amplitude,targets,safety,resume_command)
        if resume_command is not None:raise ValueError('Retomada exige firmware de controle conjunto.')
        if targets is not None or safety is not None:raise ValueError('Modo padrao exige V6.4.')
        if action not in {'habilitar','alvo','contato','parar','desabilitar_pwm'}:raise ValueError('Acao invalida.')
        if type(axis) is not int or not 0<=axis<6 or type(speed) is not int or not 1<=speed<=5 or type(duration) is not int or duration not in {15,30,60}:raise ValueError('Bancada: um eixo, velocidade1-5 e prazo15/30/60s.')
        a=AXES[axis]
        if amplitude is not None:
            if action!='habilitar':raise TrunkRangeError('Amplitude somente ao liberar uma sessao explicitamente.')
            try:window(a,amplitude)
            except ValueError:raise TrunkRangeError('Amplitude fora dos limites reais deste servo.') from None
        requested_amplitude=2 if amplitude is None else amplitude
        if action=='alvo':
            if type(angle) is not int or not a['min']<=angle<=a['max']:raise ValueError('Alvo fora dos limites calibrados.')
        elif angle is not None:raise ValueError('Esta acao nao pode enviar angulo.')
        if action in {'habilitar','desabilitar_pwm'} and confirmed is not True:raise ValueError('Conferencia presencial obrigatoria.')
        with self.lock:
            cfg=self.config()
            if cfg.get('liberar_bancada') is not True or cfg.get('oe_gpio27_confirmado') is not True:raise ValueError('Bancada fisica do tronco ainda nao liberada.')
            try:p=self.validate(self.tx(cfg,'/api/servos/status'),cfg)
            except ValueError:raise
            except Exception:self.failure()
            self.observation={**p,'state':'connected','observed_at':time.time()}
            if action in {'habilitar','alvo','contato'} and p.get('falha_pca_travada') is True:
                self.owned=None
                raise TrunkHardwareError(PCA_BLOCK_REASON)
            if type(boot) is not int or type(session) is not int or boot!=p['boot_id'] or session!=p['sessao']:raise ValueError('Boot/sessao mudou; conecte novamente.')
            if action=='habilitar' and p['firmware']==FIRMWARE and requested_amplitude!=2:raise TrunkRangeError('Amplitude ajustavel exige V6.3 instalada; V6.2 permanece em2 graus.')
            if action in {'alvo','contato'} and (not p['ativa'] or not p['armado'] or p['eixo_ativo']!=axis or self.owned!=(boot,session,axis)):
                raise ValueError('Eixo nao pertence a sessao liberada neste backend.')
            if action=='habilitar' and p['armado'] and (not p['pausada'] or p['eixo_ativo']!=axis):raise ValueError('Desligue os sinais antes de trocar o eixo.')
            if action=='habilitar' and p['armado']:
                lo,hi=window(a,requested_amplitude)
                if not lo<=p['eixos'][axis]['atual_comandado']<=hi:raise TrunkRangeError('A faixa proposta exclui a posicao atual. Aumente a amplitude ou retorne manualmente antes de reduzir; nao ha retorno automatico.')
            if action=='alvo' and not p['eixos'][axis]['teste_min']<=angle<=p['eixos'][axis]['teste_max']:raise TrunkRangeError('Alvo fora da faixa liberada para esta sessao.')
            data={'acao':'alvos' if action=='alvo' else action,'eixo':axis,'velocidade':speed,'duracao_s':duration,'boot_id':boot,'sessao_pwm':session,'comando_id':p['ultimo_comando']+1}
            if action=='habilitar':data['confirmacao']='TRONCO_UM_EIXO_CONFERIDO'
            if action=='habilitar' and p['firmware']==AMPLITUDE_FIRMWARE:data['amplitude_graus']=requested_amplitude
            if action=='alvo':data['t_'+str(axis)]=angle
            if action in {'parar','desabilitar_pwm'}:self.owned=None
            try:
                ack=self.validate(self.tx(cfg,'/api/manual/controle',data),cfg)
                if ack['boot_id']!=boot or ack['sessao']!=session+(action=='habilitar') or ack['ultimo_comando']!=data['comando_id']:raise ValueError('ACK divergente')
                if action=='habilitar' and (not ack['ativa'] or not ack['armado'] or ack['eixo_ativo']!=axis):raise ValueError('Habilitacao nao confirmada')
                if action=='habilitar' and ack['firmware']==AMPLITUDE_FIRMWARE and ack['eixos'][axis]['amplitude']!=requested_amplitude:raise ValueError('Amplitude nao confirmada')
                if action in {'alvo','contato'} and (not ack['ativa'] or not ack['armado'] or ack['eixo_ativo']!=axis):raise ValueError('Sessao encerrada')
                if action=='desabilitar_pwm' and (ack['armado'] or ack['ativa'] or ack['pausada'] or ack.get('pwm_off_confirmados')!=16):raise ValueError('PWM OFF nao confirmado')
                if action=='parar' and ack['ativa']:raise ValueError('Pausa nao confirmada')
            except TrunkDeviceRejected as error:
                self.owned=None
                try:
                    current=self.validate(self.tx(cfg,'/api/servos/status'),cfg)
                    self.observation={**current,'state':'connected','observed_at':time.time()}
                except Exception:self.observation={'state':'unavailable','observed_at':time.time()}
                raise TrunkHardwareError(str(error)) from None
            except Exception:self.failure(True)
            if action=='habilitar':self.owned=(boot,ack['sessao'],axis)
            self.observation={**ack,'state':'connected','observed_at':time.time()}
            return self.snapshot()

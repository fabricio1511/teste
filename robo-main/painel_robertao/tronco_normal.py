"""Contrato do modo padrao; as cercas mecanicas originais nao sao configuraveis."""
import time
from .tronco_spec import AXES
DIRECT_FIRMWARE='V6.5-CONTROLE-TOTAL-2026-11-19'
NORMAL_FIRMWARE='V6.4-PADRAO-TRONCO-2026-11-19'

LIMIT_FIRMWARE='V6.6-LIMITES-TRONCO-2026-11-23'
DIAGNOSTIC_FIRMWARE="V6.7-DIAGNOSTICO-TRONCO-2026-11-26"
LIMIT_FIRMWARES={LIMIT_FIRMWARE,DIAGNOSTIC_FIRMWARE}
DIRECT_FIRMWARES={DIRECT_FIRMWARE,*LIMIT_FIRMWARES}
NORMAL_APIS={DIAGNOSTIC_FIRMWARE:4,LIMIT_FIRMWARE:4,NORMAL_FIRMWARE:3,DIRECT_FIRMWARE:4}
# Contato/alvos reaproveitam o status do ACK anterior (mesma sessao ativa, ate 0,6 s): um pedido
# por contato em vez de dois. Assim o intervalo entre contatos fica bem abaixo do vigia de 1 s da
# placa. O firmware continua conferindo boot, sessao, numero do comando e limites em cada pedido.
FRESCOR_ACK_S=0.6

def validate_normal(p,cfg):
    if p.get('mac','').upper()!=cfg['mac'].upper() or p.get('bancada_api')!=NORMAL_APIS.get(p.get('firmware')) or p.get('modo_padrao') is not True:raise ValueError('Identidade do tronco padrao divergente.')
    if any(type(p.get(k)) is not int for k in ['boot_id','sessao','ultimo_comando']) or any(type(p.get(k)) is not bool for k in ['armado','ativa','pausada']):raise ValueError('Status incompleto.')
    extended=p.get('firmware') in LIMIT_FIRMWARES
    if extended and p.get('limites_configuraveis_api')!=1:raise ValueError('Limites configuraveis nao confirmados.')
    if p['armado'] and (p['ativa']==p['pausada'] or p.get('eixo_ativo')!=-1):raise ValueError('Estado inconsistente.')
    if not isinstance(p.get('seguranca'),dict) or p['seguranca'].get('api')!=1 or any(type(p['seguranca'].get(k)) is not bool for k in ['contato','wifi','prazo']):raise ValueError('Seguranca incompleta.')
    if len(p.get('eixos',[]))!=6:raise ValueError('Mapa incompleto.')
    for a,r in zip(AXES,p['eixos']):
        if any(r.get(k)!=v for k,v in {'id':a['id'],'canal':a['channel'],'nome':a['firmware_name'],'min':a['min'],'max':a['max'],'neutro':a['rest']}.items()):raise ValueError('Calibracao mecanica divergente.')
        lo,hi=r.get('teste_min'),r.get('teste_max')
        if type(lo) is not int or type(hi) is not int or not (0 if extended else a['min'])<=lo<=hi<=(180 if extended else a['max']):raise ValueError('Faixa invalida.')
        if p['armado'] and any(type(r.get(k)) is not int or not lo<=r[k]<=hi for k in ['atual_comandado','destino']):raise ValueError('Pose invalida.')
    return p

def control_normal(self,action,axis=0,angle=None,speed=1,duration=60,boot=None,session=None,confirmed=False,amplitude=None,targets=None,safety=None,resume_command=None):
    from .tronco import TrunkHardwareError,TrunkDeviceRejected,PCA_BLOCK_REASON
    if action not in {'habilitar','alvo','alvos','contato','parar','desabilitar_pwm','seguranca'}:raise ValueError('Acao invalida.')
    if type(speed) is not int or not 0<=speed<=180 or type(duration) is not int or duration not in {15,30,60,120,300}:raise ValueError('Velocidade ou prazo invalido.')
    if amplitude is not None:raise ValueError('Modo padrao usa limites reais, sem amplitude de bancada.')
    targets=dict(targets or {})
    if action=='alvo':
        if type(axis) is not int or not 0<=axis<6:raise ValueError('Eixo invalido.')
        targets[str(axis)]=angle
    elif angle is not None:raise ValueError('Angulo fora de acao de movimento.')
    if action not in {'alvo','alvos'} and targets:raise ValueError('Esta acao nao aceita alvos.')
    for key,value in targets.items():
        if key not in {str(i) for i in range(6)} or type(value) is not int or not 0<=value<=180:raise ValueError('Alvo fora da calibracao original.')
    if action in {'habilitar','desabilitar_pwm','seguranca'} and confirmed is not True:raise ValueError('Conferencia obrigatoria.')
    if action=='seguranca' and (not isinstance(safety,dict) or set(safety)!={'contato','wifi','prazo'} or any(type(v) is not bool for v in safety.values())):raise ValueError('Seguranca invalida.')
    with self.lock:
        cfg=self.config()
        if cfg.get('liberar_bancada') is not True or cfg.get('oe_gpio27_confirmado') is not True:raise ValueError('Tronco nao liberado.')
        cache=getattr(self,'ultimo_ack',None);self.ultimo_ack=None
        if action in {'alvo','alvos','contato'} and cache and time.monotonic()-cache[0]<=FRESCOR_ACK_S and cache[1].get('boot_id')==boot and cache[1].get('sessao')==session and cache[1].get('ativa') is True:p=cache[1]
        else:
            try:p=self.validate(self.tx(cfg,'/api/servos/status'),cfg)
            except Exception:self.failure()
        self.observation={**p,'state':'connected','observed_at':time.time()}
        if p['firmware'] not in NORMAL_APIS or type(boot) is not int or type(session) is not int or p['boot_id']!=boot or p['sessao']!=session:raise ValueError('Boot/sessao mudou.')
        if speed==0 and p['firmware'] not in DIRECT_FIRMWARES:raise ValueError('Velocidade0/direta exige V6.5 instalada; use1-180 na V6.4.')
        if action in {'habilitar','alvo','alvos','contato'} and p.get('falha_pca_travada'):raise TrunkHardwareError(PCA_BLOCK_REASON)
        if resume_command is not None and (
            action!='habilitar' or p['ultimo_comando']!=resume_command or
            p['armado'] is not True or p['pausada'] is not True or p.get('pca_online') is not True or
            any(p.get('seguranca',{}).get(k) is not True for k in ('contato','wifi'))
        ):raise TrunkHardwareError('A pausa do membro mudou; libere manualmente.')
        extended=p['firmware'] in LIMIT_FIRMWARES
        data={'acao':'alvos' if action in {'alvo','alvos'} else action,'boot_id':boot,'sessao_pwm':session,'comando_id':p['ultimo_comando']+1,'velocidade':speed,'duracao_s':duration}
        if action=='habilitar':
            if p['armado'] and not p['pausada']:raise ValueError('Sessao ja ativa.')
            values=self.calibration.read()['joints'] if getattr(self,'calibration',None) else {}
            for a in AXES:
                v=values.get(a['joint'],dict(min=a['min'],max=a['max'],rest=a['rest'],initial=a['rest']))
                if not (0 if extended else a['min'])<=v['min']<=v['rest']<=v['max']<=(180 if extended else a['max']) or not v['min']<=v['initial']<=v['max']:raise ValueError('Faixa exige firmware com limites configuraveis; nenhum comando enviado.')
                if p['armado'] and not v['min']<=p['eixos'][a['id']]['atual_comandado']<=v['max']:raise ValueError('Nova faixa exclui a posicao atual.')
                initial=p['eixos'][a['id']]['atual_comandado'] if resume_command is not None else v['initial']
                for prefix,value in [('lo',v['min']),('hi',v['max']),('ce',v['rest']),('in',initial)]:data[f'{prefix}_{a["id"]}']=value
            data['confirmacao']='TRONCO_COMPLETO_CONFERIDO'
        if action in {'alvo','alvos','contato'}:
            if not p['ativa']:
                raise TrunkHardwareError('Controle pausado pelo firmware: '+str(p.get('motivo') or 'motivo nao informado'))
            if self.owned!=(boot,session,'all'):raise ValueError('Libere explicitamente os seis eixos.')
            for key,value in targets.items():
                r=p['eixos'][int(key)]
                if not r['teste_min']<=value<=r['teste_max']:raise ValueError('Alvo fora da calibracao da sessao.')
                data['t_'+key]=value
        if action=='seguranca':data.update({'seg_'+k:int(v) for k,v in safety.items()})
        if action in {'parar','desabilitar_pwm'}:self.owned=None
        try:
            ack=self.validate(self.tx(cfg,'/api/manual/controle',data),cfg)
            if ack['firmware']!=p['firmware'] or ack['boot_id']!=boot or ack['sessao']!=session+(action=='habilitar') or ack['ultimo_comando']!=data['comando_id']:raise ValueError('ACK divergente.')
            if action=='habilitar' and (not ack['armado'] or not ack['ativa']):raise ValueError('Habilitacao incompleta.')
            if action in {'alvo','alvos','contato'} and (not ack['ativa'] or not ack['armado']):raise ValueError('Sessao interrompida.')
            if action in {'alvo','alvos'} and any(ack['eixos'][int(k)]['destino']!=v for k,v in targets.items()):raise ValueError('Alvo nao confirmado.')
            if action=='parar' and ack['ativa']:raise ValueError('Pausa nao confirmada.')
            if action=='habilitar':
                for a in AXES:
                    r=ack['eixos'][a['id']]
                    if r['teste_min']!=data[f'lo_{a["id"]}'] or r['teste_max']!=data[f'hi_{a["id"]}']:raise ValueError('Calibracao nao confirmada.')
            if action=='desabilitar_pwm' and (ack['armado'] or ack.get('pwm_off_confirmados')!=16):raise ValueError('Cancelamento nao confirmado.')
            if action=='seguranca' and any(ack.get('seguranca',{}).get(k)!=v for k,v in safety.items()):raise ValueError('Seguranca nao confirmada.')
        except TrunkDeviceRejected as error:
            self.owned=None
            try:self.observation={**self.validate(self.tx(cfg,'/api/servos/status'),cfg),'state':'connected','observed_at':time.time()}
            except Exception:self.observation={'state':'unavailable','observed_at':time.time()}
            raise TrunkHardwareError(str(error)) from None
        except Exception:self.failure(True)
        if action=='habilitar':self.owned=(boot,ack['sessao'],'all')
        if action in {'habilitar','alvo','alvos','contato'} and ack.get('ativa') is True:self.ultimo_ack=(time.monotonic(),ack)
        self.observation={**ack,'state':'connected','observed_at':time.time()}
        return self.snapshot()

"""Sessao completa por braco, sem adotar sessoes ou repetir comandos incertos."""
import time
from .bracos_spec import NORMAL_FIRMWARES,LIMIT_FIRMWARES,axes_for
from .bracos import ArmError
from .tronco import TrunkDeviceRejected
# Contato/alvos reaproveitam o status do ACK anterior (mesma sessao ativa, ate 0,6 s): um pedido
# por contato em vez de dois. Assim o intervalo entre contatos fica bem abaixo do vigia de 1 s da
# placa. O firmware continua conferindo boot, sessao, numero do comando e limites em cada pedido.
FRESCOR_ACK_S=0.6

def control_normal(self,action,axis,angle,speed,duration,boot,session,confirmed,safety,targets,resume_command=None):
    if action not in {'habilitar','alvo','alvos','contato','parar','desabilitar_pwm','seguranca'} or type(speed) is not int or not 0<=speed<=180 or type(duration) is not int or duration not in {15,30,60,120,300}:raise ArmError('Comando invalido.')
    if targets is not None and not isinstance(targets,dict):raise ArmError('Alvos invalidos.')
    targets=dict(targets or {})
    if action=='alvo':
        if targets or type(axis) is not int or not 0<=axis<8:raise ArmError('Eixo invalido.')
        targets[str(axis)]=angle
    elif angle is not None:raise ArmError('Angulo fora de acao de movimento.')
    if action not in {'alvo','alvos'} and targets:raise ArmError('Esta acao nao recebe alvos.')
    if action=='alvos' and not targets:raise ArmError('Informe ao menos um alvo.')
    if any(k not in {str(i) for i in range(8)} or type(v) is not int for k,v in targets.items()):raise ArmError('Alvo invalido.')
    if action in {'habilitar','desabilitar_pwm','seguranca'} and confirmed is not True:raise ArmError('Conferencia presencial obrigatoria.')
    if action=='seguranca':
        if not isinstance(safety,dict) or set(safety)!={'contato','wifi','prazo'} or any(type(v) is not bool for v in safety.values()):raise ArmError('Tempos invalidos.')
    elif safety is not None:raise ArmError('Seguranca fora da acao restrita.')
    with self.lock:
        c=self.config()
        if c.get('liberar_bancada') is not True or c.get('sinais_pca_confirmados') is not True:raise ArmError('Controle fisico nao liberado.')
        cache=getattr(self,'ultimo_ack',None);self.ultimo_ack=None
        if action in {'alvo','alvos','contato'} and cache and time.monotonic()-cache[0]<=FRESCOR_ACK_S and cache[1].get('boot_id')==boot and cache[1].get('sessao')==session and cache[1].get('ativa') is True:p=cache[1]
        else:
            try:p=self.validate(self.tx(c,'/api/servos/status'),c)
            except Exception:self.failure()
        self.observation={**p,'state':'connected','observed_at':time.time()}
        if p['firmware'] not in NORMAL_FIRMWARES or type(boot) is not int or type(session) is not int or (boot,session)!=(p['boot_id'],p['sessao']):raise ArmError('Firmware/boot/sessao mudou; conecte novamente.')
        if action in {'habilitar','alvo','alvos','contato'} and p['falha_pca_travada']:raise ArmError('Falha PCA travada; nao repetir liberacao.')
        if resume_command is not None and (
            action!='habilitar' or p['ultimo_comando']!=resume_command or
            p['armado'] is not True or p['pausada'] is not True or p.get('pca_online') is not True or
            any(p.get('seguranca',{}).get(k) is not True for k in ('contato','wifi'))
        ):raise ArmError('A pausa do membro mudou; libere manualmente.')
        extended=p['firmware'] in LIMIT_FIRMWARES
        axes=axes_for(self.side,p['firmware'])
        data=dict(acao='alvos' if action in {'alvo','alvos'} else action,boot_id=boot,sessao_pwm=session,comando_id=p['ultimo_comando']+1,velocidade=speed,duracao_s=duration)
        if action=='habilitar':
            if p['armado'] and not p['pausada']:raise ArmError('Sessao ja ativa.')
            values=self.calibration.read()['joints'] if self.calibration else {}
            for a in axes:
                v=values.get(a['joint'],dict(min=a['min'],max=a['max'],initial=a['rest']))
                if any(type(v[k]) is not int for k in ['min','max','initial']) or not (0 if extended else a['min'])<=v['min']<=v['initial']<=v['max']<=(180 if extended else a['max']):
                    raise ArmError(f'Faixa de {a["name"]} incompativel com o firmware; nenhum comando enviado.')
                if p['armado'] and not v['min']<=p['eixos'][a['id']]['atual_comandado']<=v['max']:raise ArmError('Faixa exclui posicao atual; sem retorno automatico.')
                initial=p['eixos'][a['id']]['atual_comandado'] if resume_command is not None else v['initial']
                data.update({f'lo_{a["id"]}':v['min'],f'hi_{a["id"]}':v['max'],f'in_{a["id"]}':initial})
            data['confirmacao']='BRACO_'+('ESQUERDO' if self.side=='e' else 'DIREITO')+'_COMPLETO_CONFERIDO'
        if action in {'alvo','alvos','contato'}:
            if not p['ativa']:
                raise ArmError('Controle pausado pelo firmware: '+str(p.get('motivo') or 'motivo nao informado'))
            if self.owned!=(boot,session,'all'):raise ArmError('Libere explicitamente o braco completo.')
            for k,v in targets.items():
                a=axes[int(k)];r=p['eixos'][int(k)]
                if not (0 if extended else a['min'])<=v<=(180 if extended else a['max']) or not r['limite_min']<=v<=r['limite_max']:raise ArmError('Alvo fora da calibracao da sessao.')
                data['t_'+k]=v
        if action=='seguranca':data.update({'seg_'+k:int(v) for k,v in safety.items()})
        if action in {'parar','desabilitar_pwm'}:self.owned=None
        try:
            ack=self.validate(self.tx(c,'/api/manual/controle',data),c)
            if ack['firmware']!=p['firmware'] or ack['boot_id']!=boot or ack['sessao']!=session+(action=='habilitar') or ack['ultimo_comando']!=data['comando_id']:raise ArmError('ACK divergente.')
            if action in {'habilitar','alvo','alvos','contato'} and (not ack['armado'] or not ack['ativa']):raise ArmError('Sessao nao confirmada.')
            if action in {'habilitar','alvo','alvos','contato'} and ack.get('velocidade')!=speed:raise ArmError('Velocidade nao confirmada.')
            if action=='habilitar':
                for a in axes:
                    r=ack['eixos'][a['id']]
                    if r['limite_min']!=data[f'lo_{a["id"]}'] or r['limite_max']!=data[f'hi_{a["id"]}']:raise ArmError('Faixa nao confirmada.')
            if any(ack['eixos'][int(k)]['destino']!=v for k,v in targets.items()):raise ArmError('Alvo nao confirmado.')
            if action=='parar' and ack['ativa']:raise ArmError('Pausa nao confirmada.')
            if action=='desabilitar_pwm' and (ack['armado'] or ack['ativa'] or ack.get('pwm_off_confirmados')!=16):raise ArmError('FULL-OFF nao confirmado.')
            if action=='seguranca' and any(ack['seguranca'].get(k)!=v for k,v in safety.items()):raise ArmError('Tempos nao confirmados.')
        except TrunkDeviceRejected as error:
            self.owned=None
            try:self.observation={**self.validate(self.tx(c,'/api/servos/status'),c),'state':'connected','observed_at':time.time()}
            except Exception:self.observation={'state':'unavailable','observed_at':time.time()}
            raise ArmError(str(error)) from None
        except Exception:self.failure(True)
        if action=='habilitar':self.owned=(boot,ack['sessao'],'all')
        if action in {'habilitar','alvo','alvos','contato'} and ack.get('ativa') is True:self.ultimo_ack=(time.monotonic(),{**ack,'eventos':p.get('eventos'),'diagnostico_api':p.get('diagnostico_api')} if p.get('diagnostico_api')==1 else ack)
        # O GET da mesma transacao traz o historico. O ACK permanece curto.
        if p.get('diagnostico_api')==1 and isinstance(p.get('eventos'),list):
            ack={**ack,'diagnostico_api':1,'eventos':p['eventos']}
        self.observation={**ack,'state':'connected','observed_at':time.time()}
        return self.snapshot()

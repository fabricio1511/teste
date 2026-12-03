"""Coordenador de alvos atomicos: nenhum retry de atuacao incerta."""
import json,time
from .bancada_pca import PCA_JOINT_IDS
from .catalogo import HEAD_RUNTIME_MAPPING,HEAD_VERTICAL_MAPPING
LEGACY_IDS=(*PCA_JOINT_IDS,'mandibula','pescoco_h')
IDS=(*LEGACY_IDS,'pescoco_v')
VERSION='V5.23-MANUTENCAO25-2026-11-18'
SAFETY_VERSION='V5.24-SEGURANCA-TEMP-2026-11-18'
PWM_OFF_VERSION='V5.25-FLUXO-SIMPLES-2026-11-18'
GLOBAL_VERSION='V5.26-TEMPOS-GLOBAIS-2026-11-19'
VERTICAL_VERSION='V5.27-VERTICAL10-2026-11-23'
AUDIO_VERSION='V5.28-INMP441-2026-11-23'
AUDIO_REPIN_VERSION='V5.29-MIC131427-2026-11-23'
HORIZONTAL_PCA_VERSION='V5.30-HORIZONTAL9-2026-11-24'
VERTICAL_VERSIONS={VERTICAL_VERSION,AUDIO_VERSION,AUDIO_REPIN_VERSION,HORIZONTAL_PCA_VERSION}
GLOBAL_VERSIONS={GLOBAL_VERSION,*VERTICAL_VERSIONS}
def head_mapping(version):
    if version == HORIZONTAL_PCA_VERSION:
        return {**HEAD_VERTICAL_MAPPING,'pescoco_h':{'gpio':-1,'canal_pca':9}}
    return HEAD_VERTICAL_MAPPING if version in VERTICAL_VERSIONS else HEAD_RUNTIME_MAPPING
def head_ids(version):return IDS if version in VERTICAL_VERSIONS else LEGACY_IDS
APIS={HORIZONTAL_PCA_VERSION:7,AUDIO_REPIN_VERSION:7,AUDIO_VERSION:7,VERTICAL_VERSION:7,VERSION:3,SAFETY_VERSION:4,PWM_OFF_VERSION:5,GLOBAL_VERSION:6}
SUPPORTED=set(APIS)

class HeadCommunicationError(ValueError):
    pass

class Unified:
    def __init__(self,hardware,calibration):self.hardware=hardware;self.calibration=calibration;self.active_calibration=None;self.generation=0;self.last_fault=None
    def communication_failed(self,message):
        previous=self.hardware.snapshot()['head'];u=previous.get('unificado') or {}
        self.last_fault={'timestamp':time.time(),'message':message,'boot_id':previous.get('boot_id'),'speed':u.get('velocidade'),'cycle_max_us':u.get('ciclo_max_us'),'last_stop_reason':(previous.get('mandibula_protecao') or {}).get('motivo')}
        self.active_calibration=None;self.generation+=1
        self.hardware.observation={'state':'unavailable','observed_at':time.time(),'incerto':message.startswith(('Comando sem','Cancelamento'))}
        raise HeadCommunicationError(message) from None
    def control(self,action,targets=None,speed=10,duration=60,boot=None,session=None,confirmed=False,power_off=False,expected_generation=None,return_to_current=False,safety=None,resume_command=None):
        if action not in {'habilitar','retomar','alvos','contato','parar','manutencao','seguranca','desabilitar_pwm'}:raise ValueError('Acao invalida.')
        if type(speed) is not int or not 0<=speed<=180 or type(duration) is not int or duration not in {15,30,60,120,300}:raise ValueError('Velocidade/duracao invalida.')
        targets=targets or {}
        if not isinstance(targets,dict) or set(targets)-set(IDS) or any(type(v) is not int for v in targets.values()):raise ValueError('Alvos invalidos.')
        if (action=='contato' and targets) or (return_to_current and action!='alvos'):raise ValueError('Sequencia/contato invalido.')
        if safety is not None and action!='seguranca':raise ValueError('Configuracao fora da acao restrita.')
        if action=='seguranca':
            if not isinstance(safety,dict) or set(safety)!={'contato','wifi','prazo','ttl_s'} or any(type(safety[k]) is not bool for k in ['contato','wifi','prazo']) or type(safety['ttl_s']) is not int or safety['ttl_s'] not in {-1,0,15,30,60}:raise ValueError('Excecao temporaria invalida.')
        hw=self.hardware
        with hw.control_lock:
            if expected_generation is not None and self.generation!=expected_generation:raise ValueError('Movimento cancelado por comando posterior.')
            if not hw.locally_approved('liberar_controle_unificado'):raise ValueError('Controle conjunto exige liberacao especifica.')
            cfg=json.loads(hw.config_path.read_text(encoding='utf-8-sig'))
            # Contato/alvos reaproveitam o status do ACK anterior (mesma sessao ativa, ate 0,6 s): um pedido por
            # contato em vez de dois, bem abaixo do vigia de 1 s da placa. O firmware confere boot/sessao/comando.
            cache=getattr(self,'ultimo_ack',None);self.ultimo_ack=None
            try:
                # Retorno a posicao atual (piscar) precisa das posicoes reais: sempre consulta.
                if action in {'alvos','contato'} and not return_to_current and cache and time.monotonic()-cache[0]<=0.6 and cache[1].get('boot_id')==boot and cache[1].get('sessao_pwm')==session and (cache[1].get('unificado') or {}).get('ativo') is True:p=cache[1]
                else:p=hw.transport(cfg,'/api/servos/status')
                h=hw.transport(cfg,'/api/manutencao/status') if action in {'habilitar','retomar','manutencao'} else p
                if (not isinstance(p,dict) or not isinstance(h,dict) or
                    any(type(p.get(k)) is not int for k in ['boot_id','sessao_pwm','ultimo_comando']) or
                    type(p.get('atuadores_habilitados')) is not bool):
                    raise ValueError('Status incompleto')
            except Exception:
                self.communication_failed('Cabeca sem resposta na consulta. Nenhum comando enviado nesta tentativa; consulte a conexao antes de retomar.')
            if h.get('firmware') not in SUPPORTED or p.get('firmware')!=h.get('firmware') or h.get('mac','').upper()!='F4:2D:C9:71:87:5C' or p.get('mac')!=h.get('mac') or p.get('unificado',{}).get('api')!=APIS.get(p.get('firmware')) or p.get('unificado',{}).get('fila_temporaria_api')!=1 or p.get('unificado',{}).get('mapa')!=head_mapping(p.get('firmware')):raise ValueError('Exige firmware da cabeca de V5.23 a V5.30, com fila temporaria e mapeamento confirmados.')
            if action=='seguranca' and (p.get('firmware') not in {SAFETY_VERSION,PWM_OFF_VERSION,GLOBAL_VERSION,VERTICAL_VERSION,AUDIO_VERSION,AUDIO_REPIN_VERSION,HORIZONTAL_PCA_VERSION} or p.get('seguranca',{}).get('api') not in {1,2}):raise ValueError('Ajustes de seguranca exigem V5.24 instalada e conferida.')
            if action=='seguranca' and safety['ttl_s']==-1 and (p.get('firmware') not in GLOBAL_VERSIONS or p.get('seguranca',{}).get('api')!=2):raise ValueError('Tempos globais sem prazo exigem V5.26 na cabeca.')
            if action=='desabilitar_pwm' and (p.get('firmware') not in {PWM_OFF_VERSION,GLOBAL_VERSION,VERTICAL_VERSION,AUDIO_VERSION,AUDIO_REPIN_VERSION,HORIZONTAL_PCA_VERSION} or p.get('unificado',{}).get('cancelamento_pwm_api')!=1):raise ValueError('Cancelar sinais exige V5.25; parar na versao atual apenas mantem a posicao com PWM.')
            ids=head_ids(p['firmware'])
            if set(targets)-set(ids):raise ValueError('Eixo vertical exige V5.27 e novo mapa confirmado.')
            if hw.locally_approved('bloqueio_migracao_vertical_ch10') and p['firmware'] not in VERTICAL_VERSIONS and action in {'habilitar','retomar','alvos','contato'}:raise ValueError('Pinagem CH10/GPIO33 exige V5.27; nao comandar a versao antiga.')
            if type(boot) is not int or type(session) is not int or boot!=p.get('boot_id') or session!=p.get('sessao_pwm'):raise ValueError('Boot/sessao mudou; consulte antes de retomar.')
            if resume_command is not None and (
                action!='retomar' or p['ultimo_comando']!=resume_command or
                p['atuadores_habilitados'] is not True or p.get('unificado',{}).get('pausado') is not True or
                any(p.get('seguranca',{}).get(k) is not True for k in ('contato','wifi'))
            ):raise ValueError('A pausa da cabeca mudou; libere manualmente.')
            data={'acao':action,'velocidade':speed,'duracao_s':duration,'boot_id':boot,'sessao_pwm':session,'comando_id':p['ultimo_comando']+1}
            if action in {'habilitar','retomar'}:
                if not confirmed:raise ValueError('Conferencia fisica obrigatoria.')
                if action=='habilitar' and h.get('atuadores_habilitados') is not False:raise ValueError('Sessao ja ativa.')
                if action=='retomar' and p.get('unificado',{}).get('pausado') is not True:raise ValueError('Controle nao esta pausado.')
                calibration=self.calibration.read();data['confirmacao']='CABECA_COMPLETA_CONFERIDA'
                for i,id in enumerate(ids):
                    v=calibration['joints']['cabeca.'+id]
                    for prefix,key in [('lo','min'),('hi','max'),('in','initial')]:data[f'{prefix}_{i}']=v[key]
                self.active_calibration=calibration
            elif action in {'alvos','contato'}:
                if p.get('unificado',{}).get('ativo') is not True or p.get('mandibula_protecao',{}).get('ativa'):
                    reason=p.get('mandibula_protecao',{}).get('motivo')
                    if reason in {'perda_wifi','perda_contato_unificado'}:
                        raise ValueError('Controle pausado pelo firmware: '+reason)
                    raise ValueError('Controle encerrado/protecao ativa.')
                if self.active_calibration is None:raise ValueError('Backend reiniciado; reabilite explicitamente.')
                for id,value in targets.items():
                    v=self.active_calibration['joints']['cabeca.'+id]
                    if not v['min']<=value<=v['max']:raise ValueError('Alvo fora da calibracao: '+id)
                    data['t_'+str(ids.index(id))]=value
                    if return_to_current:
                        previous=p.get('unificado',{}).get('posicoes',{}).get(id)
                        if type(previous) is not int or not v['min']<=previous<=v['max']:raise ValueError('Referencia de retorno invalida: '+id)
                        data['r_'+str(ids.index(id))]=previous
            elif action=='desabilitar_pwm':
                if targets or not confirmed:raise ValueError('Confirme o cancelamento de sinais, sem alvos.')
            elif action=='seguranca':
                data.update(seg_contato=int(safety['contato']),seg_wifi=int(safety['wifi']),seg_prazo=int(safety['prazo']),excecao_s=4294967295 if safety['ttl_s']==-1 else safety['ttl_s'])
            elif action=='manutencao':
                if power_off is not True:raise ValueError('Confirme PCA inteira/servos sem energia.')
                data['potencia_desligada']='1'
            if action!='contato':self.generation+=1
            try:
                ack=hw.transport(cfg,'/api/manual/controle',data)
                expected_session=session+1 if action in {'habilitar','retomar'} else session
                if (ack.get('firmware')!=p['firmware'] or ack.get('mac')!=p['mac'] or
                    ack.get('boot_id')!=boot or ack.get('sessao_pwm')!=expected_session or
                    ack.get('ultimo_comando')!=data['comando_id'] or ack.get('unificado',{}).get('api')!=p['unificado']['api'] or ack.get('unificado',{}).get('fila_temporaria_api')!=1 or ack.get('unificado',{}).get('mapa')!=head_mapping(p['firmware']) or
                    type(ack.get('atuadores_habilitados')) is not bool):
                    raise ValueError('Confirmacao divergente')
            except Exception:
                self.communication_failed('Comando sem confirmacao. Ele pode ter sido recebido; nao sera repetido. Consulte a cabeca e retome explicitamente.')
            if action=='desabilitar_pwm':
                self.active_calibration=None
                if ack.get('atuadores_habilitados') is not False or ack.get('canais_off_ultima_conferencia')!=16 or ack.get('unificado',{}).get('ativo') is not False or ack.get('unificado',{}).get('pausado') is not False or ack.get('estado_pwm')!='off_registradores_confirmados':
                    self.communication_failed('Cancelamento dos sinais nao confirmado. Nao houve repeticao; consulte a cabeca.')
            if action in {'habilitar','retomar','alvos','contato'} and (ack.get('unificado') or {}).get('ativo') is True and not (ack.get('mandibula_protecao') or {}).get('ativa'):
                self.ultimo_ack=(time.monotonic(),ack)
            # O POST ja retorna o status completo: evitar dois GETs redundantes.
            return hw.observe_unified_ack(ack)

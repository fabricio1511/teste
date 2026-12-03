"""Acesso isolado GPIO25/32, separado da habilitacao dos canais PCA."""
import json

DURATIONS={15,30,60,120,300}
EXTERNALS={
    'mandibula':{'gpio':25,'min':125,'max':180,'inicial':180},
    'pescoco_h':{'gpio':32,'min':20,'max':90,'inicial':90},
}
EXTERNALS_PCA13={**EXTERNALS,'mandibula':{'gpio':-1,'canal_pca':13,'min':125,'max':180,'inicial':180},'pescoco_h':{**EXTERNALS['pescoco_h'],'canal_pca':-1}}
EXTERNALS_V516={**EXTERNALS,'pescoco_h':{**EXTERNALS['pescoco_h'],'min':88}}


def control_external(hardware,axis,action,angle,boot,session,speed=5,duration=60,confirmation='',power_off=False):
    if axis not in EXTERNALS or action not in {'habilitar','alvo','desabilitar','retomar','liberar_pwm'}:
        raise ValueError('Servo externo ou acao desconhecida; vertical bloqueado.')
    if type(speed) is not int or not 0<=speed<=180 or type(duration) is not int or duration not in DURATIONS:
        raise ValueError('Velocidade ou duracao invalida.')
    expected=('EXTERNO_INICIAL_CONFERIDO' if action in {'habilitar','retomar'} else
              'POTENCIA_EXTERNA_DESLIGADA' if action=='liberar_pwm' else 'EXTERNO_MANUAL_UM_EIXO')
    if confirmation!=expected:raise ValueError('Conferencia explicita obrigatoria.')
    if action=='liberar_pwm' and (axis!='mandibula' or power_off is not True):
        raise ValueError('Liberar sinal exige confirmar potencia dos servos desligada.')
    spec=EXTERNALS[axis]
    if action not in {'desabilitar','liberar_pwm'} and (type(angle) is not int or not spec['min']<=angle<=spec['max']):
        raise ValueError('Alvo fora da faixa manual permitida.')
    if action=='habilitar' and angle!=spec['inicial']:
        raise ValueError('Inicial deve coincidir com posicao inicial conferida.')
    with hardware.control_lock:
        if not hardware.locally_approved('liberar_externos_bancada'):raise ValueError('Externos ainda sem liberacao local.')
        result=hardware.refresh();h=result['head']
        if not result.get('can_control_head_externals'):raise ValueError('Exige V5.16 e API externa confirmada.')
        modern=h.get('firmware')=='V5.18-PCA13-2026-11-17' and h.get('externos_manual_api')==3
        if (speed==0 or speed>10) and not modern:raise ValueError('Velocidade ampliada exige V5.18.')
        protected_firmware=modern or (h.get('firmware')=='V5.17-PROTECAO-2026-11-16' and h.get('externos_manual_api')==2)
        if action in {'retomar','liberar_pwm'} and not protected_firmware:raise ValueError('Acao exige V5.17.')
        spec=EXTERNALS_PCA13[axis] if modern else EXTERNALS_V516[axis] if h.get('firmware')=='V5.16-MANUAL-TEMPO-2026-11-16' else EXTERNALS[axis]
        if action not in {'desabilitar','liberar_pwm'} and not spec['min']<=angle<=spec['max']:
            raise ValueError('Faixa completa da rotacao exige V5.17.')
        if type(boot) is not int or type(session) is not int or h.get('boot_id')!=boot or h.get('sessao_pwm')!=session:
            raise ValueError('Boot ou sessao mudou; nao retomar automaticamente.')
        reported=h.get('externos',{}).get(axis,{})
        if any(reported.get(k)!=v for k,v in spec.items()):raise ValueError('Pinagem/limites externos divergentes.')
        if action=='habilitar':
            if h.get('atuadores_habilitados') is not False or h.get('manutencao') is not True:
                raise ValueError('Desabilite a sessao atual antes de ativar servo externo.')
        elif h.get('externo_manual')!=axis or reported.get('ativo') is not True:
            raise ValueError('Esse externo nao esta ativo nesta sessao.')
        protection=h.get('mandibula_protecao') or {}
        if protected_firmware and (protection.get('angulo')!=160 or type(protection.get('ativa')) is not bool):
            raise ValueError('Protecao da mandibula sem telemetria valida.')
        if axis=='mandibula' and protection.get('ativa') is True and action=='alvo':
            raise ValueError('Mandibula em protecao160; retomada manual obrigatoria.')
        if action=='retomar' and (axis!='mandibula' or protection.get('ativa') is not True or protection.get('angulo')!=160 or
                                reported.get('atual_comandado')!=160 or reported.get('alvo')!=160 or angle!=160):
            raise ValueError('Aguarde protecao chegar a160 e confira antes de retomar.')
        if type(h.get('ultimo_comando')) is not int:raise ValueError('Sequencia invalida.')
        cfg=json.loads(hardware.config_path.read_text(encoding='utf-8-sig'))
        command={'acao':action,'eixo':axis,'angulo':angle,'velocidade':speed,'duracao_s':duration,
                 'boot_id':boot,'sessao_pwm':session,'comando_id':h['ultimo_comando']+1,'confirmacao':confirmation}
        if action=='liberar_pwm':command['potencia_desligada']='1'
        try:hardware.transport(cfg,'/api/externos/controle',command)
        except Exception:
            hardware.observation={'state':'unavailable','observed_at':None}
            raise ValueError('Sem confirmacao; nao repetir. Consulte estado; watchdog local1s.') from None
        return hardware.refresh()

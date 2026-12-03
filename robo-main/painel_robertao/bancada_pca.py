"""Bancada dos 15 canais PCA. Mandibula/externos nao sao aceitos."""
import json
from .catalogo import JOINTS, BY_ID

PCA_JOINT_IDS=tuple(j['id'].split('.',1)[1] for j in JOINTS
                    if j['device']=='cabeca' and str(j['channel']).startswith('CH'))


def step_pca(hardware,joint,step):
    if joint not in PCA_JOINT_IDS or type(step) is not int or step not in {-1,1}:
        raise ValueError('Somente canais PCA conhecidos, passo inteiro -1 ou +1.')
    with hardware.control_lock:
        if not hardware.locally_approved('liberar_bancada_cabeca'):
            raise ValueError('Bancada PCA ainda bloqueada apos incidente da mandibula.')
        result=hardware.refresh();h=result['head']
        if not result.get('can_control_head_manual_pca'):
            raise ValueError('Exige V5.13, mandibula bloqueada, PWM ativo e liberacao especifica.')
        if h.get('manual_eixo') not in {'nenhum',joint}:
            raise ValueError('Outro eixo reservado. Encerre a sessao antes de trocar.')
        current=h.get('posicoes_comandadas',{}).get(joint)
        target=h.get('alvos',{}).get(joint)
        j=BY_ID['cabeca.'+joint]
        low=max(j['min'],j['rest']-2);high=min(j['max'],j['rest']+2)
        if type(current) is not int or current!=target or not low<=current+step<=high:
            raise ValueError('Passo fora do envelope inicial ou alvo ainda pendente.')
        if any(type(h.get(k)) is not int for k in ['boot_id','ultimo_comando','sessao_pwm']) or h['sessao_pwm']<1:
            raise ValueError('Sessao ou sequencia invalida.')
        cfg=json.loads(hardware.config_path.read_text(encoding='utf-8-sig'))
        try:
            hardware.transport(cfg,'/api/bancada/pca/alvo',{
                'eixo':joint,'angulo':current+step,'boot_id':h['boot_id'],
                'sessao_pwm':h['sessao_pwm'],'comando_id':h['ultimo_comando']+1,
                'confirmacao':'BANCADA_PCA_UM_EIXO'})
        except Exception:
            hardware.observation={'state':'unavailable','observed_at':None}
            raise ValueError('Sem confirmacao do alvo. Nenhuma repeticao automatica; consulte o estado.') from None
        return hardware.refresh()

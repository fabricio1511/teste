"""Alvo fisico supervisonado, sem fila nem repeticao em erro de transporte."""
import json
from .catalogo import BY_ID
from .bancada_pca import PCA_JOINT_IDS


def target_slider(hardware,joint,angle,boot_id,session,speed=10,source='bancada',extended=False):
    if type(speed) is not int or not ((0<=speed<=180) if extended else (1<=speed<=10)) or source not in {'bancada','editor'}:
        raise ValueError('Velocidade inteira de1 a10 graus/s e origem conhecida exigidas.')
    if joint not in PCA_JOINT_IDS or type(angle) is not int:
        raise ValueError('Somente canais PCA e angulos inteiros.')
    j=BY_ID['cabeca.'+joint]
    if not j['min']<=angle<=j['max']:
        raise ValueError('Alvo fora dos limites do codigo.')
    with hardware.control_lock:
        if not hardware.locally_approved('liberar_slider_cabeca'):
            raise ValueError('Slider fisico ainda nao liberado.')
        result=hardware.refresh();h=result['head']
        if not result.get('can_control_head_slider'):
            raise ValueError('Slider exige V5.14, PWM ativo e mandibula bloqueada.')
        if source=='editor' and not result.get('can_control_head_editor'):
            raise ValueError('Editor fisico exige V5.15 e liberacao especifica.')
        adjustable=(h.get('firmware'),h.get('slider_api')) in {('V5.15-EDITOR-60S-2026-11-16',2),('V5.16-MANUAL-TEMPO-2026-11-16',3),('V5.17-PROTECAO-2026-11-16',3),('V5.18-PCA13-2026-11-17',3)}
        if extended and h.get('firmware')!='V5.18-PCA13-2026-11-17':raise ValueError('Velocidade ampliada exige V5.18.')
        if not adjustable and speed!=10:
            raise ValueError('Controle de velocidade exige V5.15; nao enviar velocidade ignorada.')
        if type(boot_id) is not int or type(session) is not int or session<1 or h.get('boot_id')!=boot_id or h.get('sessao_pwm')!=session:
            raise ValueError('Sessao mudou; nao retomar automaticamente.')
        if h.get('manual_eixo') not in {'nenhum',joint}:
            raise ValueError('Outro eixo reservado nesta sessao.')
        limits=h.get('limites_pca',{}).get(joint)
        if limits!={'min':j['min'],'max':j['max'],'neutro':j['rest']}:
            raise ValueError('Limites do firmware divergem do catalogo; alvo bloqueado.')
        if type(h.get('ultimo_comando')) is not int:
            raise ValueError('Sequencia de comandos invalida.')
        cfg=json.loads(hardware.config_path.read_text(encoding='utf-8-sig'))
        command={
                'eixo':joint,'angulo':angle,'boot_id':boot_id,'sessao_pwm':session,
                'comando_id':h['ultimo_comando']+1,'confirmacao':'SLIDER_PCA_LIMITES_CODIGO'}
        if adjustable:command['velocidade']=speed
        try:
            response=hardware.transport(cfg,'/api/bancada/pca/slider',command)
        except Exception:
            hardware.observation={'state':'unavailable','observed_at':None}
            raise ValueError('Sem confirmacao. Slider interrompido; nao repetir automaticamente.') from None
        if response.get('boot_id')!=boot_id or response.get('sessao_pwm')!=session or response.get('alvos',{}).get(joint)!=angle:
            raise ValueError('Resposta divergente. Interrompa o slider e consulte a cabeca.')
        return hardware.refresh()

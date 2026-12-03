"""Calibracao recebida no ZIP V6.1; faixas de bancada nao substituem limites reais."""
FIRMWARE='V6.2-BANCADA-TRONCO-2026-11-18'
AMPLITUDE_FIRMWARE='V6.3-AMPLITUDE-TRONCO-2026-11-18'
SOURCE='Tronco V6.1 recebido em18/11/2026; PCA 0x40/50Hz/25MHz/544-2400us'
AXES=[dict(id=i,joint='estomago.'+joint,name=label,channel=i,min=low,max=high,rest=rest,
           test_min=max(low,rest-2),test_max=min(high,rest+2),firmware_name=name)
      for i,joint,label,name,low,high,rest in [
       (0,'lateral_d','Elevacao lateral direita','lateral_direito',120,180,180),
       (1,'lateral_e','Elevacao lateral esquerda','lateral_esquerdo',120,180,180),
       (2,'frente_d','Elevacao frontal direita','frontal_direito',90,180,180),
       (3,'frente_e','Elevacao frontal esquerda','frontal_esquerdo',90,180,180),
       (4,'tronco','Inclinacao do tronco','inclinacao_tronco',105,150,129),
       (5,'rotacao','Rotacao do tronco','rotacao_tronco',0,180,95)]]
BY_JOINT={x['joint']:x for x in AXES}

def amplitude_max(axis):return max(axis['rest']-axis['min'],axis['max']-axis['rest'])

def window(axis,amplitude):
    if type(amplitude) is not int or not 1<=amplitude<=amplitude_max(axis):raise ValueError('Amplitude fora dos limites calibrados do eixo.')
    return max(axis['min'],axis['rest']-amplitude),min(axis['max'],axis['rest']+amplitude)

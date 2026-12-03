"""Limites persistentes do operador; salvar nunca acessa a rede de atuadores."""
from .catalogo import JOINTS

def snapshot(calibration):
    c=calibration.read();approved=calibration.approved_bounds()
    return dict(revision=c['revision'],members=[dict(id=member,name=name,joints=[
        dict(id=j['id'],name=j['name'],channel=j.get('physical_channel') or j.get('channel'),
             **c['joints'][j['id']],configured=all(type(v) is int for v in c['joints'][j['id']].values()),
             original_min=j['min'],original_max=j['max'],custom=j['id'] in approved,
             physical_integrated=True)
        for j in JOINTS if j['device']==member]) for member,name in [
            ('cabeca','Cabeca'),('estomago','Tronco'),('braco_e','Braco esquerdo'),('braco_d','Braco direito')]])

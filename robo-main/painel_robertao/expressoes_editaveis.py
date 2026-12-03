"""Uma pose atual por expressao: biblioteca, editor e botoes leem a mesma fonte."""
from .expressoes import presets,seed_library
from .unificado import IDS

class Expressions:
    def __init__(self,library,calibration):self.library=library;self.calibration=calibration

    def list(self):
        seed_library(self.library)
        calibration=self.calibration.read()['joints'];result=[]
        for preset in presets():
            record=self.library.get('historico-v56-'+preset['id'])
            raw=record['movement']['keyframes'][1]['targets']
            targets={k:max(calibration[k]['min'],min(calibration[k]['max'],int(v))) for k,v in raw.items()}
            result.append({**preset,'name':record['movement']['name'],'targets':targets,
                           'checksum':record['checksum'],'movement_id':record['id'],
                           'limited':{k:{'original':raw[k],'effective':v} for k,v in targets.items() if v!=raw[k]}})
        return result

    def save(self,id,targets,checksum):
        if id not in {p['id'] for p in presets()}:raise KeyError('Expressao desconhecida.')
        valid={'cabeca.'+k for k in IDS}
        if not targets or set(targets)-valid:raise ValueError('Escolha juntas calibradas da cabeca.')
        calibration=self.calibration.read()['joints']
        for joint,value in targets.items():
            c=calibration[joint]
            if type(value) is not int or not c['min']<=value<=c['max']:raise ValueError('Alvo fora da calibracao: '+joint)
        initial={joint:calibration[joint]['rest'] for joint in targets}
        self.library.replace_expression('historico-v56-'+id,targets,initial,checksum)
        return next(p for p in self.list() if p['id']==id)

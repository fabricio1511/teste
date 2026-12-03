"""Poses extraidas somente do documento historico, secao cabeca V5.6."""
from .catalogo import BY_ID,JOINTS
SOURCE='ROBERTAO_BASE_HISTORICA_MAPA_E_CODIGOS_INTEGRAIS_2026-11-16.md:625-860'
BASE={j['id']:j['rest'] for j in JOINTS if j['device']=='cabeca' and str(j['channel']).startswith('CH')}
BASE['cabeca.mandibula']=125
def pose(**values):return {'cabeca.'+k:v for k,v in values.items()}
ROWS=[
 ('neutra','Neutra',BASE),
 ('espantada','Espantada',{**BASE,**pose(sobrancelha_e=55,sobrancelha_d=95,testa_e=105,testa_d=119,mandibula=180)}),
 ('seria','Seria',{**BASE,**pose(sobrancelha_e=100,sobrancelha_d=50,palpebra_sup_e=25,palpebra_inf_e=25,palpebra_sup_d=17,palpebra_inf_d=25)}),
 ('centro','Olhar centro',pose(olho_d_h=85,olho_d_v=100,olho_e_h=70,olho_e_v=90)),
 ('esquerda','Olhar esquerda',pose(olho_d_h=101,olho_e_h=93,olho_d_v=100,olho_e_v=95)),
 ('direita','Olhar direita',pose(olho_d_h=69,olho_e_h=50,olho_d_v=95,olho_e_v=90)),
 ('cima','Olhar cima',pose(olho_d_h=88,olho_e_h=70,olho_d_v=127,olho_e_v=72,sobrancelha_e=53,sobrancelha_d=102,palpebra_sup_e=-22,palpebra_inf_e=18,palpebra_sup_d=57,palpebra_inf_d=37)),
 ('baixo','Olhar baixo',pose(olho_d_h=85,olho_e_h=70,olho_d_v=74,olho_e_v=116,sobrancelha_e=54,sobrancelha_d=101,palpebra_sup_e=31,palpebra_inf_e=71,palpebra_sup_d=4,palpebra_inf_d=-16)),
 ('sobrancelhas_baixas','Sobrancelhas baixas',pose(sobrancelha_e=100,sobrancelha_d=60)),
 ('sobrancelhas_altas','Sobrancelhas altas',pose(sobrancelha_e=55,sobrancelha_d=95)),
 ('testa','Testa curvada',pose(testa_e=105,testa_d=119)),
 ('bochechas_cima','Bochechas cima',pose(bochecha_e=66,bochecha_d=110)),
 ('bochechas_baixo','Bochechas baixo',pose(bochecha_e=110,bochecha_d=66)),
 ('labio','Labio superior',pose(labio=10)),
 ('boca_aberta','Mandibula aberta',pose(mandibula=180)),
 ('piscar','Piscar',pose(palpebra_sup_e=50,palpebra_inf_e=15,palpebra_sup_d=0,palpebra_inf_d=35)),
]
def presets():
    result=[]
    for id,name,raw in ROWS:
        targets={k:max(BY_ID[k]['min'],min(BY_ID[k]['max'],v)) for k,v in raw.items()}
        result.append(dict(id=id,name=name,source=SOURCE,original_targets=raw,targets=targets,
                           limited={k:{'original':raw[k],'effective':v} for k,v in targets.items() if v!=raw[k]},
                           return_after_ms=0 if id=='piscar' else None,
                           return_targets=pose(palpebra_sup_e=5,palpebra_inf_e=45,palpebra_sup_d=30,palpebra_inf_d=10) if id=='piscar' else {}))
    return result


def seed_library(library):
    import json
    from .dominio import Movement
    from .persistencia import checksum
    for preset in presets():
        targets=preset['targets'];initial={id:BY_ID[id]['rest'] for id in targets}
        frames=[{'time_ms':0,'targets':initial},{'time_ms':1000,'targets':targets}]
        if preset['id']=='piscar':frames +=[{'time_ms':1080,'targets':targets},{'time_ms':2080,'targets':initial}]
        movement=Movement(name=preset['name'],description=SOURCE+'; angulos efetivos limitados como no codigo; tempos editaveis.',keyframes=frames).model_dump()
        with library.connect() as db:
            id='historico-v56-'+preset['id']
            if db.execute('SELECT1 FROM movements WHERE id=?'.replace('SELECT1','SELECT 1'),(id,)).fetchone():continue
            db.execute('INSERT INTO movements VALUES(?,1)',(id,))
            db.execute('INSERT INTO revisions(movement_id,revision,data,checksum) VALUES(?,1,?,?)',(id,json.dumps(movement),checksum(movement)))

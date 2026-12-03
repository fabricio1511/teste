"""Snapshot de referencias; nao escreve nem substitui calibracoes do firmware."""
import hashlib
import json

HEAD_SOURCE = "Cabeca V5.10 (tabela preservada da V5.6)"
LEFT_SOURCE = "Braco esquerdo V6; SHA b4c1d4b2e053fffe7960a0884a59e62af82b7547fbdda772f03eefd613b18637"
RIGHT_SOURCE = "Braco direito V5; SHA ecc1a7f9f1457968b6e23db1f8e138255b77e00fc1ba501ac3e10ac20ada169a"


def _joint(id, name, device, channel, low, high, rest, source, note="", enabled=True):
    return dict(id=id, name=name, device=device, channel=channel, min=low, max=high,
                rest=rest, source=source, note=note, simulation_enabled=enabled,
                physical_enabled=False, measured_angle=None,
                validation="informado" if device == "estomago" else "extraido_do_codigo")


JOINTS = [
    _joint("cabeca." + id, name, "cabeca", "CH" + str(ch), lo, hi, rest, HEAD_SOURCE, note)
    for id, name, ch, lo, hi, rest, note in [
        ("bochecha_e", "Bochecha esquerda", 15, 66, 110, 90, ""),
        ("bochecha_d", "Bochecha direita", 14, 66, 110, 90, ""),
        ("sobrancelha_e", "Sobrancelha esquerda", 12, 55, 100, 80, ""),
        ("sobrancelha_d", "Sobrancelha direita", 11, 50, 95, 75, ""),
        ("testa_e", "Testa esquerda", 10, 84, 105, 84, ""),
        ("testa_d", "Testa direita", 9, 119, 137, 137, ""),
        ("olho_d_h", "Olho direito horizontal", 8, 67, 103, 85, "Alvos nomeados: direita 69; esquerda 101. Movimento fisico nao observado no ultimo ensaio."),
        ("olho_d_v", "Olho direito vertical", 7, 74, 127, 100, "Cima 127; baixo 74."),
        ("olho_e_h", "Olho esquerdo horizontal", 4, 50, 101, 70, "Alvos nomeados: direita 50; esquerda 93. Movimento fisico nao observado no ultimo ensaio."),
        ("olho_e_v", "Olho esquerdo vertical", 3, 72, 113, 90, "Limites ordenados para exibicao; firmware declara 113/72. Pedido 116 limitado a 113."),
        ("labio", "Labio superior", 0, 5, 15, 5, ""),
        ("palpebra_sup_e", "Palpebra superior esquerda", 2, 0, 150, 5, "Fechada 50. Intervalo do codigo nao comprova curso mecanico."),
        ("palpebra_inf_e", "Palpebra inferior esquerda", 1, 0, 100, 45, "Fechada 15."),
        ("palpebra_sup_d", "Palpebra superior direita", 6, 0, 50, 30, "Fechada 0."),
        ("palpebra_inf_d", "Palpebra inferior direita", 5, 0, 50, 10, "Fechada 35."),
    ]
]
JOINTS += [
    _joint("cabeca.mandibula", "Mandibula", "cabeca", "GPIO25", 125, 180, 125, HEAD_SOURCE, "Fechada 125; aberta 180."),
    _joint("cabeca.pescoco_h", "Pescoco horizontal (bloqueado)", "cabeca", "GPIO32", 20, 90, 90, HEAD_SOURCE, "Desabilitado no firmware; nao confundir com olhos.", False),
    _joint("cabeca.pescoco_v", "Pescoco vertical (nao calibrado)", "cabeca", "GPIO33", None, None, None, HEAD_SOURCE, "Sem limites validados.", False),
]
for side, source, channels, closed, biceps in [
    ("e", LEFT_SOURCE, [13, 11, 15, 12, 10, 14], [30, 30, 65, 30, 95], (90, 170)),
    ("d", RIGHT_SOURCE, [6, 9, 14, 10, 7, 15], [5, 20, 10, 10, 50], (25, 105)),
]:
    device = "braco_" + side
    for i, (finger, label) in enumerate(zip(
        ["mindinho", "anelar", "medio", "indicador", "polegar"],
        ["Mindinho", "Anelar", "Medio", "Indicador", "Polegar"],
    )):
        JOINTS.append(_joint(device + "." + finger, label, device, "CH" + str(channels[i]), closed[i], 180, 180, source))
    JOINTS += [
        _joint(device + ".punho", "Punho", device, "CH" + str(channels[5]), 0, 180, 180, source),
        _joint(device + ".biceps", "Biceps", device, "GPIO18", *biceps, biceps[1], source,
               "Direito: pulsos 1000-2000 us e habilitacao b. Esquerdo: 544-2400 us."),
        _joint(device + ".rotacao", "Rotacao do ombro", device, "GPIO19", 90, 180, 90, source,
               "Sentidos diferentes por membro. Nao e elevacao lateral do estomago."),
    ]
JOINTS += [
    _joint("estomago.lateral_" + s, "Elevacao lateral " + label, "estomago", None, 120, 180, 180,
           "Responsavel, 16/11/2026", "180 repouso; 120 linha dos ombros. Firmware/pino ainda ausentes.")
    for s, label in [("d", "direita"), ("e", "esquerda")]
]
JOINTS += [
    _joint("estomago.tronco", "Inclinacao do tronco", "estomago", None, 105, 150, 129,
           "Responsavel, 16/11/2026", "Esquerda 105; centro 129; direita 150."),
    *[_joint("estomago.frente_" + s, "Elevacao frontal " + label, "estomago", None, None, None, None,
             "Responsavel, 16/11/2026", "Ainda nao validado; edicao bloqueada.", False)
      for s, label in [("d", "direita"), ("e", "esquerda")]],
]
BY_ID = {j["id"]: j for j in JOINTS}
CALIBRATION_REVISION = hashlib.sha256(json.dumps(JOINTS, sort_keys=True).encode()).hexdigest()

# Hardware overlay: angle revision stays compatible with existing SQLite sequences.
BY_ID["cabeca.mandibula"]["physical_channel"]="CH13"

# Horizontal rotation20..90 authorized; angle revision unchanged.
BY_ID["cabeca.pescoco_h"]["simulation_enabled"]=True

# Referencia mais recente fornecida pelo responsavel em17/11; hash historico
# preservado para nao invalidar automaticamente as sequencias ja armazenadas.
BY_ID['cabeca.mandibula'].update(min=115,max=160,rest=125,
    source='Responsavel,17/11/2026',note='115 fechada;125 centro;160 aberta. Sem retorno automatico.')
BY_ID['cabeca.pescoco_h'].update(name='Rotacao horizontal da cabeca',
    physical_channel='CH9 (V5.30) / GPIO32 (ate V5.29)',
    note='20 a90 graus; velocidade geral do controle conjunto.')

# Mapeamento solicitado17/11; depende da nova V5.21. O eixo vertical nao e
# incluido no transporte fisico nem na simulacao antes da calibracao.
HEAD_RUNTIME_MAPPING={'testa_d':{'gpio':25,'canal_pca':-1},
                      'pescoco_v':{'gpio':-1,'canal_pca':9,'calibrado':False,'habilitado':False}}
BY_ID['cabeca.testa_d'].update(physical_channel='GPIO25',note='Migracao paraGPIO25 preparada naV5.21; CH9 reservado ao pescoco vertical.')
BY_ID['cabeca.pescoco_v'].update(physical_channel='CH9',note='PCA CH9 reservado; sem angulos e sem ativacao ate calibracao.')

# Atualizacao autoritativa recebida em18/11. Hash legado preservado para as
# sequencias ja salvas; faixas fisicas de bancada sao validadas separadamente.
from .tronco_spec import AXES as TRUNK_AXES, SOURCE as TRUNK_SOURCE
for axis in TRUNK_AXES:
    if axis['joint'] not in BY_ID:
        item=_joint(axis['joint'],axis['name'],'estomago','CH'+str(axis['channel']),axis['min'],axis['max'],axis['rest'],TRUNK_SOURCE)
        JOINTS.append(item);BY_ID[item['id']]=item
    BY_ID[axis['joint']].update(name=axis['name'],channel='CH'+str(axis['channel']),physical_channel='CH'+str(axis['channel']),
        min=axis['min'],max=axis['max'],rest=axis['rest'],source=TRUNK_SOURCE,simulation_enabled=True,validation='extraido_do_codigo',
        test_min=axis['test_min'],test_max=axis['test_max'],note='Amplitude escolhida na bancada. Limites completos preservados: %s-%s; neutro%s.'%(axis['min'],axis['max'],axis['rest']))

# Mapeamento solicitado19/11; direito somente planejado ate validar esquerdo.
from .bracos_spec import AXES as ARM_AXES,SOURCE as ARM_SOURCE
for side,axes in ARM_AXES.items():
    for a in axes:
        BY_ID[a['joint']].update(physical_channel='CH'+str(a['channel']),source=ARM_SOURCE,
            note=('PCA esquerda: controle completo pelo painel.' if side=='e' else 'PCA direita: controle completo; preserva sinais proprios.')+' Pulsos originais preservados: '+str(a['pulse_min'])+'-'+str(a['pulse_max'])+' '+a['pulse_unit']+(' invertido.' if a['inverted'] else '.'))

# Ampliacao solicitada pelo responsavel19/11; firmware V7.1 necessario para80.
BY_ID['braco_e.biceps'].update(min=80,note='Minimo80 solicitado para teste; maximo de firmware170. Inicial e limites salvos no painel preservados. V7.0 continua limitada a90.')

# Cerca autorizada19/11; valores salvos (inclusive inicial) prevalecem.
BY_ID["braco_d.biceps"].update(min=20,max=120,note="Firmware padrao:20-120 graus. Inicial e calibracao salva preservados.")

# Remapeamento solicitado23/11: testa esquerda GPIO33; vertical PCA CH10.
HEAD_VERTICAL_MAPPING={**HEAD_RUNTIME_MAPPING,'testa_e':{'gpio':33,'canal_pca':-1},
    'pescoco_v':{'gpio':-1,'canal_pca':10,'calibrado':True,'habilitado':True}}
BY_ID['cabeca.testa_e'].update(physical_channel='GPIO33',note='V5.27: sinal GPIO33; alimentacao do servo pela PCA.')
BY_ID['cabeca.pescoco_v'].update(name='Movimento vertical da cabeca',physical_channel='CH10',
    min=0,max=120,rest=60,simulation_enabled=True,source='Responsavel23/11/2026',
    note='0 cima /120 baixo /60 reta. Sinal CH10; fonte8V separada da barra da PCA. Requer V5.27.')

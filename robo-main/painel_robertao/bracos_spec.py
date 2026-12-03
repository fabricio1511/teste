"""Referencias extraidas exclusivamente das secoes ESP-02/03 do Markdown fornecido."""
LEFT_FIRMWARE='V7.0-BANCADA-PCA-ESQUERDO-2026-11-19'
LEFT_80_FIRMWARE='V7.1-BICEPS80-ESQUERDO-2026-11-19'
RIGHT_FIRMWARE='V6.0-BANCADA-PCA-DIREITO-2026-11-19'
LEFT_NORMAL_FIRMWARE='V7.2-PADRAO-ESQUERDO-2026-11-19'
RIGHT_NORMAL_FIRMWARE='V6.1-PADRAO-DIREITO-2026-11-19'
LEFT_LIMITS_FIRMWARE='V7.3-LIMITES-ESQUERDO-2026-11-23'
RIGHT_LIMITS_FIRMWARE='V6.2-LIMITES-DIREITO-2026-11-23'
LEFT_DIAGNOSTIC_FIRMWARE='V7.4-DIAGNOSTICO-ESQUERDO-2026-11-26'
RIGHT_DIAGNOSTIC_FIRMWARE='V6.3-DIAGNOSTICO-DIREITO-2026-11-26'
RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE='V6.4-DIAGNOSTICO-LIMITES-DIREITO-2026-11-26'
LIMIT_FIRMWARES={LEFT_LIMITS_FIRMWARE,RIGHT_LIMITS_FIRMWARE,LEFT_DIAGNOSTIC_FIRMWARE,RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE}
NORMAL_FIRMWARES={*LIMIT_FIRMWARES,LEFT_NORMAL_FIRMWARE,RIGHT_NORMAL_FIRMWARE,RIGHT_DIAGNOSTIC_FIRMWARE}
FIRMWARES={'e':{LEFT_FIRMWARE:1,LEFT_80_FIRMWARE:1,LEFT_NORMAL_FIRMWARE:3,LEFT_LIMITS_FIRMWARE:3,LEFT_DIAGNOSTIC_FIRMWARE:3},
           'd':{RIGHT_FIRMWARE:2,RIGHT_NORMAL_FIRMWARE:3,RIGHT_LIMITS_FIRMWARE:3,RIGHT_DIAGNOSTIC_FIRMWARE:3,RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE:3}}
SOURCE='MD historico16/11/2026, ESP-02 esquerdo V6 / ESP-03 direito V5'
AXES={}
for side,channels,closed,biceps in [('e',[13,11,15,12,10,14,9,8],[30,30,65,30,95],(90,170)),('d',[6,9,14,10,7,15,5,4],[5,20,10,10,50],(25,105))]:
    rows=[]
    for i,(name,label) in enumerate(zip(['mindinho','anelar','medio','indicador','polegar','punho','biceps','rotacao'],['Mindinho','Anelar','Medio','Indicador','Polegar','Punho','Biceps','Rotacao do ombro'])):
        low=closed[i] if i<5 else 0 if i==5 else biceps[0] if i==6 else 90
        high=biceps[1] if i==6 else 180;rest=biceps[1] if i==6 else 90 if i==7 else 180
        unit='us';pulse_min,pulse_max=544,2400;inverted=False
        if side=='d' and i<6:
            unit='ticks';pulse_min,pulse_max=(195,440) if i==0 else (150,600) if i==5 else (205,410);inverted=i==5
        if side=='d' and i==6:pulse_min,pulse_max=1000,2000
        rows.append(dict(id=i,joint='braco_'+side+'.'+name,name=label,firmware_name=name,channel=channels[i],min=low,max=high,rest=rest,pulse_unit=unit,pulse_min=pulse_min,pulse_max=pulse_max,inverted=inverted))
    AXES[side]=rows

def nominal_pulse(axis,angle):
    if type(angle) is not int or not axis['min']<=angle<=axis['max']:raise ValueError('Angulo fora da calibracao.')
    lo,hi=axis['pulse_min'],axis['pulse_max']
    # Arduino map() truncates signed integer division toward zero.
    return hi+int(angle*(lo-hi)/180) if axis['inverted'] else lo+angle*(hi-lo)//180

def axes_for(side,firmware=None):
    rows=[dict(a) for a in AXES[side]]
    if side=='e' and firmware in {LEFT_80_FIRMWARE,LEFT_NORMAL_FIRMWARE,LEFT_LIMITS_FIRMWARE,LEFT_DIAGNOSTIC_FIRMWARE}:rows[6]['min']=80
    if side=='d' and firmware in {RIGHT_NORMAL_FIRMWARE,RIGHT_LIMITS_FIRMWARE,RIGHT_DIAGNOSTIC_FIRMWARE,RIGHT_DIAGNOSTIC_LIMITS_FIRMWARE}:rows[6].update(min=20,max=120)
    return rows

def calibration_axes(side):return axes_for(side,LEFT_NORMAL_FIRMWARE if side=='e' else RIGHT_NORMAL_FIRMWARE)

from .controle_remoto import remoto
from pathlib import Path
from typing import Literal
from fastapi import HTTPException,Request
from pydantic import Field,StrictInt
from .dominio import StrictModel
from .bracos import Arm,ArmError,ArmCommunicationError

class ArmCommand(StrictModel):
    action:Literal['habilitar','alvo','alvos','contato','parar','desabilitar_pwm']
    axis:int=Field(default=0,strict=True,ge=0,le=7)
    angle:int|None=Field(default=None,strict=True)
    targets:dict[str,StrictInt]|None=None
    speed:int=Field(default=10,strict=True,ge=0,le=180)
    duration:int=Field(default=60,strict=True)
    boot:int=Field(strict=True,ge=0,le=4294967295)
    session:int=Field(strict=True,ge=0,le=4294967295)
    confirmed:bool=Field(default=False,strict=True)
    resume_command:StrictInt|None=None

def register_arms(router,root=None):
    root=Path(root or Path(__file__).resolve().parents[1]/'dados_locais')
    arms={s:Arm(s,root/f'braco_{s}_bancada.json') for s in ['e','d']}
    base='/painel/api/v1/arms/{side}'
    def device(side):
        if side not in arms:raise HTTPException(404,'Braco desconhecido.')
        return arms[side]
    @router.get(base+'/status')
    def status(side:str):return device(side).snapshot()
    @router.post(base+'/connect')
    def connect(side:str):return device(side).refresh()
    @router.post(base+'/control')
    def control(side:str,body:ArmCommand,request:Request):
        remoto().verificar(request,body.action)
        if body.resume_command is not None and not request.headers.get('x-robertao-camera-revision'):
            raise HTTPException(422,'Retomada exige a revisao da camera.')
        arm=device(side)
        try:
            if body.action=='habilitar' and body.confirmed and body.resume_command is None and hasattr(arm,'timing_policy'):arm.timing_policy.ensure(arm.member)
            return arm.control(**body.model_dump())
        except ArmCommunicationError as e:raise HTTPException(503,str(e)) from None
        except ArmError as e:raise HTTPException(409,str(e)) from None
        except (OSError,ValueError,TypeError):raise HTTPException(409,'Braco nao liberado; conecte e confira a sessao.') from None
    return arms

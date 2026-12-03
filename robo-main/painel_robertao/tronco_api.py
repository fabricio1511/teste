from .controle_remoto import remoto
from pathlib import Path
from typing import Literal
from fastapi import HTTPException,Request
from pydantic import Field,StrictInt
from .dominio import StrictModel
from .tronco import Trunk,TrunkCommunicationError,TrunkRangeError,TrunkHardwareError

class TrunkCommand(StrictModel):
    action:Literal['habilitar','alvo','alvos','contato','parar','desabilitar_pwm']
    axis:int=Field(default=0,strict=True,ge=0,le=5)
    angle:int|None=Field(default=None,strict=True)
    speed:int=Field(default=1,strict=True,ge=0,le=180)
    duration:int=Field(default=60,strict=True)
    boot:int=Field(strict=True,ge=0,le=4294967295)
    session:int=Field(strict=True,ge=0,le=4294967295)
    confirmed:bool=Field(default=False,strict=True)
    resume_command:StrictInt|None=None
    targets:dict[str,StrictInt]|None=None
    amplitude:int|None=Field(default=None,strict=True)

def register_trunk(router,path=None):
    trunk=Trunk(path or Path(__file__).resolve().parents[1]/'dados_locais/tronco_bancada.json')
    base='/painel/api/v1/trunk'
    @router.get(base+'/status')
    def status():return trunk.snapshot()
    @router.post(base+'/connect')
    def connect():return trunk.refresh()
    @router.post(base+'/control')
    def command(body:TrunkCommand,request:Request):
        remoto().verificar(request,body.action)
        if body.resume_command is not None and not request.headers.get('x-robertao-camera-revision'):
            raise HTTPException(422,'Retomada exige a revisao da camera.')
        try:
            if body.action=='habilitar' and body.confirmed and body.resume_command is None and hasattr(trunk,'timing_policy'):trunk.timing_policy.ensure('tronco')
            return trunk.control(**body.model_dump())
        except TrunkCommunicationError as e:raise HTTPException(503,str(e)) from None
        except TrunkRangeError as e:raise HTTPException(409,str(e)) from None
        except TrunkHardwareError as e:raise HTTPException(409,str(e)) from None
        except (ValueError,OSError,TypeError):raise HTTPException(409,'Tronco nao liberado ou comando/sessao fora da bancada; conecte e confira o estado.') from None
    return trunk

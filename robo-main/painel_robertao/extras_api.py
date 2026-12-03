"""Rotas integradas ao router existente, sem outro servidor."""

from .controlador import autorizado
from pathlib import Path
from typing import Literal
from pydantic import Field,StrictInt
from fastapi import HTTPException,Request,Response
from .dominio import StrictModel
from .calibracao import Calibration
from .unificado import Unified,HeadCommunicationError
from .expressoes_editaveis import Expressions
from .persistencia import Conflict

class Login(StrictModel):password:str=Field(min_length=1,max_length=128)
class CalibrationSave(StrictModel):
    revision:int=Field(strict=True,ge=0)
    joints:dict
class Command(StrictModel):
    action:Literal['habilitar','retomar','alvos','contato','parar','manutencao','desabilitar_pwm']
    targets:dict[str,StrictInt]=Field(default_factory=dict)
    speed:int=Field(default=10,strict=True,ge=0,le=180)
    duration:int=Field(default=60,strict=True)
    boot:int=Field(strict=True,ge=0)
    session:int=Field(strict=True,ge=0)
    confirmed:bool=Field(default=False,strict=True)
    power_off:bool=Field(default=False,strict=True)
    resume_command:StrictInt|None=None

class ExpressionSave(StrictModel):
    targets:dict[str,StrictInt]=Field(min_length=1,max_length=18)
    checksum:str=Field(min_length=64,max_length=64)

class GlobalTimingRequest(StrictModel):
    connection_timeout:bool=Field(strict=True)
    pwm_timeout:bool=Field(strict=True)
    revision:int=Field(strict=True,ge=0)
    confirmed:bool=Field(default=False,strict=True)

class TrunkSafetyRequest(StrictModel):
    contato:bool=Field(strict=True)
    wifi:bool=Field(strict=True)
    prazo:bool=Field(strict=True)
    boot:int=Field(strict=True,ge=0)
    session:int=Field(strict=True,ge=0)
    confirmed:bool=Field(default=False,strict=True)

class SafetyRequest(StrictModel):
    contato:bool=Field(strict=True)
    wifi:bool=Field(strict=True)
    prazo:bool=Field(strict=True)
    ttl_s:Literal[0,15,30,60]
    boot:int=Field(strict=True,ge=0)
    session:int=Field(strict=True,ge=0)
    confirmed:bool=Field(default=False,strict=True)

def register_extras(router,hardware,library):
    base='/painel/api/v1'
    trunk_binding={}
    calibration=Calibration(library.path.with_name(library.path.stem+'_calibracoes.sqlite3'),Path(__file__).resolve().parents[1]/'dados_locais/calibracao_auth.json')
    coordinator=Unified(hardware,calibration)
    expressions=Expressions(library,calibration)
    from .tempos import TimingPolicy
    timing=TimingPolicy(library.path.with_name(library.path.stem+'_tempos.sqlite3'),hardware,coordinator,trunk_binding)
    def auth(request):
        if not calibration.authorized(request.cookies.get('robertao_calibracao')):raise HTTPException(401,'Acesso restrito. Entre com a senha.')
    def invoke(body,request,return_to_current=False):
        from .controle_remoto import remoto
        remoto().verificar(request,body.action)
        if body.resume_command is not None and not request.headers.get('x-robertao-camera-revision'):
            raise HTTPException(422,'Retomada exige a revisao da camera.')
        try:
            if body.action in {'habilitar','retomar'} and body.confirmed and body.resume_command is None:timing.ensure('cabeca')
            return coordinator.control(**body.model_dump(),return_to_current=return_to_current)
        except HeadCommunicationError as e:raise HTTPException(503,str(e)) from None
        except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.get(base+'/safety/global')
    def timing_status(request:Request):auth(request);return timing.snapshot()
    @router.post(base+'/safety/global')
    def timing_settings(body:GlobalTimingRequest,request:Request):
        auth(request)
        if not autorizado(request):raise HTTPException(403)
        if body.confirmed is not True:raise HTTPException(409,'Confirme supervisao presencial e corte fisico.')
        try:return timing.save(body.connection_timeout,body.pwm_timeout,body.revision)
        except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.get(base+'/safety')
    def safety_status(request:Request):
        auth(request)
        return {'hardware':hardware.snapshot(),'last_fault':coordinator.last_fault}
    @router.post(base+'/safety')
    def safety_settings(body:SafetyRequest,request:Request):
        auth(request)
        if not autorizado(request):raise HTTPException(403)
        if body.confirmed is not True:raise HTTPException(409,'Confirme supervisao e corte fisico acessivel.')
        try:return coordinator.control('seguranca',boot=body.boot,session=body.session,safety=body.model_dump(include={'contato','wifi','prazo','ttl_s'}))
        except HeadCommunicationError as e:raise HTTPException(503,str(e)) from None
        except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.get(base+'/safety/trunk')
    def trunk_safety_status(request:Request):
        auth(request)
        device=trunk_binding.get('device')
        if device is None:raise HTTPException(409,'Tronco nao configurado.')
        return device.snapshot()
    @router.post(base+'/safety/trunk')
    def trunk_safety_settings(body:TrunkSafetyRequest,request:Request):
        auth(request)
        if not autorizado(request):raise HTTPException(403)
        device=trunk_binding.get('device')
        if device is None:raise HTTPException(409,'Tronco nao configurado.')
        try:return device.control('seguranca',boot=body.boot,session=body.session,confirmed=body.confirmed,safety=body.model_dump(include={'contato','wifi','prazo'}))
        except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.post(base+'/calibration/login')
    def login(body:Login,request:Request,response:Response):
        try:token=calibration.login(body.password,request.client.host)
        except (ValueError,OSError):raise HTTPException(401,'Credencial invalida ou limite de tentativas; aguarde.') from None
        response.set_cookie('robertao_calibracao',token,httponly=True,samesite='strict',max_age=600,path='/painel')
        return {'authenticated':True,'expires_s':600}
    @router.post(base+'/calibration/logout')
    def logout(request:Request,response:Response):
        calibration.sessions.pop(request.cookies.get('robertao_calibracao'),None);response.delete_cookie('robertao_calibracao',path='/painel')
        return {'authenticated':False}
    @router.get(base+'/calibration')
    def read(request:Request):auth(request);return calibration.read()
    @router.get(base+'/safety/limits')
    def limits_read(request:Request):
        auth(request)
        from .limites import snapshot
        return snapshot(calibration)
    @router.put(base+'/safety/limits')
    def limits_save(body:CalibrationSave,request:Request):
        auth(request)
        if not autorizado(request):raise HTTPException(403)
        # Persistencia somente. Sessoes em curso continuam com a calibracao anterior.
        try:
            calibration.save(body.joints,body.revision,extended=True)
            from .limites import snapshot
            return snapshot(calibration)
        except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.put(base+'/calibration')
    def save(body:CalibrationSave,request:Request):
        auth(request)
        # Tronco e bracos tem travas proprias: nao segurar a cabeca enquanto sao consultados.
        if any(k.startswith('estomago.') for k in body.joints):
            device=trunk_binding.get('device')
            if device is None or device.refresh()['trunk'].get('armado') is not False:raise HTTPException(409,'Conecte o tronco e desligue seus sinais antes de alterar a calibracao.')
        for side in ['e','d']:
            if any(k.startswith('braco_'+side+'.') for k in body.joints):
                arm=(trunk_binding.get('arms') or {}).get(side)
                if arm is None or arm.refresh()['arm'].get('armado') is not False:raise HTTPException(409,'Conecte o braco selecionado e desligue seus sinais antes de alterar calibracao.')
        with hardware.control_lock:
            if any(k.startswith('cabeca.') for k in body.joints) and hardware.locally_approved('liberar_controle_unificado'):
                h=hardware.refresh()['head']
                if h.get('atuadores_habilitados') is not False:raise HTTPException(409,'Confirme manutencao pela rede antes de alterar calibracao.')
            try:return calibration.save(body.joints,body.revision)
            except ValueError as e:raise HTTPException(409,str(e)) from None
    @router.get(base+'/control/catalog')
    def catalog():return calibration.read()
    @router.get(base+'/presets')
    def read_presets():return expressions.list()
    @router.put(base+'/presets/{id}')
    def save_expression(id:str,body:ExpressionSave):
        try:return expressions.save(id,body.targets,body.checksum)
        except KeyError:raise HTTPException(404,'Expressao desconhecida.') from None
        except (ValueError,Conflict) as e:raise HTTPException(409,str(e)) from None
    @router.post(base+'/hardware/head/unified')
    def command(body:Command,request:Request):return invoke(body,request)
    @router.post(base+'/presets/{id}/execute')
    def execute(id:str,body:Command,request:Request):
        preset=next((p for p in expressions.list() if p['id']==id),None)
        if not preset:raise HTTPException(404)
        # Duas poses efemeras na RAM do executor; biblioteca permanece no Python.
        targets={k.split('.',1)[1]:v for k,v in preset['targets'].items()}
        return invoke(body.model_copy(update={'action':'alvos','targets':targets}),request,return_to_current=id=='piscar')
    return {'timing':timing,'trunk_binding':trunk_binding,'calibration':calibration,'coordinator':coordinator,'expressions':expressions}

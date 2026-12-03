"""INMP441 integrado: diagnostico PCM em RAM, separado da conversa e dos servos."""
from .controlador import autorizado
import io,json,math,secrets,threading,time,wave
from array import array
from fastapi import APIRouter,HTTPException,Request,Response
from pydantic import Field
from typing import Literal
from .dominio import StrictModel
from .unificado import AUDIO_VERSION,AUDIO_REPIN_VERSION,HORIZONTAL_PCA_VERSION

class MicCommand(StrictModel):
    action:Literal['diagnostico','conversa','parar']
    boot:int=Field(strict=True,ge=0,le=4294967295)
    confirmed:bool=Field(default=False,strict=True)

class Microphone:
    def __init__(self,hardware):
        self.hardware=hardware;self.lock=threading.RLock();self.audio_lock=threading.RLock()
        self.observation={'state':'not_checked'};self.expected_run=None
        self.pcm=bytearray();self.meter={'posts':0,'bytes':0,'rms':0,'peak':0,'clipped':0,'last_at':None}
    def config(self):
        c=json.loads(self.hardware.config_path.read_text(encoding='utf-8-sig'))
        if c.get('url')!='http://192.168.3.107' or len(c.get('token',''))<24:raise ValueError('Cabeca nao configurada.')
        return c
    def validate(self,p):
        version=p.get("firmware") if isinstance(p,dict) else None
        pins={AUDIO_VERSION:(18,19,34),AUDIO_REPIN_VERSION:(13,14,27),HORIZONTAL_PCA_VERSION:(13,14,27)}
        if version not in pins:raise ValueError("Firmware de microfone nao reconhecido.")
        bclk,ws,sd=pins[version]
        fields=dict(firmware=version,mac='F4:2D:C9:71:87:5C',mic_api=1,frequencia_hz=16000,canais=1,bits_pcm=16,bclk_gpio=bclk,ws_gpio=ws,sd_gpio=sd,canal_i2s='left')
        if not isinstance(p,dict) or any(p.get(k)!=v or type(p.get(k)) is not type(v) for k,v in fields.items()):raise ValueError('Pinagem INMP441 diverge da versao instalada.')
        if any(type(p.get(k)) is not int for k in ['boot_id','ultimo_comando','sessao']) or any(type(p.get(k)) is not bool for k in ['ativo','inicializado']) or p.get('modo') not in {'off','diagnostico','conversa'}:raise ValueError('Estado de audio incompleto.')
        if (p['ativo'] and not p['inicializado']) or p['ativo']!=(p['modo']!='off'):raise ValueError('Captacao inconsistente.')
        return p
    def snapshot(self):
        with self.audio_lock:return dict(microphone=dict(self.observation),diagnostic={**self.meter,'buffer_bytes':len(self.pcm),'run_active':self.expected_run is not None},sample_rate=16000,buffer_max_s=10)
    def refresh(self):
        with self.lock:
            try:
                p=self.validate(self.hardware.transport(self.config(),'/api/audio/status'));self.observation={**p,'state':'connected','observed_at':time.time()}
                with self.audio_lock:
                    if p['modo']!='diagnostico' or f"{p['boot_id']}:{p['sessao']}"!=self.expected_run:self.expected_run=None
            except Exception:self.observation={'state':'unavailable','observed_at':time.time()}
            return self.snapshot()
    def control(self,action,boot,confirmed):
        if action not in {'diagnostico','conversa','parar'} or type(boot) is not int:raise ValueError('Acao invalida.')
        if not confirmed:raise ValueError('Confirme a captacao de audio local.')
        with self.lock:
            c=self.config()
            if c.get('liberar_microfone') is not True:raise ValueError('Microfone ainda aguarda firmware instalado e liberacao.')
            try:p=self.validate(self.hardware.transport(c,'/api/audio/status'))
            except Exception:raise ValueError('Cabeca sem resposta no audio; consulte antes de iniciar. Nenhum comando enviado.') from None
            if boot!=p['boot_id']:
                with self.audio_lock:self.expected_run=None
                raise ValueError('Cabeca reiniciou; consulte o microfone.')
            data=dict(acao=action,boot_id=boot,comando_id=p['ultimo_comando']+1)
            with self.audio_lock:self.expected_run=None
            try:
                ack=self.validate(self.hardware.transport(c,'/api/audio/controle',data))
                if ack['boot_id']!=boot or ack['ultimo_comando']!=data['comando_id'] or ack['sessao']!=p['sessao']+1 or ack['modo']!=('off' if action=='parar' else action):raise ValueError('ACK de audio divergente.')
            except Exception:
                self.observation={'state':'unavailable','observed_at':time.time()}
                raise ValueError('Audio sem confirmacao. Nenhum comando sera repetido; consulte antes de retomar.') from None
            self.observation={**ack,'state':'connected','observed_at':time.time()}
            if action=='diagnostico':
                with self.audio_lock:
                    self.pcm.clear();self.meter={'posts':0,'bytes':0,'rms':0,'peak':0,'clipped':0,'last_at':None};self.expected_run=f"{boot}:{ack['sessao']}"
            return self.snapshot()
    def ingest(self,raw,run):
        if not raw or len(raw)>8192 or len(raw)%2:raise ValueError('PCM16 mono exige blocos pares de ate8192bytes.')
        with self.audio_lock:
            if not self.expected_run or run!=self.expected_run:raise ValueError('Teste encerrado ou sessao diferente.')
            samples=array('h');samples.frombytes(raw)
            self.meter.update(posts=self.meter['posts']+1,bytes=self.meter['bytes']+len(raw),rms=int(math.sqrt(sum(x*x for x in samples)/len(samples))),peak=max(abs(x) for x in samples),clipped=sum(x in {-32768,32767} for x in samples),last_at=time.time())
            self.pcm.extend(raw)
            if len(self.pcm)>320000:del self.pcm[:-320000]
            return {'ok':True,'diagnostic_only':True,'posts':self.meter['posts']}
    def wav(self):
        with self.audio_lock:pcm=bytes(self.pcm)
        if not pcm:raise ValueError('Ainda nao recebeu amostra de diagnostico.')
        stream=io.BytesIO()
        with wave.open(stream,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(pcm)
        return stream.getvalue()

def register_microphone(app,router,hardware):
    mic=Microphone(hardware);base='/painel/api/v1/microphone'
    def local(request):
        if not autorizado(request):raise HTTPException(403)
    @router.get(base+'/status')
    def status(refresh:bool=False):return mic.refresh() if refresh else mic.snapshot()
    @router.post(base+'/connect')
    def connect(request:Request):local(request);return mic.refresh()
    @router.post(base+'/control')
    def control(body:MicCommand,request:Request):
        local(request)
        try:return mic.control(**body.model_dump())
        except Exception as e:
            # Nunca refletir URLs, tokens ou excecoes de transporte privadas.
            if isinstance(e,ValueError):raise HTTPException(409,str(e)) from None
            raise HTTPException(503,'Microfone indisponivel; nenhum comando sera repetido.') from None
    @router.get(base+'/sample.wav')
    def sample(request:Request):
        local(request)
        try:return Response(mic.wav(),media_type='audio/wav',headers={'Cache-Control':'no-store','Content-Disposition':'inline; filename=robertao_microfone_teste.wav'})
        except ValueError as e:raise HTTPException(409,str(e)) from None
    raw_router=APIRouter()
    @raw_router.post('/audio_diagnostico')
    async def diagnostic(request:Request):
        if not request.client or request.client.host!='192.168.3.107':raise HTTPException(403)
        try:token=mic.config()['token']
        except Exception:raise HTTPException(503,'Cabeca nao configurada.') from None
        if not secrets.compare_digest(request.headers.get('x-robertao-token','').encode(),token.encode()):raise HTTPException(401)
        raw=bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>8192:raise HTTPException(413,'Bloco de audio grande demais.')
            raw.extend(part)
        try:return mic.ingest(bytes(raw),request.headers.get('x-robertao-audio-run',''))
        except ValueError as e:raise HTTPException(409,str(e)) from None
    app.include_router(raw_router)
    return mic

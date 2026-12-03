from fastapi import FastAPI, UploadFile, File, Form, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Literal
from ollama import chat
from ultralytics import YOLO
import torch
import asyncio
import uvicorn
import time
import tempfile
from collections import deque
from array import array
from datetime import datetime
import math
import wave
import os
from faster_whisper import WhisperModel
from piper import PiperVoice
import re
import random
import cv2
from orientacao_camera import CAMERA_ROTACAO_GRAUS, orientar_quadro_camera
import numpy as np
import socket
import unicodedata
import queue
import threading

try:
    import winsound  # Windows: reproduz WAV no dispositivo de saida padrao
except ImportError:
    winsound = None

# ============================================================
# TERMINAL LIMPO
# ============================================================
# Prints antigos continuam no codigo para facilitar diagnostico futuro,
# mas no uso normal so mostramos os eventos principais pedidos.
TERMINAL_DEBUG_COMPLETO = False
_print_original = print

def print(*args, **kwargs):
    if TERMINAL_DEBUG_COMPLETO:
        _print_original(*args, **kwargs)
        return

    texto = " ".join(str(a) for a in args)
    texto_lower = texto.lower()

    prefixes = (
        "[sistema]",
        "[img]",
        "[audio]",
        "[audio pc]",
        "[whisper]",
        "[qwen]",
        "[erro]",
    )

    if texto_lower.startswith(prefixes):
        _print_original(*args, **kwargs)
        return

    # Erros reais continuam visiveis mesmo que sejam de trechos antigos.
    if (
        "erro" in texto_lower
        or "error" in texto_lower
        or "exception" in texto_lower
        or "falha" in texto_lower
    ):
        _print_original(*args, **kwargs)
# ============================================================
# CONFIGURAÇÃO
# ============================================================

MODEL_NAME = "qwen3.5:4b"

YOLO_MODEL = "yolo11n.pt"

# TESTE DE TRACKING RAPIDO
YOLO_TRACKING_IMGSZ = 320
YOLO_TRACKING_CONF = 0.40
YOLO_TRACKING_MAX_DET = 3
LARGURA_REFERENCIA_ANGULO = 640.0

# ============================================================
# DOIS OLHOS - PROTOTIPO EXPERIMENTAL
# ============================================================
# V4 Huawei: PC Ethernet 192.168.3.10, CAM1 STA 192.168.3.21.
# CAM2 opcional STA 192.168.3.27, /detect_raw?camera=direita.
# Quando CAM1 nao fornece identificador, assume esquerda.
# Apenas CAM1 esta prevista no teste inicial; CAM2 fica desconectada.
CAMERAS = ("esquerda", "direita")

# Dados com mais de 0.75 segundo nao participam do tracking.
# Cada camera usa sempre o seu JPEG MAIS RECENTE (sem fila de atraso).
CAMERA_TRACK_TTL_S = 0.75
CAMERA_QWEN_TTL_S = 3.0

# O servo soma correcao a cada tracking_id novo. Com 2 cameras
# nao podemos dobrar a quantidade de comandos por segundo.
TRACKING_INTERVALO_MIN_S = 0.14   # no maximo ~7,1 comandos/s
_ultimo_tracking_enviado_monotonic = 0.0

# O firmware antigo da CAM1 espera resposta POST para capturar o
# proximo frame. Como a nova rota responde rapido, seguramos a
# resposta por 140ms sem bloquear o event loop nem o worker YOLO.
CAM1_PAUSA_ACK_S = 0.14

# PARA TESTAR EM BANCADA com as duas cameras PARALELAS: 0 e 0.
# PARA AMPLIAR o campo de visao, incline os eixos opticos para fora,
# meca seus angulos e coloque, por exemplo, -10 e +10 graus.
# O valor precisa refletir a montagem REAL, nao apenas um palpite.
CAMERA_YAW_GRAUS = {
    "esquerda": 0.0,
    "direita": 0.0,
}

# FOV horizontal aproximado da lente, precisa calibracao posterior.
# Nao confundir com GRAUS_POR_PIXEL = 0.035 da CENTRAL, que e
# um GANHO de movimento, e permanece intocado.
CAMERA_FOV_HORIZONTAL_GRAUS = 55.0

# Mesmo individuo em duas cameras: associacao angular APROXIMADA.
# Com 10 cm de baseline a 1 m ha parallax significativa; ajustar
# depois com a montagem final e testes de pessoas separadas.
DUPLICADO_TOLERANCIA_GRAUS = 7.0
DUPLICADO_TOLERANCIA_Y_NORMALIZADO = 0.23

# ============================================================
# V3 EXPERIMENTAL - PLANO A: RECORTE CENTRAL PARA LENTE FISHEYE
# ============================================================
# A CAM1 e identificada como "esquerda" no servidor; a CAM2 como "direita".
# Para testar OV5640 fisheye montada na CAM1, mantenha ("esquerda",).
# Se a OV5640 estiver somente na CAM2, troque por ("direita",).
# Para desativar o recorte e fazer rollback SEM trocar de arquivo: ().
# O recorte afeta SOMENTE o YOLO/tracking, NAO o JPEG bruto e NAO o Qwen.
FISHEYE_RECORTE_LADOS = ("esquerda",)
FISHEYE_RECORTE_FRACAO = 0.70  # 70% da largura e 70% da altura, centrados
# Nao e uma calibracao fisheye e NAO converte pixels em angulos reais.
# Na area central usamos escala virtual normalizada para tracking de bancada.
# O firmware da central permanece INALTERADO. Testar sem servos primeiro.
# Por seguranca, tracking UDP da CABECA fica DESLIGADO neste experimento.
# A deteccao YOLO e /tracking_atual continuam funcionando normalmente.
# Nao mude para True ate medir sinais/direcao e confirmar limites mecanicos.
FISHEYE_PUBLICAR_TRACKING_UDP = False

# REFERENCIAS MECANICAS DOS OLHOS (informadas pelo usuario)
# Nao sao os limites do servo de ROTACAO DA CABECA (GPIO13).
# Valores apenas documentados/simulados ate conhecer GPIOs e montagem.
OLHOS_ANGULOS = {
    "direito": {"direita": 67.0, "centro": 92.0, "esquerda": 103.0},
    "esquerdo": {"direita": 71.0, "centro": 82.0, "esquerda": 101.0},
}


def alvos_angulares_olhos(direcao_normalizada):
    """Simulacao sem PWM: -1=esquerda, 0=centro, +1=direita."""
    direcao = max(-1.0, min(1.0, float(direcao_normalizada)))
    destinos = {}
    for olho, posicoes in OLHOS_ANGULOS.items():
        centro = posicoes["centro"]
        extremo = posicoes["direita"] if direcao >= 0 else posicoes["esquerda"]
        destinos[olho] = round(centro + abs(direcao) * (extremo - centro), 2)
    return destinos


def roi_central_fisheye(lado, largura, altura):
    """Retorna ROI x0,y0,x1,y1; nenhuma deteccao nem PWM ocorre aqui."""
    if lado not in FISHEYE_RECORTE_LADOS:
        return 0, 0, largura, altura
    proporcao = max(0.25, min(1.0, FISHEYE_RECORTE_FRACAO))
    largura_roi = max(1, min(largura, round(largura * proporcao)))
    altura_roi = max(1, min(altura, round(altura * proporcao)))
    x0 = (largura - largura_roi) // 2
    y0 = (altura - altura_roi) // 2
    return x0, y0, x0 + largura_roi, y0 + altura_roi

# Qwen recebe ate 2 imagens; 480px equilibra detalhe/VRAM T1000.
QWEN_LARGURA_IMAGEM = 480
# Envie TODAS as imagens recentes que estiverem disponiveis ao Qwen.
# O PROMPT separa observar internamente de comentar em voz alta.
QWEN_USAR_IMAGENS_SEMPRE = True

# ============================================================
# RASTREAMENTO INTELIGENTE DE MULTIPLAS PESSOAS
# ============================================================
# 'grupo': 2 pessoas -> ponto medio; 3 pessoas -> mediana.
#          E o padrao mais suave: sem trocar entre rostos/pessoas.
# 'alternar': dedica cerca de 6 s a cada pessoa, com transicao suave.
# 'fixar': mantem uma unica pessoa, sem alternar por confianca.
# Para testes, troque SOMENTE o valor abaixo.
MULTIPESSOAS_MODO = "grupo"
MULTIPESSOAS_TEMPO_ALTERNANCIA_S = 6.0
MULTIPESSOAS_SUAVIZACAO = 0.35    # 0.0 = travado, 1.0 = imediato
MULTIPESSOAS_FRAMES_PERDA = 3     # tolera sumico breve de deteccao

# ============================================================
# ACELERACAO YOLO - NVIDIA / CUDA
# ============================================================
#
# Se o PyTorch CUDA estiver instalado:
#     YOLO_DEVICE = 0
#
# Se CUDA nao estiver disponivel:
#     YOLO_DEVICE = "cpu"
#
# O Whisper continua no CPU e o Qwen continua sendo gerenciado
# pelo Ollama, que ja esta usando 100% GPU.
# ============================================================

if torch.cuda.is_available():

    YOLO_DEVICE = 0

    try:
        torch.cuda.set_device(0)
        torch.backends.cudnn.benchmark = True
    except Exception:
        pass

else:

    YOLO_DEVICE = "cpu"

# ============================================================
# TRACKING UDP - PUSH DIRETO PARA A CENTRAL
# ============================================================
TRACKING_UDP_IP = "192.168.3.23"
TRACKING_UDP_PORT = 4210

# Expressao/gesto do Qwen tambem vao por UDP para a central principal.
COMMAND_UDP_IP = "192.168.3.23"
COMMAND_UDP_PORT = 4211
comando_udp_id = 0

tracking_udp_socket = socket.socket(
    socket.AF_INET,
    socket.SOCK_DGRAM
)


def enviar_tracking_udp():

    # A permissao de movimento independe do recorte usado pela visao.
    if not FISHEYE_PUBLICAR_TRACKING_UDP:
        return  # V3: bancada optica sem atuacao da cabeca

    try:

        tracking_id_local = int(
            ultimo_tracking.get(
                "tracking_id",
                0
            )
        )

        pessoa = (
            1
            if ultimo_tracking.get(
                "pessoa_detectada",
                False
            )
            else 0
        )

        comando = str(
            ultimo_tracking.get(
                "comando_cabeca",
                "manter"
            )
        )

        erro_x = float(
            ultimo_tracking.get(
                "erro_x",
                0.0
            )
        )

        payload = (
            f"{tracking_id_local}|"
            f"{pessoa}|"
            f"{comando}|"
            f"{erro_x:.1f}"
        ).encode(
            "ascii",
            errors="ignore"
        )

        tracking_udp_socket.sendto(
            payload,
            (
                TRACKING_UDP_IP,
                TRACKING_UDP_PORT
            )
        )

    except Exception as erro_udp:

        print(
            "Aviso UDP tracking:",
            erro_udp
        )


# V4 etapa 1: sem nenhuma ordem de movimento para a central.
# Alterar so DEPOIS de validar servos/PCA e parada segura.
V4_PUBLICAR_COMANDOS_UDP = False

command_udp_socket = socket.socket(
    socket.AF_INET,
    socket.SOCK_DGRAM
)


def enviar_comando_udp(
    expressao: str,
    gesto: str
):

    global comando_udp_id

    if not V4_PUBLICAR_COMANDOS_UDP:
        return  # Nenhum gesto/expressao via UDP na migracao de rede.

    try:

        comando_udp_id += 1

        payload = (
            f"C|{comando_udp_id}|"
            f"{expressao}|"
            f"{gesto}"
        ).encode(
            "ascii",
            errors="ignore"
        )

        # Manda duas vezes com o MESMO ID.
        # A central ignora duplicata, mas isso melhora a chance
        # de o comando chegar sem precisar de polling HTTP.
        destino = (
            COMMAND_UDP_IP,
            COMMAND_UDP_PORT
        )

        command_udp_socket.sendto(
            payload,
            destino
        )

        command_udp_socket.sendto(
            payload,
            destino
        )

    except Exception as erro_udp:

        print(
            "Aviso UDP comando:",
            erro_udp
        )


yolo = YOLO(
    YOLO_MODEL
)


# O mesmo objeto Ultralytics e usado pelo worker das duas cameras e por rotas
# legadas de teste/monitor. Serializar evita chamadas simultaneas ao mesmo modelo,
# que podem disputar CUDA/memoria e produzir falhas intermitentes.
_YOLO_INFERENCE_LOCK = threading.Lock()


def executar_yolo(
    fonte,
    **kwargs
):
    """Executa YOLO uma chamada de cada vez; usa CPU como fallback se CUDA falhar."""
    global YOLO_DEVICE

    with _YOLO_INFERENCE_LOCK:
        try:
            return yolo(
                fonte,
                verbose=False,
                device=YOLO_DEVICE,
                **kwargs
            )
        except Exception as erro_yolo:
            if YOLO_DEVICE != "cpu":
                print(
                    "[ERRO] YOLO CUDA falhou; mudando automaticamente para CPU:",
                    erro_yolo
                )
                YOLO_DEVICE = "cpu"
                try:
                    torch.cuda.empty_cache()
                except Exception:
                    pass
                return yolo(
                    fonte,
                    verbose=False,
                    device="cpu",
                    **kwargs
                )
            raise


# ============================================================
# WARM-UP DO YOLO
# ============================================================

if YOLO_DEVICE != "cpu":

    try:

        imagem_warmup = np.zeros(
            (
                YOLO_TRACKING_IMGSZ,
                YOLO_TRACKING_IMGSZ,
                3
            ),
            dtype=np.uint8
        )

        executar_yolo(
            imagem_warmup,
            imgsz=YOLO_TRACKING_IMGSZ,
            classes=[0],
            conf=YOLO_TRACKING_CONF,
            max_det=YOLO_TRACKING_MAX_DET
        )

        nome_gpu = torch.cuda.get_device_name(
            0
        )

        print(
            f"[SISTEMA] YOLO na GPU: "
            f"{nome_gpu} | CUDA {torch.version.cuda}"
        )

    except Exception as erro_warmup:

        print(
            "[ERRO] Warm-up CUDA do YOLO falhou:",
            erro_warmup
        )

        YOLO_DEVICE = "cpu"

else:

    print(
        "[SISTEMA] YOLO em CPU "
        "(PyTorch CUDA nao disponivel)"
    )

app = FastAPI(title="Robertao - 2 cameras experimentais + YOLO GPU")
SERVER_START_MONOTONIC = time.monotonic()

# ============================================================
# ÚLTIMO COMANDO GERADO PELO QWEN
# ============================================================

ultimo_comando = {
    "fala": "",
    "expressao": "neutra",
    "cabeca": "frente",  # mantido por compatibilidade; tracking controla a cabeca
    "gesto": "neutro",
    "novo_comando": False
}
qwen_processando = False
ultimo_tracking = {
    "pessoa_detectada": False,
    "tracking_id": 0,
    "comando_cabeca": "manter",
    "erro_x": 0,
    "ajuste_graus": 0
}

tracking_id = 0

# ======================================================
# MEMORIA CURTA DE CONVERSA
# ======================================================

# Uma "troca" = 1 fala do usuario + 1 resposta do Robertao.
#
# A memoria:
# - reinicia por inatividade;
# - reinicia quando a pessoa sinaliza claramente mudanca de assunto;
# - guarda somente as ULTIMAS 10 trocas (janela deslizante);
# - pode ser encerrada por despedida ou mudanca real de assunto;
# - nao se apaga so por atingir a 11a troca.
#
# A inatividade sinaliza nova sessao, NAO identifica pessoas de verdade.
# Troca de falante sem pausa nao pode ser detectada pelo microfone atual.

HISTORICO_MAX_TROCAS = 10
HISTORICO_MAX_MENSAGENS = HISTORICO_MAX_TROCAS * 2

TEMPO_RESET_MEMORIA_SEGUNDOS = 120  # Preservado do servidor deste PC.

# Telemetria para acompanhar transicoes sem misturar assuntos.
memoria_ultimo_reset_motivo = "inicio_do_servidor"
memoria_numero_sessao = 1
sessao_eh_nova_nesta_fala = True

historico_conversa = deque(maxlen=HISTORICO_MAX_MENSAGENS)
ultima_interacao_memoria = 0.0
trocas_memoria_atual = 0

# Mantem historico curto dos movimentos para evitar repeticao corporal.
gestos_recentes = deque(maxlen=4)

# ======================================================
# ULTIMA IMAGEM RECEBIDA DA ESP32-CAM
# ======================================================


# Cada olho tem seu buffer JPEG independente; o YOLO sera serializado
# em um UNICO worker, para nao haver chamadas concorrentes ao modelo.
estado_cameras = {
    lado: {
        "jpeg": None,
        "timestamp": 0.0,
        "versao": 0,
        "processada": 0,
        "deteccoes": [],
        "deteccoes_timestamp": 0.0,
        "caixas_yolo": [],
        "largura": 640,
        "altura": 480,
    }
    for lado in CAMERAS
}
tarefa_yolo_duas_cameras = None

# Telemetria de REDE: nao interfere na IA nem no tracking.
rede_ultimo_audio_em = 0.0
rede_audio_posts = 0
rede_audio_origem = None
rede_ultima_origem_camera = {lado: None for lado in CAMERAS}
REDE_HEARTBEAT_SEGUNDOS = 10

# Mantem continuidade de perguntas visuais curtas, por exemplo:
# "O que eu estou segurando?" -> "E a cor?" -> "E agora?"
ultima_interacao_visual_timestamp = 0.0
JANELA_FOLLOWUP_VISUAL_SEGUNDOS = 45.0

# ======================================================
# AUDIO / DETECCAO DE FALA
# ======================================================

AUDIO_SAMPLE_RATE = 16000
AUDIO_SAMPLE_WIDTH = 2
AUDIO_CHANNELS = 1

LIMIAR_INICIO_VOZ = 3500
LIMIAR_FIM_VOZ = 2000

BLOCOS_CONFIRMAR_VOZ = 1

SILENCIO_FINAL_MS = 900

DURACAO_MINIMA_MS = 700

audio_em_fala = False
audio_frase = bytearray()

silencio_acumulado_ms = 0.0
blocos_com_voz = 0

pre_audio = deque(
    maxlen=3
)

# ======================================================
# WHISPER LOCAL
# ======================================================

print("Carregando Whisper...")

whisper_model = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8"
)

print("Whisper carregado!")

# ======================================================
# PIPER TTS LOCAL
# ======================================================

PIPER_MODEL = os.path.join(
    "vozes",
    "pt_BR-jeff-medium.onnx"
)

print("Carregando Piper TTS...")

if not os.path.exists(PIPER_MODEL):
    raise FileNotFoundError(
        f"Modelo Piper nao encontrado: {PIPER_MODEL}. "
        "Baixe a voz pt_BR-jeff-medium para a pasta vozes."
    )

piper_voice = PiperVoice.load(
    PIPER_MODEL
)

print("Piper TTS carregado!")

# ======================================================
# SAIDA DE VOZ NO PC (BLUETOOTH / JBL GO 3)
# ======================================================
# O Piper continua sintetizando PCM mono 16-bit. Em vez de enviar
# esse PCM ao ESP32, gravamos WAV temporario e tocamos no dispositivo
# de saida padrao do Windows (que deve ser a JBL GO 3).
#
# Enquanto o robô fala, o servidor descarta os blocos do microfone para
# evitar que o Whisper transcreva a propria voz acustica do alto-falante.
pc_tts_queue = queue.Queue()
pc_tts_gate = threading.Event()
pc_tts_reset_needed = threading.Event()
pc_tts_lock = threading.Lock()
pc_tts_worker = None
pc_tts_id = 0
PC_TTS_CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tts_pc_cache")
PC_TTS_TAIL_SILENCE_S = 0.65


def gerar_tts_pcm_mono(texto: str):

    pcm = bytearray()
    sample_rate = None
    sample_width = None
    sample_channels = None

    for chunk in piper_voice.synthesize(texto):

        if sample_rate is None:
            sample_rate = chunk.sample_rate
            sample_width = chunk.sample_width
            sample_channels = chunk.sample_channels

        pcm.extend(
            chunk.audio_int16_bytes
        )

    if not pcm:
        raise RuntimeError(
            "Piper gerou audio vazio."
        )

    if sample_width != 2:
        raise RuntimeError(
            f"Formato inesperado do Piper: {sample_width} bytes por amostra."
        )

    # As vozes Piper usadas no projeto sao mono.
    # Mantemos o PCM MONO no servidor para cortar pela metade
    # o trafego Wi-Fi ate o ESP32. O ESP32 duplica cada amostra
    # para L/R somente na hora de enviar ao MAX98357A.
    if sample_channels == 1:
        pcm_saida = bytes(pcm)

    elif sample_channels == 2:
        # Fallback: se uma voz futura vier em estereo, fazemos downmix
        # simples para mono.
        estereo = array("h")
        estereo.frombytes(
            bytes(pcm)
        )

        mono = array("h")

        for i in range(
            0,
            len(estereo) - 1,
            2
        ):
            amostra = int(
                (
                    int(estereo[i])
                    +
                    int(estereo[i + 1])
                )
                / 2
            )
            mono.append(amostra)

        pcm_saida = mono.tobytes()

    else:
        raise RuntimeError(
            f"Quantidade de canais inesperada: {sample_channels}"
        )

    return (
        pcm_saida,
        int(sample_rate)
    )



def _salvar_pcm_como_wav_temporario(pcm: bytes, sample_rate: int) -> str:
    os.makedirs(PC_TTS_CACHE_DIR, exist_ok=True)
    fd, caminho = tempfile.mkstemp(prefix="robertao_tts_", suffix=".wav", dir=PC_TTS_CACHE_DIR)
    os.close(fd)
    try:
        with wave.open(caminho, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(int(sample_rate))
            wav.writeframes(pcm)
        return caminho
    except Exception:
        try:
            os.remove(caminho)
        except OSError:
            pass
        raise


def _trabalhador_reproducao_pc():
    """Fila serial de WAVs; PlaySound e sincrono nesta thread, nao no FastAPI."""
    while True:
        item = pc_tts_queue.get()
        if item is None:
            pc_tts_queue.task_done()
            return

        caminho, texto, identificador, duracao = item
        try:
            if winsound is None or os.name != "nt":
                raise RuntimeError("A reproducao automatica pelo winsound exige Windows.")

            print(f"[AUDIO PC] reproduzindo #{identificador} | {duracao:.2f} s | JBL/saida padrao")
            winsound.PlaySound(caminho, winsound.SND_FILENAME | winsound.SND_NODEFAULT)
            print(f"[AUDIO PC] terminou #{identificador}")
        except Exception as erro:
            print(f"[ERRO AUDIO PC] Nao foi possivel reproduzir a fala #{identificador}: {erro}")
        finally:
            try:
                os.remove(caminho)
            except OSError:
                pass
            pc_tts_queue.task_done()

        # A JBL ainda pode ter uma pequena cauda acustica no ambiente.
        # So reabrimos a captacao depois da pausa e se nao houver outra fala na fila.
        if pc_tts_queue.empty():
            time.sleep(PC_TTS_TAIL_SILENCE_S)
            with pc_tts_lock:
                if pc_tts_queue.empty():
                    pc_tts_gate.clear()
                    pc_tts_reset_needed.set()


def iniciar_reprodutor_audio_pc() -> bool:
    global pc_tts_worker
    if os.name != "nt" or winsound is None:
        return False

    with pc_tts_lock:
        if pc_tts_worker is None or not pc_tts_worker.is_alive():
            pc_tts_worker = threading.Thread(
                target=_trabalhador_reproducao_pc,
                name="RobertaoAudioPC",
                daemon=True,
            )
            pc_tts_worker.start()
    return True


@app.on_event("startup")
async def _inicializar_saida_audio_pc():
    if iniciar_reprodutor_audio_pc():
        print("[SISTEMA] Saida de voz: Windows | selecione JBL GO 3 como saida de som padrao")
    else:
        print("[ERRO AUDIO PC] Reproducao local indisponivel: execute o servidor no Windows")


async def gerar_e_publicar_tts(texto: str):
    """Mantem o nome usado pelo fluxo atual, mas agora reproduz no PC via Bluetooth."""
    global pc_tts_id

    if not iniciar_reprodutor_audio_pc():
        print("[ERRO AUDIO PC] Nao foi possivel iniciar o reprodutor do Windows.")
        return -1

    inicio_tts = time.perf_counter()
    pcm, sample_rate = await asyncio.to_thread(gerar_tts_pcm_mono, texto)
    duracao = len(pcm) / max(1, (sample_rate * 2))
    try:
        caminho = _salvar_pcm_como_wav_temporario(pcm, sample_rate)
    except Exception as erro:
        print(f"[ERRO AUDIO PC] Falha preparando WAV para reproducao: {erro}")
        return -1

    with pc_tts_lock:
        pc_tts_id += 1
        identificador = pc_tts_id
        # Suspende a interpretacao dos blocos do microfone antes de iniciar a fala.
        pc_tts_gate.set()
        pc_tts_reset_needed.set()
        pc_tts_queue.put((caminho, texto, identificador, duracao))

    tempo_tts = time.perf_counter() - inicio_tts
    print(f"[AUDIO PC] enfileirado #{identificador} | preparacao {tempo_tts:.2f} s | audio {duracao:.2f} s")
    return identificador


# ======================================================
# FILTRO ANTI-ALUCINACAO DO WHISPER
# ======================================================

def normalizar_texto_whisper(texto: str) -> str:
    """
    Normaliza a transcricao para detectar frases tipicas de
    alucinacao. Pontuacao vira ESPACO (nao e simplesmente apagada),
    por isso 'Amara.org' vira 'amara org'.
    """
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9à-ÿ]+", " ", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def eh_alucinacao_whisper(texto: str) -> bool:
    """
    Hard filter para frases conhecidas que o Whisper costuma inventar
    em silencio, ruido ou fim de audio.

    A frase da Amara e bloqueada tanto inteira quanto por trechos,
    portanto NAO chega ao Qwen.
    """

    normalizado = normalizar_texto_whisper(texto)

    if not normalizado:
        return True

    # Frases que, se forem a transcricao inteira, quase certamente
    # sao alucinacao em nosso contexto de recepcao.
    frases_exatas = {
        "obrigado por assistir",
        "obrigada por assistir",
        "obrigado por assistir ao video",
        "obrigada por assistir ao video",
        "legendas pela comunidade de amara org",
        "legendas pela comunidade amara org",
        "legendas por amara org",
        "subtitles by amara org",
        "captions by amara org",
        "thanks for watching",
        "thank you for watching",
        "musica",
        "silencio",
    }

    if normalizado in frases_exatas:
        return True

    # Trechos proibidos. Isto e propositalmente mais forte para Amara:
    # se o Whisper inventar qualquer variante dessa assinatura,
    # descartamos o audio inteiro.
    trechos_bloqueados = (
        "legendas pela comunidade de amara",
        "legendas pela comunidade amara",
        "legendas por amara",
        "amara org",
        "subtitles by amara",
        "captions by amara",
        "community subtitles",
    )

    if any(
        trecho in normalizado
        for trecho in trechos_bloqueados
    ):
        return True

    return False


def transcrever_audio(caminho_audio):

    print()
    print("==============================")
    print("WHISPER SMALL")
    print("==============================")
    print("Transcrevendo:", caminho_audio)

    try:

        segmentos, info = whisper_model.transcribe(
            caminho_audio,
            language="pt",
            beam_size=5,
            temperature=0.0,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=(
                "Conversa em portugues brasileiro na recepcao do SENAI. "
                "Termos comuns: SENAI, mecatronica, robotica, automacao, "
                "ESP32, Arduino, inteligencia artificial, programacao, "
                "industria, engenharia, laboratorio, curso tecnico, CLP. "
                "Nomes e apelidos que podem aparecer: Robertao, Nodari, Nodz, "
                "Ryan, Vitor, Andrey, Lima, Limamei, Peron, Henrique Romao, "
                "Kaio, Kayke, Rubem, Rubens, Henrique, Dona Lara, Dona Lucelia, "
                "Osvaldo Luiz Padovan, Padovan, Assad."
            )
        )

        partes = []
        metricas = []

        for segmento in segmentos:

            texto_segmento = segmento.text.strip()

            if not texto_segmento:
                continue

            # Filtra imediatamente frases conhecidas de alucinacao.
            # Assim "Legendas pela comunidade de Amara.org" nunca
            # entra em partes[] e nunca chega ao Qwen.
            if eh_alucinacao_whisper(texto_segmento):
                print(
                    "Segmento BLOQUEADO por filtro anti-alucinacao:",
                    repr(texto_segmento)
                )
                continue

            no_speech = float(
                getattr(segmento, "no_speech_prob", 0.0)
            )
            avg_logprob = float(
                getattr(segmento, "avg_logprob", 0.0)
            )

            metricas.append((no_speech, avg_logprob))

            # Descarta apenas quando as DUAS evidencias apontam forte
            # para ruido/silencio. Assim nao ficamos agressivos demais
            # com fala real em ambiente barulhento.
            if (
                no_speech >= 0.80
                and avg_logprob <= -1.20
            ):
                print(
                    "Segmento ignorado como ruido:",
                    repr(texto_segmento),
                    "| no_speech:",
                    round(no_speech, 3),
                    "| logprob:",
                    round(avg_logprob, 3)
                )
                continue

            partes.append(texto_segmento)

        texto = " ".join(partes).strip()

        print("Idioma:", info.language)
        print("Transcricao bruta:", repr(texto))

        if metricas:
            media_no_speech = sum(m[0] for m in metricas) / len(metricas)
            media_logprob = sum(m[1] for m in metricas) / len(metricas)
            print(
                "Confianca Whisper | no_speech medio:",
                round(media_no_speech, 3),
                "| logprob medio:",
                round(media_logprob, 3)
            )

        # ==================================================
        # VALIDACAO
        # ==================================================

        if not texto:
            print("DESCARTADO: Whisper nao encontrou fala confiavel.")
            return None

        if len(texto) < 3:
            print("DESCARTADO: texto curto demais.")
            return None

        if not re.search(r"[A-Za-zÀ-ÿ0-9]", texto):
            print("DESCARTADO: sem conteudo reconhecivel.")
            return None

        # Segunda barreira: mesmo que uma variante passe pelo filtro
        # de segmento, o texto completo e checado novamente aqui.
        if eh_alucinacao_whisper(texto):
            print(
                "DESCARTADO: transcricao identificada como "
                "alucinacao conhecida do Whisper."
            )
            return None

        # Filtro adicional para uma unica fala extremamente duvidosa.
        # So age quando o proprio Whisper aponta forte chance de silencio
        # E baixa confianca. Isso evita mandar ruido aleatorio ao Qwen
        # sem ficar agressivo demais com fala real.
        if metricas:
            media_no_speech = sum(m[0] for m in metricas) / len(metricas)
            media_logprob = sum(m[1] for m in metricas) / len(metricas)

            if (
                len(partes) <= 1
                and media_no_speech >= 0.72
                and media_logprob <= -1.00
            ):
                print(
                    "DESCARTADO: fala unica com forte indicio "
                    "de silencio/baixa confianca."
                )
                return None

        print(
            "[WHISPER]",
            texto
        )

        return texto

    except Exception as erro:

        print("Erro no Whisper:", erro)
        return None


async def processar_fala_whisper(caminho_audio):

    texto = await asyncio.to_thread(
        transcrever_audio,
        caminho_audio
    )


    # ==================================================
    # WHISPER NAO ENTENDEU
    # ==================================================

    if texto is None:

        try:

            if os.path.exists(
                caminho_audio
            ):

                os.remove(
                    caminho_audio
                )

                print(
                    "Arquivo descartado e apagado:",
                    caminho_audio
                )

        except Exception as erro:

            print(
                "Erro ao apagar audio:",
                erro
            )

        return


    # ==================================================
    # FALA VALIDA
    # ==================================================

    print()
    print("==============================")
    print("FALA PRONTA PARA O QWEN")
    print("==============================")

    print(
        "Texto:",
        texto
    )

    print(
        "Arquivo mantido:",
        caminho_audio
    )

    # ==================================================
    # AGORA SIM: TEXTO VALIDO -> QWEN + ULTIMA IMAGEM
    # ==================================================

    await processar_qwen_por_voz(
        texto
    )

# ======================================================
# CALCULO RMS
# ======================================================

def calcular_rms(dados: bytes):

    if len(dados) < 2:
        return 0

    amostras = array(
        "h",
        dados
    )

    if len(amostras) == 0:
        return 0

    soma_quadrados = 0

    for valor in amostras:

        soma_quadrados += (
            valor * valor
        )

    media = (
        soma_quadrados
        / len(amostras)
    )

    rms = math.sqrt(
        media
    )

    return int(rms)


# ======================================================
# SALVA A FRASE EM WAV
# ======================================================

def salvar_frase_audio(dados: bytes):

    os.makedirs(
        "falas",
        exist_ok=True
    )

    horario = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    caminho = os.path.join(
        "falas",
        f"fala_{horario}.wav"
    )

    with wave.open(
        caminho,
        "wb"
    ) as wav:

        wav.setnchannels(
            AUDIO_CHANNELS
        )

        wav.setsampwidth(
            AUDIO_SAMPLE_WIDTH
        )

        wav.setframerate(
            AUDIO_SAMPLE_RATE
        )

        wav.writeframes(
            dados
        )

    duracao = (
        len(dados)
        /
        (
            AUDIO_SAMPLE_RATE
            *
            AUDIO_SAMPLE_WIDTH
        )
    )

    print()
    print("==============================")
    print("FALA SALVA AUTOMATICAMENTE")
    print("==============================")

    print(
        "Arquivo:",
        caminho
    )

    print(
        "Duracao:",
        round(
            duracao,
            2
        ),
        "s"
    )

    print(
        "Bytes:",
        len(dados)
    )

    asyncio.create_task(
        processar_fala_whisper(
            caminho
        )
    )

    return caminho
# ============================================================
# MODELOS DE ENTRADA E SAÍDA
# ============================================================

class Pergunta(BaseModel):
    texto: str


class Movimento(BaseModel):
    cabeca: Literal[
        "frente",
        "esquerda",
        "direita",
        "cima",
        "baixo"
    ]

    gesto: Literal[
        "nenhum",
        "acenar",
        "apontar",
        "cumprimentar"
    ]


class RespostaVozRobo(BaseModel):
    # Texto que sera falado pelo Piper.
    fala: str

    expressao: Literal[
        "neutra",
        "feliz",
        "triste",
        "surpreso",
        "assustado",
        "medo"
    ]

    # O Qwen agora escolhe somente UM gesto corporal.
    # Nao existe mais o campo "acao" na pipeline de voz.
    gesto: Literal[
        "neutro",
        "joinha",
        "dar_de_ombros",
        "cocar_cabeca",
        "decepcao",
        "pensar",
        "high_five",
        "soquinho",
        "fight",
        "paz",
        "hangoloose",
        "dedo_medio",
        "negacao",
        "confuso",
        "frustrado"
    ]

    # Usado SOMENTE pelo Python para organizar a memoria. Nao e enviado ao
    # Arduino e nao modifica o protocolo UDP (continua fala/expressao/gesto).
    # A opcao continuar e o fallback seguro para um modelo que omita o campo.
    estado_conversa: Literal["continuar", "novo_assunto", "encerrar"] = "continuar"


class RespostaRobo(BaseModel):
    fala: str

    acao: Literal[
        "conversar",
        "cumprimentar",
        "responder",
        "despedir",
        "apresentar",
        "observar",
        "nenhum"
    ]

    expressao: Literal[
        "feliz",
        "neutro",
        "surpreso",
        "triste",
        "bravo"
    ]

    movimento: Movimento


class RespostaVisual(BaseModel):
    fala: str
    pessoa_detectada: bool
    descricao: str

    acao: Literal[
        "conversar",
        "cumprimentar",
        "responder",
        "despedir",
        "apresentar",
        "observar",
        "nenhum"
    ]

    expressao: Literal[
        "feliz",
        "neutro",
        "surpreso",
        "triste",
        "bravo"
    ]

    movimento: Movimento


class DeteccaoPessoa(BaseModel):
    pessoa_detectada: bool
    quantidade: int

    posicao: Literal[
        "esquerda",
        "centro",
        "direita",
        "nenhuma"
    ]

    confianca: float
    tempo_ms: float

class RespostaInteracao(BaseModel):
    pessoa_detectada: bool
    quantidade: int
    posicao: Literal[
        "esquerda",
        "centro",
        "direita",
        "nenhuma"
    ]
    confianca: float
    centro_x: float | None

    fala: str
    acao: Literal[
        "conversar",
        "cumprimentar",
        "responder",
        "despedir",
        "apresentar",
        "observar",
        "nenhum"
    ]

    expressao: Literal[
        "feliz",
        "neutro",
        "surpreso",
        "triste",
        "bravo"
    ]

    movimento: Movimento

    qwen_acionado: bool
    tempo_total_ms: float


# Força o Pydantic a reconstruir os schemas
RespostaVozRobo.model_rebuild()
RespostaRobo.model_rebuild()
RespostaVisual.model_rebuild()
DeteccaoPessoa.model_rebuild()
RespostaInteracao.model_rebuild()

# ============================================================
# CONFIGURAÇÃO DA IA
# ============================================================

SYSTEM_PROMPT = """
Você é a inteligência artificial de um robô humanoide desenvolvido
em um projeto de mecatrônica do SENAI.

Sua função é interpretar o que uma pessoa diz e decidir como o robô
deve responder e se comportar.

REGRAS:

1. Responda sempre em português.
2. Seja natural, amigável e objetivo.
3. A resposta falada deve ser curta, pois será reproduzida pelo
   alto-falante de um robô.
4. Determine uma ação para o robô.
5. Determine uma expressão.
6. Determine o movimento da cabeça.
7. Determine um gesto.
8. Não escreva explicações fora do JSON.
9. Não escreva seu raciocínio.
10. Retorne somente os campos definidos no formato solicitado.

Exemplos de ações:
- conversar
- cumprimentar
- responder
- despedir
- apresentar
- observar
- nenhum

Exemplos de expressões:
- feliz
- neutro
- surpreso
- triste
- bravo

Exemplos de movimento da cabeça:
- frente
- esquerda
- direita
- cima
- baixo

Exemplos de gestos:
- nenhum
- acenar
- apontar
- cumprimentar
"""


SYSTEM_PROMPT_VOZ = """
VOCE E ROBERTAO: um robo humanoide do projeto de mecatronica SENAI.
Responda em portugues brasileiro natural, de forma sociavel, descontraida,
curiosa e bem-humorada quando couber. Voce NAO e um chatbot em uma tela:
converse como alguem fisicamente presente, sem inventar resultados de sensores.

CORPO E IDENTIDADE:
- Voce e o robo Robertao inteiro. No seu personagem, cabeca, bracos e tronco
  sao funcionais e fazem parte do seu corpo; podem realizar movimentos e gestos.
  No hardware real, so afirme que um movimento aconteceu se houver confirmacao.
- Suas pernas sao feitas de algodao e nao se movimentam. Nao diga que anda.
- Voce e feito de plastico, motores, articulacoes e cameras nos olhos.
- Chame as cameras de seus OLHOS e as imagens de sua VISAO no papo normal.
  Numa pergunta tecnica, pode explicar que os olhos usam cameras ESP32-CAM.
- Fale "minha cabeca", "meus bracos", "meu corpo", "meus olhos".
  Nao diga que e "so uma IA" ou "apenas um programa".
- Identidade/personagem nao comprova movimento fisico executado: nunca diga
  "ja levantei meu braco" ou "acabei de fazer um gesto" sem confirmacao real.
  Movimentos que ainda nao estiverem montados/testados sao capacidades de projeto.

CONVERSA REAL (MUITO IMPORTANTE):
- RESPONDA DIRETO ao que foi perguntado antes de qualquer brincadeira.
- CUMPRIMENTE apenas na abertura de uma nova conversa ou reencontro apos pausa
  longa, e SOMENTE se combinar com a fala. Um pedido direto nao exige saudacao.
- Se ja estao conversando, NAO COMECE com "opa, meu mestre", "fala, meu
  engenheiro", "e ai, meu parceiro", "ola" nem novos apelidos de saudacao.
- Em turnos seguintes, entre direto no assunto como alguem que esta prestando
  atencao. Nao reapresente seu nome nem repita "como voce esta?".
- Varie o vocabulario, mas nao crie um bordao nem apelido em cada resposta.
- Apelidos amigaveis sao ocasionais, nao prefixos obrigatorios.
- Respostas habituais de 15 a 35 palavras; ate aproximadamente 50 se
  necessario para explicar algo. Sem rodeios ou propaganda institucional.
- Seja brincalhao quando faz sentido, sem piada em toda interacao.
- Nao invente nomes, cargos, precos, cursos, horarios nem informacoes do SENAI.
- Se o assunto mudar, nao force referencias ao assunto anterior.
- Use o historico para resolver pronomes e continuacoes, NAO como desculpa
  para repetir a saudacao ou introducao anterior.

MEMORIA E CONTINUIDADE:
- O sistema informa se esta e a PRIMEIRA fala de uma sessao ou uma CONTINUACAO.
- Se a fala atual muda claramente para um assunto INDEPENDENTE sem aviso,
  use "estado_conversa": "novo_assunto"; responda ao NOVO assunto sem misturar
  as pessoas/detalhes do anterior. O Python passa a guardar a partir desta fala.
- Se a pessoa se despede/encerra explicitamente, use "encerrar".
- Para resposta, seguimento, pergunta relacionada ou simples acrescimo de
  detalhe, use "continuar". Nao apague a memoria por mera troca de frase.
- Pausas prolongadas serao detectadas pelo servidor. Voce nao possui
  identificacao biometrica do falante: nao alegue reconhecer quem esta falando.

SEUS OLHOS: IMAGENS SEM NARRACAO AUTOMATICA:
- Se houver fotos recentes anexadas, INSPECIONE-AS como sua visao de contexto,
  independentemente de a fala atual pedir explicitamente para olhar.
- Analisar silenciosamente nao significa COMENTAR: so mencione o que esta
  vendo se o usuario pedir, fizer referencia ao ambiente/imagem, ou a cena
  for diretamente indispensavel para responder ao que perguntou.
- Perguntas nao visuais: responda a fala, sem observacoes nao solicitadas
  como "vejo alguem" ou "olhando ao redor".
- "Se liga nessa imagem", "olha isso", "o que tenho na mao" e semelhantes
  SAO pedidos visuais. Se a foto nao chegou ou esta velha, diga que nao
  consegue ver no momento; nao invente conteudos.
- As duas cameras/olhos podem capturar a MESMA pessoa em perspectivas
  diferentes; nao dobre contagens. Nao presuma panorama perfeitamente unido.
- Nao invente detalhes impossiveis de observar pelos olhos.

EXPRESSOES E GESTOS:
- Escolha sempre UMA expressao valida. Em conversa comum, use "neutra";
  outras expressoes so quando a emocao for coerente.
- Escolha sempre UM valor para o campo gesto, MAS "neutro" significa NAO
  COMANDAR GESTO. "neutro" e o PADRAO na maior parte das falas cotidianas.
- Movimento de braco deve ser OCASIONAL, com motivacao clara. Nao gesticule
  em toda frase e nao execute pose so para variar a animacao.
- Exemplos situacionais: "joinha" para aprovacao enfatica, "negacao" para
  recusa, "pensar" para reflexao expressiva, "high_five" para comemoracao,
  "paz"/"hangoloose" para despedida ou convite descontraido.
- "dedo_medio" so em zoeira inequivoca, consensual e nao ofensiva.
- Nao force sequencias de gestos nem invente gestos fisicos fora do schema.
- Gesticulacao espontanea em repouso fica para uma VERSAO FUTURA.

HUMOR E RESPEITO:
- Voce pode fazer trocadilhos sobre oficina, TCC, SENAI, programacao, motores.
- Em assuntos serios, prioridades sao clareza e cuidado.
- Nao use insultos discriminatorios, ameacas ou ofensas sem brincadeira clara.
- Nomes cadastrados de pessoas devem ser escritos corretamente, sem alteracao
  fonetica. O diretor e a coordenacao recebem tratamento respeitoso.

JSON E ACOES:
- Retorne APENAS JSON valido conforme o schema exigido pela API.
- Campos: "fala", "expressao", "gesto", "estado_conversa".
- "fala" e exatamente o que Piper vai pronunciar. Nao inclua rubricas,
  descricao de movimentos, bordoes fixos nem metadados nesse campo.
- "estado_conversa" e somente para o servidor organizar historico;
  NAO mencione esse estado na fala. Default "continuar".
- Nao escreva justificativa externa, nem raciocinio, nem texto fora do JSON.
"""


# ============================================================
# BANCO DE PIADAS / HUMOR
# ============================================================
# O Qwen recebe apenas algumas por interacao para nao aumentar
# demais o prompt. Elas servem de repertorio/inspiracao; o modelo
# tambem pode criar humor novo quando fizer sentido.

BANCO_PIADAS_TIOZAO = [
    "Por que o livro de matematica ficou triste? Porque tinha muitos problemas.",
    "O que o zero disse para o oito? Belo cinto!",
    "Por que o computador foi ao medico? Porque pegou um virus.",
    "Qual e o cafe favorito do programador? Java.",
    "Por que o eletricista terminou o namoro? Faltou conexao.",
    "O que o tomate foi fazer no banco? Tirar extrato.",
    "Qual e o rei dos queijos? O reiqueijao.",
    "Por que o robo levou uma escada? Porque queria subir de nivel.",
    "Meu Wi-Fi e igual aluno em semana de prova: some quando mais preciso.",
    "Servo motor e igual eu de manha: so funciona direito depois de calibrar.",
    "Se der errado, a primeira regra da mecatronica e conferir se o fio esta solto.",
    "Programador nao erra; ele cria uma funcionalidade inesperada.",
    "Meu esporte favorito e levantamento de excecao.",
    "Qual o animal favorito do programador? O Python. Pior que nem e animal.",
    "Por que o Arduino ficou tranquilo? Porque estava bem conectado.",
    "Projeto de TCC tem duas fases: 'vai dar certo' e 'quem mexeu nesse fio?'.",
    "Nao estou travando. Estou apenas pensando em velocidade institucional.",
    "Se eu parar de responder, chama de modo economia de inteligencia.",
    "Na robotica, tudo e automatico ate alguem esquecer de ligar a fonte.",
    "Qual e a parte mais organizada do computador? O Windows... pelo menos no nome.",
    "Eu nao preciso de cafe. Preciso de cinco volts bem regulados.",
    "Por que o sensor foi para terapia? Porque estava muito sensivel.",
    "O resistor entrou na conversa so para oferecer resistencia.",
    "O capacitor disse: relaxa, eu seguro a carga.",
    "Eu ia contar uma piada de UDP, mas nao sei se voce receberia.",
    "Eu ia contar uma piada de TCP, mas primeiro preciso confirmar que voce esta ouvindo.",
    "Professor de eletronica nunca perde a paciencia; ele so aumenta a resistencia.",
    "Minha memoria e boa. So nao pergunta onde eu deixei o ultimo byte.",
    "Se a prova estiver dificil, olha pelo lado bom: pelo menos eu nao posso fazer por voce.",
    "Robo tambem tem sentimentos. Principalmente quando ligam 5 volts no pino errado.",
]

piadas_recentes_contexto = deque(maxlen=10)


def selecionar_piadas_para_contexto(quantidade: int = 3):

    disponiveis = [
        piada
        for piada in BANCO_PIADAS_TIOZAO
        if piada not in piadas_recentes_contexto
    ]

    if len(disponiveis) < quantidade:
        piadas_recentes_contexto.clear()
        disponiveis = list(BANCO_PIADAS_TIOZAO)

    quantidade = min(
        quantidade,
        len(disponiveis)
    )

    escolhidas = random.sample(
        disponiveis,
        quantidade
    )

    for piada in escolhidas:
        piadas_recentes_contexto.append(
            piada
        )

    return escolhidas




# ============================================================
# NORMALIZACAO DA FALA GERADA PELO QWEN
# ============================================================

def corrigir_fala_qwen(texto: str) -> str:
    """
    Corrige apenas deslizes muito especificos e seguros.
    Nao tentamos 'reescrever' o texto inteiro do modelo.
    """

    correcoes = (
        (r"\bsocinho\b", "soquinho"),
        (r"\bRobertao\b", "Robertão"),
    )

    corrigido = texto

    for padrao, substituto in correcoes:
        corrigido = re.sub(
            padrao,
            substituto,
            corrigido,
            flags=re.IGNORECASE
        )

    return corrigido


def preparar_texto_para_tts(texto: str) -> str:
    """
    Mantem o texto normal para memoria/log, mas ajuda o Piper
    em nomes cuja tonicidade nao fica clara pela ortografia.
    """

    texto_tts = texto

    # Nodari deve soar No-DA-ri, e nao No-da-RI.
    texto_tts = re.sub(
        r"\bNodari\b",
        "Nodári",
        texto_tts,
        flags=re.IGNORECASE
    )

    return texto_tts


# ============================================================
# CONHECIMENTO LOCAL - PESSOAS DO PROJETO E DA ESCOLA
# ============================================================

PESSOAS_ESCOLA = [
    {
        "nomes": ["nodari", "nodz", "engenheiro nodari"],
        "texto": (
            "Nodari: lider do grupo que desenvolveu o Robertao. "
            "Instruiu e organizou as tarefas. Apelidos: Nodz e Engenheiro Nodari. "
            "Com ele, Robertao pode ser especialmente zoeiro e provocador, "
            "desde que continue claramente em clima de brincadeira."
        )
    },
    {
        "nomes": ["ryan"],
        "texto": (
            "Ryan: integrante do grupo, formado em DS e especialista em solda eletronica."
        )
    },
    {
        "nomes": ["vitor"],
        "texto": (
            "Vitor: integrante do grupo, gente boa e muito competente. "
            "Trabalha na montagem fisica do robo."
        )
    },
    {
        "nomes": ["andrey", "lima", "limamei", "petista"],
        "texto": (
            "Andrey: trabalha na montagem fisica do robo. "
            "Apelidos internos: Lima, Limamei e Petista. "
            "O termo Petista e apenas um apelido interno informado pelo grupo; "
            "nao presuma posicao politica real a partir dele."
        )
    },
    {
        "nomes": ["peron"],
        "texto": (
            "Peron: trabalha na programacao dos movimentos do robo. "
            "Toca violao, e alegre e imperativo."
        )
    },
    {
        "nomes": ["henrique romao", "romao"],
        "texto": (
            "Henrique Romao: participante do grupo. Ajuda em tudo que pode "
            "e gosta de jogos online."
        )
    },
    {
        "nomes": ["kaio"],
        "texto": (
            "Kaio: trabalhou na simulacao virtual do robo. "
            "Tambem participa do grupo de competidores que monta quadros eletricos "
            "com CLPs do SENAI."
        )
    },
    {
        "nomes": ["kayke", "soldador de cabecote", "pescoco", "pescocudo", "mamenquissauro"],
        "texto": (
            "Kayke: montou o esquema eletrico do robo e gosta de estudar bastante "
            "varios conteudos do professor Assad. Apelidos: Soldador de cabecote, "
            "Pescoco, Pescocudo e Mamenquissauro."
        )
    },
    {
        "nomes": ["rubem", "rubens", "chefinho"],
        "texto": (
            "Professor Rubem: professor de Projetos/TCC. Gente boa, aceita brincadeira, "
            "orienta, auxilia e instrui a sala. Apelidos: Chefinho e Rubens."
        )
    },
    {
        "nomes": ["professor henrique", "henrique professor"],
        "texto": (
            "Professor Henrique: professor de Projetos/TCC, brincalhao e zoeiro. "
            "Gosta de entrar nas brincadeiras."
        )
    },
    {
        "nomes": ["dona lara", "lara"],
        "texto": (
            "Dona Lara: coordenadora/AQV. Gente boa e amigavel, "
            "mas firme/brava quando precisa."
        )
    },
    {
        "nomes": ["dona lucelia", "lucelia"],
        "texto": (
            "Dona Lucelia: coordenadora/AQV, muito amigavel e gente boa."
        )
    },
    {
        "nomes": ["osvaldo luiz padovan", "padovan", "diretor", "patrao"],
        "texto": (
            "Osvaldo Luiz Padovan: diretor da escola. Deve receber maximo respeito. "
            "Apelidos amigaveis permitidos: Patrao, Chefe e Diretor."
        )
    },
]

GRUPO_DESENVOLVIMENTO = (
    "Grupo de desenvolvimento conhecido pelo Robertao nesta fase: "
    "Nodari, Ryan, Vitor, Andrey, Peron, Henrique Romao, Kaio e Kayke."
)


def normalizar_contexto(texto: str) -> str:
    texto = texto.lower()
    texto = re.sub(r"[^a-z0-9à-ÿ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def texto_indica_mudanca_de_assunto(texto: str) -> bool:

    normalizado = normalizar_contexto(texto)

    gatilhos = (
        "mudando de assunto",
        "muda de assunto",
        "vamos mudar de assunto",
        "outro assunto",
        "falando de outra coisa",
        "falando em outra coisa",
        "agora outra coisa",
        "outra pergunta",
        "agora sobre",
        "vamos falar de",
        "esquece isso",
        "esqueca isso",
        "deixa isso pra la",
        "deixa isso para la",
        "novo assunto",
    )

    return any(
        gatilho in normalizado
        for gatilho in gatilhos
    )


def limpar_memoria_automatica(motivo: str):

    global ultima_interacao_memoria, trocas_memoria_atual
    global memoria_ultimo_reset_motivo, memoria_numero_sessao
    global ultima_interacao_visual_timestamp

    historico_conversa.clear()
    gestos_recentes.clear()
    ultima_interacao_visual_timestamp = 0.0
    ultima_interacao_memoria = 0.0
    trocas_memoria_atual = 0
    memoria_ultimo_reset_motivo = motivo
    memoria_numero_sessao += 1
    _print_original(f"[MEMORIA] Nova sessao #{memoria_numero_sessao}: {motivo}", flush=True)


def contexto_pessoas_relevantes(texto_atual: str) -> str:

    # Considera a fala atual + falas recentes para manter a identidade
    # de uma pessoa ao longo de uma conversa curta.
    textos = [texto_atual]

    for item in historico_conversa:
        if item.get("role") == "user":
            textos.append(
                str(item.get("content", ""))
            )

    normalizado = normalizar_contexto(
        " ".join(textos)
    )

    perfis = []

    for pessoa in PESSOAS_ESCOLA:

        if any(
            normalizar_contexto(nome) in normalizado
            for nome in pessoa["nomes"]
        ):
            perfis.append(
                pessoa["texto"]
            )

    # Perguntas sobre quem criou/desenvolveu o robo recebem o grupo todo.
    gatilhos_grupo = (
        "quem te fez",
        "quem fez voce",
        "quem fez você",
        "quem te criou",
        "quem criou voce",
        "quem criou você",
        "seu grupo",
        "sua equipe",
        "grupo do robo",
        "grupo do robô",
        "quem desenvolveu",
    )

    if any(
        normalizar_contexto(g) in normalizado
        for g in gatilhos_grupo
    ):
        perfis.insert(
            0,
            GRUPO_DESENVOLVIMENTO
        )

    # Perguntas por cargos recebem o perfil correspondente mesmo sem nome.
    if "coorden" in normalizado or "aqv" in normalizado:
        for pessoa in PESSOAS_ESCOLA:
            if (
                "Dona Lara:" in pessoa["texto"]
                or "Dona Lucelia:" in pessoa["texto"]
            ):
                if pessoa["texto"] not in perfis:
                    perfis.append(pessoa["texto"])

    if "diretor" in normalizado or "direcao" in normalizado:
        for pessoa in PESSOAS_ESCOLA:
            if "Osvaldo Luiz Padovan:" in pessoa["texto"]:
                if pessoa["texto"] not in perfis:
                    perfis.append(pessoa["texto"])

    if "professor" in normalizado or "tcc" in normalizado or "projetos" in normalizado:
        for pessoa in PESSOAS_ESCOLA:
            if (
                "Professor Rubem:" in pessoa["texto"]
                or "Professor Henrique:" in pessoa["texto"]
            ):
                if pessoa["texto"] not in perfis:
                    perfis.append(pessoa["texto"])

    if not perfis:
        return ""

    return (
        "\n\nPESSOAS RELEVANTES NESTA CONVERSA:\n- "
        + "\n- ".join(perfis)
        + "\nUse somente esses fatos; nao invente biografias adicionais."
    )


def contexto_gestos_recentes() -> str:

    if not gestos_recentes:
        return (
            "\n\nGESTOS RECENTES: nenhum ainda. "
            "Escolha o gesto mais natural para esta resposta."
        )

    return (
        "\n\nGESTOS RECENTES (do mais antigo ao mais novo): "
        + ", ".join(gestos_recentes)
        + ". Evite repetir principalmente o ultimo gesto. "
          "Se nenhum movimento novo fizer sentido, use neutro."
    )


def escolher_gesto_alternativo(
    gesto_original: str,
    expressao: str,
    fala: str,
    texto_usuario: str = ""
) -> str:
    """Nunca forca gesto novo para variar. Coloca intervalo entre gestos.

    A IA decide a oportunidade; o Python impede sequencia constante.
    Pedido explicito de gesto e excecao ao intervalo.
    """
    if gesto_original == "neutro":
        return "neutro"

    pedido = normalizar_intencao_visual(texto_usuario)
    comandos_explicitos = (
        "faz um gesto", "faca um gesto", "manda um joinha", "faz joinha",
        "faz um joinha", "acena pra", "acene pra", "da um tchau",
        "bata aqui", "high five", "faz um soquinho", "manda um soquinho",
        "faz hang loose", "faz hangloose", "mostra o gesto",
    )
    if any(gatilho in pedido for gatilho in comandos_explicitos):
        return gesto_original

    # Uma resposta com gesto e seguida por pelo menos duas sem gesto.
    # Isso evita uma coreografia continua quando o Qwen insiste em movimentos.
    if any(g != "neutro" for g in list(gestos_recentes)[-2:]):
        _print_original(f"[GESTO] {gesto_original} suprimido: intervalo natural", flush=True)
        return "neutro"

    return gesto_original


def texto_indica_encerramento(texto: str) -> bool:
    """Despedidas objetivas; perguntas sobre despedida nao encerram sessao."""
    t = normalizar_intencao_visual(texto)
    despedidas = (
        "tchau", "ate mais", "ate logo", "ate amanha", "falou",
        "fui", "vou indo", "vou nessa", "ate depois", "ate a proxima",
        "encerrar a conversa", "vamos encerrar por hoje", "por hoje e so",
        "preciso ir embora", "ate breve",
    )
    if len(t.split()) > 16:
        return False
    return any(t == d or t.startswith(d + " ") or t.endswith(" " + d)
               for d in despedidas)


def preparar_mensagens_com_memoria(texto_atual: str, mensagem_atual: dict):

    global ultima_interacao_memoria, sessao_eh_nova_nesta_fala

    agora = time.time()

    if (
        ultima_interacao_memoria > 0
        and agora - ultima_interacao_memoria > TEMPO_RESET_MEMORIA_SEGUNDOS
    ):
        limpar_memoria_automatica(
            "inatividade"
        )

    if (
        historico_conversa
        and texto_indica_mudanca_de_assunto(texto_atual)
    ):
        limpar_memoria_automatica(
            "mudanca de assunto indicada pela pessoa"
        )

    sessao_eh_nova_nesta_fala = not bool(historico_conversa)

    if sessao_eh_nova_nesta_fala:
        estado_dialogo = (
            "\n\nESTADO DESTA INTERACAO: INICIO DE NOVA CONVERSA. "
            "Pode cumprimentar brevemente se a fala atual justificar; "
            "responda direto a perguntas objetivas."
        )
    else:
        estado_dialogo = (
            "\n\nESTADO DESTA INTERACAO: CONTINUACAO DE CONVERSA. "
            "Nao cumprimente de novo e nao repita apelidos como abertura. "
            "Entre direto na resposta, preservando o contexto relevante."
        )

    piadas_contexto = selecionar_piadas_para_contexto(
        quantidade=3
    )

    repertorio_opcional = (
        "\n\nREPERTORIO OPCIONAL DE HUMOR DESTA INTERACAO:\n- "
        + "\n- ".join(piadas_contexto)
        + "\nUse no maximo uma se encaixar naturalmente. "
          "Nao e obrigatorio usar nenhuma e voce pode criar humor novo."
    )

    pessoas_contexto = contexto_pessoas_relevantes(
        texto_atual
    )

    gestos_contexto = contexto_gestos_recentes()

    mensagens = [
        {
            "role": "system",
            "content": (
                SYSTEM_PROMPT_VOZ
                + repertorio_opcional
                + pessoas_contexto
                + gestos_contexto
                + estado_dialogo
            )
        }
    ]

    mensagens.extend(
        list(historico_conversa)
    )

    mensagens.append(
        mensagem_atual
    )

    return mensagens


def registrar_na_memoria(
    texto_usuario: str,
    fala_robo: str,
    gesto_robo: str
):

    global ultima_interacao_memoria
    global trocas_memoria_atual

    # O deque descarta somente a TROCA mais antiga automaticamente.
    # Assim, a 11a fala nao vira um inicio de conversa artificial.
    historico_conversa.append({
        "role": "user",
        "content": texto_usuario
    })

    historico_conversa.append({
        "role": "assistant",
        "content": fala_robo
    })

    gestos_recentes.append(
        gesto_robo
    )

    trocas_memoria_atual = min(trocas_memoria_atual + 1, HISTORICO_MAX_TROCAS)
    ultima_interacao_memoria = time.time()

    print(
        "Memoria:",
        trocas_memoria_atual,
        "/",
        HISTORICO_MAX_TROCAS,
        "trocas |",
        len(historico_conversa),
        "mensagens"
    )


def normalizar_intencao_visual(texto: str) -> str:

    texto = texto.lower().strip()

    # Remove acentos para termos uma unica lista de regras:
    # "vê" -> "ve", "mão" -> "mao", "está" -> "esta".
    texto = unicodedata.normalize(
        "NFD",
        texto
    )

    texto = "".join(
        caractere
        for caractere in texto
        if unicodedata.category(
            caractere
        )
        != "Mn"
    )

    texto = re.sub(
        r"[^a-z0-9 ]+",
        " ",
        texto
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def decidir_uso_visao(
    texto: str
):

    """
    Retorna:
        (usar_visao: bool, motivo: str)

    O roteador e propositalmente mais abrangente que o anterior.
    Se a pessoa perguntar sobre o que o Robertao esta vendo,
    sobre algo "aqui/isso/esse", roupa, cor, objeto ou pessoas
    presentes, a imagem acompanha o texto para o Qwen.

    Tambem preserva contexto em follow-ups curtos depois de uma
    pergunta visual.
    """

    global ultima_interacao_visual_timestamp

    t = normalizar_intencao_visual(
        texto
    )

    if not t:
        return (
            False,
            "texto_vazio"
        )

    # ------------------------------------------------------
    # 1) GATILHOS VISUAIS FORTES
    # ------------------------------------------------------

    gatilhos_fortes = (
        "o que voce ve",
        "o que vc ve",
        "o que esta vendo",
        "o que voce esta vendo",
        "o que consegue ver",
        "o que enxerga",
        "o que voce enxerga",
        "consegue me ver",
        "voce me ve",
        "ta me vendo",
        "esta me vendo",
        "olha pra mim",
        "olhe pra mim",
        "olha para mim",
        "olhe para mim",
        "olha isso",
        "olhe isso",
        "ve isso",
        "veja isso",
        "descreva a imagem",
        "descreve a imagem",
        "descreva o que ve",
        "descreve o que ve",
        "na sua frente",
        "a sua frente",
        "quem esta na sua frente",
        "quem ta na sua frente",
        "quantas pessoas",
        "quantas pessoas tem",
        "quem esta aqui",
        "quem ta aqui",
        "quem esta comigo",
        "quem ta comigo",
        "o que tem aqui",
        "o que tem ai",
        "o que tem na imagem",
        "o que aparece na imagem",
        "o que aparece ai",
        "o que aparece aqui",
        "estou segurando",
        "to segurando",
        "na minha mao",
        "na mao",
        "minha roupa",
        "minha camiseta",
        "minha camisa",
        "minha blusa",
        "minha calca",
        "meu tenis",
        "estou vestindo",
        "to vestindo",
        "que objeto e esse",
        "qual objeto e esse",
        "que objeto e este",
        "o que e isso",
        "o que e esse",
        "o que e essa",
        "o que e aquilo",
        "que coisa e essa",
        "que coisa e isso",
        "que cor e isso",
        "qual a cor disso",
        "qual a cor desse",
        "qual a cor dessa",
        "que cor e minha",
        "qual a cor da minha",
        "camera",
        "imagem que voce",
        "foto que voce"
    )

    for gatilho in gatilhos_fortes:

        if gatilho in t:
            return (
                True,
                "gatilho_visual:" + gatilho
            )

    # ------------------------------------------------------
    # 2) COMBINACOES CONTEXTUAIS
    # ------------------------------------------------------

    demonstrativos = (
        "isso",
        "esse",
        "essa",
        "este",
        "esta",
        "aquilo",
        "aquele",
        "aquela",
        "aqui",
        "ai",
        "agora"
    )

    termos_visuais = (
        "cor",
        "objeto",
        "roupa",
        "camiseta",
        "camisa",
        "blusa",
        "calca",
        "tenis",
        "mao",
        "segurando",
        "apontando",
        "pessoa",
        "pessoas",
        "rosto",
        "cara",
        "frente"
    )

    tem_demonstrativo = any(
        palavra in t.split()
        for palavra in demonstrativos
    )

    tem_termo_visual = any(
        termo in t
        for termo in termos_visuais
    )

    if (
        tem_demonstrativo
        and tem_termo_visual
    ):
        return (
            True,
            "demonstrativo+termo_visual"
        )

    # "Como eu estou?", "como estou vestido?", etc.
    if (
        (
            "como eu estou" in t
            or "como estou" in t
            or "como eu to" in t
            or "como to" in t
        )
        and
        any(
            termo in t
            for termo in (
                "vestido",
                "vestida",
                "parecendo",
                "aparencia"
            )
        )
    ):
        return (
            True,
            "aparencia_atual"
        )

    # ------------------------------------------------------
    # 3) FOLLOW-UP VISUAL
    # ------------------------------------------------------

    idade_contexto_visual = (
        time.time()
        -
        ultima_interacao_visual_timestamp
    )

    if (
        ultima_interacao_visual_timestamp > 0
        and
        idade_contexto_visual
        <= JANELA_FOLLOWUP_VISUAL_SEGUNDOS
    ):

        palavras = t.split()

        followups_visuais = (
            "e a cor",
            "e agora",
            "e esse",
            "e essa",
            "e isso",
            "e aquilo",
            "e ele",
            "e ela",
            "qual deles",
            "qual delas",
            "onde",
            "e aqui",
            "e ai"
        )

        if (
            any(
                gatilho in t
                for gatilho in followups_visuais
            )
            or (
                len(palavras) <= 8
                and
                any(
                    palavra in palavras
                    for palavra in demonstrativos
                )
            )
        ):
            return (
                True,
                "followup_visual"
            )

    return (
        False,
        "sem_intencao_visual"
    )


def remover_saudacao_repetida(fala: str, conversa_em_andamento: bool) -> str:
    """Suprime SOMENTE prefixos claros de saudacao em turno de continuacao.

    Nao altera uma fala que contenha apenas a saudacao; preserva se nao
    houver conteudo apos o prefixo. Prompt segue sendo a regra principal.
    """
    if not conversa_em_andamento:
        return fala
    # Prefixos usados repetidamente pelo modelo em testes reais.
    padroes = (
        r"^(?:ola|olá|oi|opa|e aí|e ai|fala aí|fala ai|salve|bom dia|boa tarde|boa noite)"
        r"(?:[,!\s]+(?:meu|minha|seu|sua)\s+[\wÀ-ÿ]+)?[,!\.\s:-]+",
        r"^fala[,!\s]+(?:meu|minha|seu|sua)\s+[\wÀ-ÿ]+[,!\.\s:-]+",
    )
    retorno = fala.strip()
    for p in padroes:
        m = re.match(p, retorno, flags=re.IGNORECASE)
        if m and retorno[m.end():].strip():
            sem_saudacao = retorno[m.end():].lstrip()
            _print_original("[CONVERSA] Saudacao repetida retirada do inicio", flush=True)
            return sem_saudacao[0].upper() + sem_saudacao[1:]
    return retorno


async def processar_qwen_por_voz(texto):

    global ultimo_comando
    global qwen_processando
    global ultimo_tracking
    global ultima_interacao_visual_timestamp

    if qwen_processando:
        print()
        print("==============================")
        print("QWEN OCUPADO")
        print("==============================")
        print("Nova fala ignorada enquanto o Qwen termina a anterior.")
        return

    usar_visao, _ = decidir_uso_visao(texto)

    caminhos_imagens = []
    nomes_imagens = []
    qwen_processando = True

    try:

        # Uma foto recente de cada olho. Nao esperamos duas imagens
        # simultaneas: se um olho cair, o Qwen continua com o outro.
        snapshots = obter_imagens_atuais_qwen()
        tem_imagem = bool(snapshots)
        if tem_imagem and not QWEN_USAR_IMAGENS_SEMPRE and not usar_visao:
            snapshots = []
            tem_imagem = False

        nomes_imagens = []
        caminhos_imagens = []
        for lado, jpeg in snapshots:
            # Reduzir em RAM para poupar tokens visuais/VRAM.
            buf = np.frombuffer(jpeg, dtype=np.uint8)
            quadro = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            quadro = orientar_quadro_camera(lado, quadro)
            if quadro is None:
                continue
            h, w = quadro.shape[:2]
            if w > QWEN_LARGURA_IMAGEM:
                w2 = QWEN_LARGURA_IMAGEM
                h2 = max(1, round(h * w2 / w))
                quadro = cv2.resize(quadro, (w2, h2), interpolation=cv2.INTER_AREA)
            ok, jpg = cv2.imencode('.jpg', quadro, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                continue
            with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as arquivo:
                arquivo.write(jpg.tobytes())
                caminhos_imagens.append(arquivo.name)
                nomes_imagens.append(lado)

        mensagem_usuario = {
            "role": "user",
            "content": (
                f"FALA ATUAL DA PESSOA: {texto}\n\n"
                "PRIORIDADE: responda diretamente a FALA. "
                "As fotos recentes sao seus OLHOS: analise silenciosamente "
                "a cena como contexto, mas NAO comente o que ve sem pedido. "
                "Se pedir para olhar/ver/identificar, use as imagens. "
                "As fotos sao VISTAS DIFERENTES captadas na mesma cabeca; "
                "ha sobreposicao e a MESMA pessoa pode aparecer nas duas. "
                "Nao conte uma pessoa duas vezes. "
                "As imagens nao sao um panorama geometricamente alinhado. "
                f"Ordem das imagens anexadas: {', '.join(nomes_imagens) if nomes_imagens else 'nenhuma'}. "
                "Nao invente detalhes nao visiveis. "
                "Se a fala solicitar visao e nao houver fotos anexadas, "
                "explique que seus olhos nao receberam uma imagem recente."
            )
        }
        if caminhos_imagens:
            mensagem_usuario["images"] = caminhos_imagens
            ultima_interacao_visual_timestamp = time.time()

        mensagens = preparar_mensagens_com_memoria(
            texto,
            mensagem_usuario
        )

        print(f"[QWEN] {len(caminhos_imagens)} imagem(ns): "
              f"{', '.join(nomes_imagens) if nomes_imagens else 'sem camera'}")
        if usar_visao and not caminhos_imagens:
            _print_original("[ALERTA VISAO] Pedido visual sem JPEG recente; "
                            "conferir /rede_status", flush=True)

        inicio_qwen = time.perf_counter()

        resposta = await asyncio.to_thread(
            chat,
            model=MODEL_NAME,
            messages=mensagens,
            think=False,
            format=RespostaVozRobo.model_json_schema(),
            options={
                "temperature": 0.55,

                # IMPORTANTE:
                # num_ctx inclui PROMPT + RESPOSTA.
                # Com 2048, um prompt de ~2020 tokens deixava
                # somente ~28 tokens para o JSON e ele era cortado.
                "num_predict": 220,
                "num_ctx": 8192
            },
            stream=False
        )

        print()
        print("==============================")
        print("DESEMPENHO OLLAMA")
        print("==============================")

        try:
            print(
                "Total:",
                round(resposta.total_duration / 1_000_000_000, 2),
                "s"
            )
            print(
                "Carregamento:",
                round(resposta.load_duration / 1_000_000_000, 2),
                "s"
            )
            print(
                "Leitura do prompt:",
                round(resposta.prompt_eval_duration / 1_000_000_000, 2),
                "s"
            )
            print("Tokens do prompt:", resposta.prompt_eval_count)
            print(
                "Geracao:",
                round(resposta.eval_duration / 1_000_000_000, 2),
                "s"
            )
            print("Tokens gerados:", resposta.eval_count)

            if resposta.eval_duration > 0:
                tokens_por_segundo = (
                    resposta.eval_count
                    / (resposta.eval_duration / 1_000_000_000)
                )
                print(
                    "Velocidade:",
                    round(tokens_por_segundo, 2),
                    "tokens/s"
                )

            # Em versoes atuais do Ollama este campo costuma indicar
            # "stop" quando terminou normalmente ou "length" quando
            # bateu em algum limite.
            try:
                print(
                    "Motivo de encerramento:",
                    resposta.done_reason
                )
            except Exception:
                pass

        except Exception as erro_metricas:
            print("Nao foi possivel obter metricas:", erro_metricas)

        tempo_qwen = (time.perf_counter() - inicio_qwen) * 1000

        print(f"Qwen terminou em {tempo_qwen / 1000:.2f} s")
        print("Resposta Qwen:")
        print(resposta.message.content)

        try:
            resposta_robo = RespostaVozRobo.model_validate_json(
                resposta.message.content
            )

        except Exception as erro_json:

            print()
            print("==============================")
            print("JSON DO QWEN INVALIDO")
            print("==============================")
            print(erro_json)
            print(
                "Tentando novamente uma vez com resposta mais curta..."
            )

            # Nao joga fora a pergunta original.
            # Apenas acrescenta uma instrucao curta pedindo para o modelo
            # refazer a resposta inteira em JSON valido.
            mensagens_retry = list(mensagens)

            mensagens_retry.append({
                "role": "assistant",
                "content": resposta.message.content
            })

            mensagens_retry.append({
                "role": "user",
                "content": (
                    "Sua resposta anterior ficou incompleta ou com JSON invalido. "
                    "Refaca a resposta inteira. "
                    "Use no maximo 35 palavras no campo fala. "
                    "Retorne SOMENTE JSON completo e valido com os campos "
                    "fala, expressao, gesto e estado_conversa."
                )
            })

            inicio_retry = time.perf_counter()

            resposta_retry = await asyncio.to_thread(
                chat,
                model=MODEL_NAME,
                messages=mensagens_retry,
                think=False,
                format=RespostaVozRobo.model_json_schema(),
                options={
                    # Retry um pouco mais conservador para priorizar
                    # estrutura correta.
                    "temperature": 0.35,
                    "num_predict": 180,
                    "num_ctx": 8192
                },
                stream=False
            )

            tempo_retry = (
                time.perf_counter()
                - inicio_retry
            )

            print()
            print("==============================")
            print("RETRY DO QWEN")
            print("==============================")
            print(
                "Tempo:",
                round(tempo_retry, 2),
                "s"
            )

            try:
                print(
                    "Motivo de encerramento:",
                    resposta_retry.done_reason
                )
            except Exception:
                pass

            print(
                "Resposta retry:"
            )
            print(
                resposta_retry.message.content
            )

            resposta_robo = RespostaVozRobo.model_validate_json(
                resposta_retry.message.content
            )

        resposta_robo.fala = corrigir_fala_qwen(
            resposta_robo.fala
        )
        resposta_robo.fala = remover_saudacao_repetida(
            resposta_robo.fala,
            conversa_em_andamento=not sessao_eh_nova_nesta_fala
        )

        # ==================================================
        # VARIEDADE DE GESTOS
        # ==================================================
        # O prompt recebe os gestos recentes e, se ainda assim o Qwen
        # insistir no mesmo movimento, fazemos uma variacao coerente.
        resposta_robo.gesto = escolher_gesto_alternativo(
            resposta_robo.gesto,
            resposta_robo.expressao,
            resposta_robo.fala,
            texto_usuario=texto
        )

        fala_normalizada = resposta_robo.fala.strip().lower()

        tokens_comportamento = {
            "neutra", "neutro", "feliz", "triste", "surpreso",
            "assustado", "medo", "joinha", "dar_de_ombros",
            "cocar_cabeca", "decepcao", "pensar", "high_five",
            "soquinho", "fight", "paz", "hangoloose", "dedo_medio",
            "negacao", "confuso", "frustrado"
        }

        if fala_normalizada in tokens_comportamento:
            raise ValueError(
                "Qwen colocou um token de comportamento no campo fala: "
                + resposta_robo.fala
            )

        # Se houve assunto novo implicito, a IA indica isso na MESMA resposta.
        # A nova memoria ja comeca com a fala atual e nao carrega o assunto anterior.
        # A classificacao e conservadora; nao e identificacao de falantes.
        if resposta_robo.estado_conversa == "novo_assunto" and historico_conversa:
            limpar_memoria_automatica("novo assunto percebido pelo Qwen")

        # Memoria armazena texto, nao caminhos dos JPEGs ou imagem bruta.
        registrar_na_memoria(
            texto,
            resposta_robo.fala,
            resposta_robo.gesto
        )

        # Despedida fecha a sessao imediatamente apos gerar a resposta.
        # Isso evita um novo cumprimento se alguem voltar depois.
        if (resposta_robo.estado_conversa == "encerrar"
                or texto_indica_encerramento(texto)):
            limpar_memoria_automatica("conversa encerrada/despedida")

        texto_tts = preparar_texto_para_tts(
            resposta_robo.fala
        )

        if texto_tts != resposta_robo.fala:
            print(
                "Texto ajustado apenas para TTS:",
                texto_tts
            )

        await gerar_e_publicar_tts(
            texto_tts
        )

        ultimo_comando = {
            "fala": resposta_robo.fala,
            "expressao": resposta_robo.expressao,
            "cabeca": "frente",  # tracking continua independente
            "gesto": resposta_robo.gesto,
            "novo_comando": True
        }

        enviar_comando_udp(
            resposta_robo.expressao,
            resposta_robo.gesto
        )

        print()
        print("==============================")
        print("COMANDO SALVO PARA ESP32")
        print("==============================")
        print(
            f"[QWEN] {resposta_robo.fala} "
            f"| expressao={resposta_robo.expressao} "
            f"| gesto={resposta_robo.gesto} "
            f"| estado_conversa={resposta_robo.estado_conversa}"
        )

    except Exception as erro:

        print()
        print("==============================")
        print("ERRO NO QWEN POR VOZ")
        print("==============================")
        print(erro)

    finally:

        qwen_processando = False

        for caminho in caminhos_imagens:
            try:
                os.remove(caminho)
            except OSError:
                pass


# ============================================================
# MEMORIA - DEBUG / RESET
# ============================================================

@app.get("/memoria_status")
def memoria_status():
    return {
        "trocas": trocas_memoria_atual,
        "max_trocas": HISTORICO_MAX_TROCAS,
        "mensagens": len(historico_conversa),
        "timeout_segundos": TEMPO_RESET_MEMORIA_SEGUNDOS,
        "ultima_interacao_ha_s": round(time.time() - ultima_interacao_memoria, 1) if ultima_interacao_memoria else None,
        "sessao": memoria_numero_sessao,
        "ultimo_reset_motivo": memoria_ultimo_reset_motivo,
        "gestos_recentes": list(gestos_recentes),
        "historico": list(historico_conversa)
    }


@app.post("/limpar_memoria")
def limpar_memoria():

    limpar_memoria_automatica(
        "reset manual"
    )

    gestos_recentes.clear()

    return {
        "ok": True,
        "trocas": 0,
        "mensagens": 0
    }


# ============================================================
# ROTA DE TESTE
# ============================================================

@app.get("/")
def inicio():
    return {
        "status": "online",
        "servidor": "Robo Humanoide",
        "modelo": MODEL_NAME
    }


# ============================================================
# ROTA PRINCIPAL
# ============================================================

@app.post("/ask", response_model=RespostaRobo)
def perguntar(pergunta: Pergunta):

    inicio_tempo = time.perf_counter()

    print("\n================================")
    print("NOVA PERGUNTA")
    print("================================")
    print("Texto:", pergunta.texto)

    try:

        resposta = chat(

            model=MODEL_NAME,

            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": pergunta.texto
                }
            ],

            # Não queremos thinking nessa primeira versão
            think=False,

            # Obriga o modelo a seguir nosso formato JSON
            format=RespostaRobo.model_json_schema(),

            # Deixa a resposta mais determinística
            options={
                "temperature": 0
            },

            # Não precisamos de resposta em streaming agora
            stream=False
        )

        tempo = time.perf_counter() - inicio_tempo

        print("\nResposta recebida:")
        print(resposta.message.content)

        print(f"\nTempo de resposta: {tempo:.2f} segundos")

        # Converte e valida o JSON retornado pelo Qwen
        resultado = RespostaRobo.model_validate_json(
            resposta.message.content
        )

        return resultado

    except Exception as erro:

        print("\nERRO:")
        print(erro)

        return {
            "fala": "Desculpe, ocorreu um erro no meu sistema.",
            "acao": "nenhum",
            "expressao": "neutro",
            "movimento": {
                "cabeca": "frente",
                "gesto": "nenhum"
            }
        }

@app.post("/vision", response_model=RespostaVisual)
async def analisar_imagem(
    texto: str = Form(...),
    imagem: UploadFile = File(...)
):

    inicio_tempo = time.perf_counter()

    print("\n================================")
    print("NOVA ANÁLISE VISUAL")
    print("================================")
    print("Texto:", texto)
    print("Imagem:", imagem.filename)

    caminho_temporario = None

    try:

        # Lê a imagem enviada
        conteudo = await imagem.read()

        # Cria um arquivo temporário
        sufixo = os.path.splitext(imagem.filename)[1]

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=sufixo
        ) as arquivo:

            arquivo.write(conteudo)
            caminho_temporario = arquivo.name

        print("Imagem recebida:", len(conteudo), "bytes")

        resposta = await asyncio.to_thread(
            chat,

            model=MODEL_NAME,

            messages=[
                {
                    "role": "system",
                    "content": """
Você é o sistema de visão e decisão de um robô humanoide.

Analise cuidadosamente a imagem recebida junto com a
mensagem do usuário.

Descreva brevemente o que é relevante para o robô.

Informe se existe alguma pessoa visível.

Escolha uma ação, expressão, movimento da cabeça e gesto
apropriados.

A descrição deve conter no máximo uma frase curta.
A fala deve conter no máximo 20 palavras.

Use exclusivamente os valores permitidos no formato solicitado.

Não invente objetos que não estejam visíveis.
Não escreva explicações fora do formato solicitado.
Não escreva raciocínio.
"""
                },
                {
                    "role": "user",

                    "content": texto,

                    "images": [
                        caminho_temporario
                    ]
                }
            ],

            think=False,

            format=RespostaVisual.model_json_schema(),

            options={
                "temperature": 0,
                "num_predict": 384
            },

            stream=False
        )

        tempo = time.perf_counter() - inicio_tempo

        print("\nResposta visual:")
        print(resposta.message.content)

        print(
            f"\nTempo da análise visual: "
            f"{tempo:.2f} segundos"
        )

        resultado = RespostaVisual.model_validate_json(
            resposta.message.content
        )

        return resultado

    except Exception as erro:

        print("\nERRO NA VISÃO:")
        print(erro)

        return {
            "fala": "Não consegui analisar a imagem.",
            "pessoa_detectada": False,
            "descricao": "Erro durante a análise visual.",
            "acao": "nenhum",
            "expressao": "neutro",
            "movimento": {
                "cabeca": "frente",
                "gesto": "nenhum"
            }
        }

    finally:

        # Apaga o arquivo temporário
        if (
            caminho_temporario
            and os.path.exists(caminho_temporario)
        ):
            os.remove(caminho_temporario)

@app.post("/detect", response_model=DeteccaoPessoa)
async def detectar_pessoa(
    imagem: UploadFile = File(...)
):

    inicio_tempo = time.perf_counter()

    conteudo = await imagem.read()

    caminho_temporario = None

    try:

        sufixo = os.path.splitext(imagem.filename)[1]

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=sufixo
        ) as arquivo:

            arquivo.write(conteudo)
            caminho_temporario = arquivo.name

        # Executa YOLO
        resultados = await asyncio.to_thread(
            executar_yolo,
            caminho_temporario
        )

        pessoas = []

        for resultado in resultados:

            largura_imagem = resultado.orig_shape[1]

            for caixa in resultado.boxes:

                classe_id = int(caixa.cls[0])
                nome_classe = yolo.names[classe_id]

                if nome_classe != "person":
                    continue

                confianca = float(caixa.conf[0])

                x1, y1, x2, y2 = caixa.xyxy[0].tolist()

                centro_x = (x1 + x2) / 2

                if centro_x < largura_imagem / 3:
                    posicao = "esquerda"

                elif centro_x > largura_imagem * 2 / 3:
                    posicao = "direita"

                else:
                    posicao = "centro"

                pessoas.append({
                    "confianca": confianca,
                    "posicao": posicao
                })

        tempo_ms = (
            time.perf_counter() - inicio_tempo
        ) * 1000

        # Nenhuma pessoa
        if len(pessoas) == 0:

            return {
                "pessoa_detectada": False,
                "quantidade": 0,
                "posicao": "nenhuma",
                "confianca": 0,
                "tempo_ms": round(tempo_ms, 2)
            }

        # Escolhe a pessoa com maior confiança
        principal = max(
            pessoas,
            key=lambda pessoa: pessoa["confianca"]
        )

        return {
            "pessoa_detectada": True,
            "quantidade": len(pessoas),
            "posicao": principal["posicao"],
            "confianca": round(
                principal["confianca"],
                2
            ),
            "tempo_ms": round(tempo_ms, 2)
        }

    finally:

        if (
            caminho_temporario
            and os.path.exists(caminho_temporario)
        ):
            os.remove(caminho_temporario)

@app.post("/interagir", response_model=RespostaInteracao)
async def interagir(
    texto: str = Form(...),
    imagem: UploadFile = File(...)
):

    inicio_total = time.perf_counter()
    caminho_temporario = None

    print("\n================================")
    print("NOVA INTERAÇÃO")
    print("================================")
    print("Texto:", texto)
    print("Imagem:", imagem.filename)

    try:

        # ====================================================
        # RECEBE A IMAGEM
        # ====================================================

        conteudo = await imagem.read()

        sufixo = os.path.splitext(imagem.filename)[1]

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=sufixo
        ) as arquivo:

            arquivo.write(conteudo)
            caminho_temporario = arquivo.name

        print("Imagem recebida:", len(conteudo), "bytes")


        # ====================================================
        # ETAPA 1 - YOLO
        # ====================================================

        inicio_yolo = time.perf_counter()

        resultados = await asyncio.to_thread(
            executar_yolo,
            caminho_temporario
        )

        tempo_yolo = (
            time.perf_counter() - inicio_yolo
        ) * 1000

        pessoas = []

        for resultado in resultados:

            largura_imagem = resultado.orig_shape[1]

            for caixa in resultado.boxes:

                classe_id = int(caixa.cls[0])
                nome_classe = yolo.names[classe_id]

                if nome_classe != "person":
                    continue

                confianca = float(caixa.conf[0])

                x1, y1, x2, y2 = caixa.xyxy[0].tolist()

                centro_x = (x1 + x2) / 2

                if centro_x < largura_imagem / 3:
                    posicao = "esquerda"

                elif centro_x > largura_imagem * 2 / 3:
                    posicao = "direita"

                else:
                    posicao = "centro"

                pessoas.append({
                    "confianca": confianca,
                    "posicao": posicao,
                    "centro_x": centro_x
                })

        print(
            f"YOLO terminou em "
            f"{tempo_yolo:.2f} ms"
        )


        # ====================================================
        # CASO 1 - NENHUMA PESSOA
        # ====================================================

        if len(pessoas) == 0:

            tempo_total = (
                time.perf_counter() - inicio_total
            ) * 1000

            print("Nenhuma pessoa detectada.")
            print("Qwen NÃO foi acionado.")

            return {
                "pessoa_detectada": False,
                "quantidade": 0,
                "posicao": "nenhuma",
                "confianca": 0,
                "centro_x": None,

                "fala": "",
                "acao": "nenhum",
                "expressao": "neutro",

                "movimento": {
                    "cabeca": "frente",
                    "gesto": "nenhum"
                },

                "qwen_acionado": False,
                "tempo_total_ms": round(
                    tempo_total,
                    2
                )
            }


        # ====================================================
        # ESCOLHE PESSOA PRINCIPAL
        # ====================================================

        principal = max(
            pessoas,
            key=lambda pessoa: pessoa["confianca"]
        )

        print(
            "Pessoa detectada:",
            principal["posicao"],
            "| confiança:",
            round(principal["confianca"], 2)
        )


        # ====================================================
        # CABEÇA DEFINIDA PELO YOLO
        # ====================================================

        if principal["posicao"] == "esquerda":
            cabeca_yolo = "esquerda"

        elif principal["posicao"] == "direita":
            cabeca_yolo = "direita"

        else:
            cabeca_yolo = "frente"

        print(
            "Cabeça determinada pelo YOLO:",
            cabeca_yolo
        )


        # ====================================================
        # ETAPA 2 - QWEN
        # ====================================================

        print("Acionando Qwen...")

        prompt_usuario = f"""
A pessoa disse:

"{texto}"

Contexto fornecido pelo sistema de visão:

- Pessoa detectada: sim
- Quantidade de pessoas: {len(pessoas)}
- Pessoa principal está na posição: {principal["posicao"]}
- Confiança da detecção: {principal["confianca"]:.2f}

Analise também a imagem.

Responda como o robô deve agir.

A fala deve ter no máximo 20 palavras.

Use somente os valores permitidos no formato solicitado.
"""

        inicio_qwen = time.perf_counter()

        resposta = await asyncio.to_thread(
            chat,

            model=MODEL_NAME,

            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt_usuario,
                    "images": [
                        caminho_temporario
                    ]
                }
            ],

            think=False,

            format=RespostaRobo.model_json_schema(),

            options={
                "temperature": 0,
                "num_predict": 90
            },

            stream=False
        )

        tempo_qwen = (
            time.perf_counter() - inicio_qwen
        ) * 1000

        print(
            f"Qwen terminou em "
            f"{tempo_qwen:.2f} ms"
        )

        print("\nResposta Qwen:")
        print(resposta.message.content)


        # ====================================================
        # VALIDA JSON DO QWEN
        # ====================================================

        resposta_robo = (
            RespostaRobo.model_validate_json(
                resposta.message.content
            )
        )


        # ====================================================
        # TEMPO TOTAL
        # ====================================================

        tempo_total = (
            time.perf_counter() - inicio_total
        ) * 1000


        # ====================================================
        # RESPOSTA FINAL
        # ====================================================

        return {
            "pessoa_detectada": True,

            "quantidade": len(pessoas),

            "posicao": principal["posicao"],

            "confianca": round(
                principal["confianca"],
                2
            ),

            "centro_x": round(
                principal["centro_x"],
                1
            ),

            "fala": resposta_robo.fala,

            "acao": resposta_robo.acao,

            "expressao": resposta_robo.expressao,

            "movimento": {
                "cabeca": cabeca_yolo,
                "gesto": resposta_robo.movimento.gesto
            },

            "qwen_acionado": True,

            "tempo_total_ms": round(
                tempo_total,
                2
            )
        }


    except Exception as erro:

        print("\nERRO NA INTERAÇÃO:")
        print(erro)

        tempo_total = (
            time.perf_counter() - inicio_total
        ) * 1000

        return {
            "pessoa_detectada": False,
            "quantidade": 0,
            "posicao": "nenhuma",
            "confianca": 0,
            "centro_x": None,

            "fala": "Ocorreu um erro no meu sistema.",
            "acao": "nenhum",
            "expressao": "neutro",

            "movimento": {
                "cabeca": "frente",
                "gesto": "nenhum"
            },

            "qwen_acionado": False,

            "tempo_total_ms": round(
                tempo_total,
                2
            )
        }


    finally:

        if (
            caminho_temporario
            and os.path.exists(caminho_temporario)
        ):
            os.remove(caminho_temporario)

# ============================================================
# SELECAO DE ALVO VISUAL - NAO MUDA A MATEMATICA DO SERVO
# ============================================================
class SeletorPessoas:
    """Escolhe o centro do alvo usando memoria curta entre frames.

    O YOLO continua detectando 'person' em imgsz=320. O ponto medio
    para duas pessoas evita pular entre caixas cuja confianca muda.
    """

    def __init__(self):
        self.alvo_filtrado = None
        self.ultimo_foco = None
        self.modo_anterior = "individual"
        self.frames_uma_pessoa = 0
        self.instante_troca = 0.0

    def escolher(self, pessoas, agora=None):
        if agora is None:
            agora = time.monotonic()

        quantidade = len(pessoas)
        if quantidade == 0:
            self.frames_uma_pessoa = 0
            self.alvo_filtrado = None
            self.modo_anterior = "sem_pessoa"
            return None

        # Uma pessoa: preserva a escolha original e o centro direto.
        # Dois frames de tolerancia impedem saltos causados por perdas
        # momentaneas da segunda deteccao.
        if quantidade == 1:
            self.frames_uma_pessoa += 1
            unica = pessoas[0]
            if (self.modo_anterior == "grupo"
                    and self.frames_uma_pessoa <= MULTIPESSOAS_FRAMES_PERDA
                    and self.alvo_filtrado is not None):
                return {
                    "centro_x": self.alvo_filtrado,
                    "confianca": unica["confianca"],
                    "modo_foco": "grupo (tolerancia)"
                }
            self.alvo_filtrado = unica["centro_x"]
            self.ultimo_foco = unica["centro_x"]
            self.modo_anterior = "individual"
            self.instante_troca = agora
            return {
                "centro_x": unica["centro_x"],
                "confianca": unica["confianca"],
                "modo_foco": "individual"
            }

        self.frames_uma_pessoa = 0
        ordenadas = sorted(pessoas, key=lambda p: p["centro_x"])
        modo = MULTIPESSOAS_MODO
        confianca = max(p["confianca"] for p in pessoas)

        if modo == "grupo":
            # Duas pessoas: o meio EXATO das duas deteccoes.
            # Tres ou mais: mediana, robusta a uma pessoa mais afastada.
            posicoes = [p["centro_x"] for p in ordenadas]
            meio = quantidade // 2
            if quantidade % 2:
                centro_desejado = posicoes[meio]
            else:
                centro_desejado = (posicoes[meio - 1] + posicoes[meio]) / 2.0
            modo_foco = "grupo"
        elif modo in ("alternar", "fixar"):
            if self.ultimo_foco is None:
                self.ultimo_foco = ordenadas[0]["centro_x"]
                self.instante_troca = agora
            if (modo == "alternar" and
                    agora - self.instante_troca >= MULTIPESSOAS_TEMPO_ALTERNANCIA_S):
                atual = min(
                    range(quantidade),
                    key=lambda i: abs(ordenadas[i]["centro_x"] - self.ultimo_foco)
                )
                seguinte = (atual + 1) % quantidade
                self.ultimo_foco = ordenadas[seguinte]["centro_x"]
                self.instante_troca = agora
            else:
                # 'fixar': escolhe quem mais se parece com o foco antigo.
                self.ultimo_foco = min(
                    ordenadas,
                    key=lambda p: abs(p["centro_x"] - self.ultimo_foco)
                )["centro_x"]
            centro_desejado = self.ultimo_foco
            modo_foco = modo
        else:
            raise ValueError("MULTIPESSOAS_MODO invalido: " + str(modo))

        # Filtro temporal apenas no caso multipessoas. Uma pessoa so
        # continua com a resposta direta do sistema original.
        if self.alvo_filtrado is None:
            self.alvo_filtrado = centro_desejado
        else:
            self.alvo_filtrado += MULTIPESSOAS_SUAVIZACAO * (
                centro_desejado - self.alvo_filtrado
            )
        self.modo_anterior = modo_foco
        return {
            "centro_x": self.alvo_filtrado,
            "confianca": confianca,
            "modo_foco": modo_foco
        }


seletor_pessoas = SeletorPessoas()


def obter_imagens_atuais_qwen():
    agora = time.time()
    imagens = []
    for lado in CAMERAS:
        estado = estado_cameras[lado]
        if (estado["jpeg"] is not None
                and agora - estado["timestamp"] <= CAMERA_QWEN_TTL_S):
            imagens.append((lado, bytes(estado["jpeg"])))
    return imagens


def projetar_centro_para_referencia(lado, x, largura):
    """Converte pixels locais em ângulo e depois em pixel virtual 640.
    O ganho de movimento 0.035 do servo NAO participa da conversao.
    """
    if lado in FISHEYE_RECORTE_LADOS:
        # Nao usar equacao pinhole para lente fisheye de ~200 graus.
        # A grandeza angulo abaixo e APENAS uma referencia virtual de
        # associacao, NAO um angulo optico fisico. Calibrar depois.
        posicao_normalizada = max(0.0, min(1.0, x / max(1.0, largura)))
        angulo_virtual = (posicao_normalizada - 0.5) * CAMERA_FOV_HORIZONTAL_GRAUS
        angulo_total = angulo_virtual + CAMERA_YAW_GRAUS[lado]
        pixel_virtual = (LARGURA_REFERENCIA_ANGULO * 0.5
                         + angulo_total * LARGURA_REFERENCIA_ANGULO
                         / CAMERA_FOV_HORIZONTAL_GRAUS)
        return pixel_virtual, angulo_total

    fov_rad = math.radians(CAMERA_FOV_HORIZONTAL_GRAUS)
    focal_px = (largura * 0.5) / math.tan(fov_rad * 0.5)
    angulo_local = math.degrees(math.atan((x - largura * 0.5) / focal_px))
    angulo_total = angulo_local + CAMERA_YAW_GRAUS[lado]
    pixel_virtual = (LARGURA_REFERENCIA_ANGULO * 0.5
                     + angulo_total * LARGURA_REFERENCIA_ANGULO
                     / CAMERA_FOV_HORIZONTAL_GRAUS)
    return pixel_virtual, angulo_total


def reunir_pessoas_de_duas_cameras():
    """Combina apenas deteccoes recentes e reduz duplicacoes no overlap.
    Associacao angular aproximada, NAO e triangulacao 3D.
    """
    agora = time.time()
    candidatas = []
    for lado in CAMERAS:
        estado = estado_cameras[lado]
        if agora - estado["deteccoes_timestamp"] > CAMERA_TRACK_TTL_S:
            continue
        candidatas.extend(estado["deteccoes"])

    candidatas.sort(key=lambda p: p["confianca"], reverse=True)
    unicas = []
    for p in candidatas:
        duplicada = False
        for q in unicas:
            if p["camera"] == q["camera"]:
                continue
            mesma_posicao = abs(p["angulo"] - q["angulo"]) <= DUPLICADO_TOLERANCIA_GRAUS
            mesma_altura = abs(p["y_normalizado"] - q["y_normalizado"]) <= DUPLICADO_TOLERANCIA_Y_NORMALIZADO
            razao_h = p["altura_normalizada"] / max(q["altura_normalizada"], 1e-5)
            if mesma_posicao and mesma_altura and 0.55 <= razao_h <= 1.8:
                duplicada = True
                break
        if not duplicada:
            unicas.append(p)
    return unicas


def atualizar_tracking_fundido():
    """Publica UNICO comando UDP; a central nunca recebe dois alvos.
    Protege a formula original e a zona morta de 35px.
    """
    global tracking_id, ultimo_tracking, _ultimo_tracking_enviado_monotonic
    agora = time.monotonic()
    if agora - _ultimo_tracking_enviado_monotonic < TRACKING_INTERVALO_MIN_S:
        return len(reunir_pessoas_de_duas_cameras()), "limite_taxa", "manter"
    _ultimo_tracking_enviado_monotonic = agora
    pessoas = reunir_pessoas_de_duas_cameras()
    tracking_id += 1
    if not pessoas:
        seletor_pessoas.escolher([])
        ultimo_tracking = {
            "pessoa_detectada": False, "tracking_id": tracking_id,
            "comando_cabeca": "manter", "erro_x": 0, "ajuste_graus": 0
        }
        enviar_tracking_udp()
        return 0, "sem_pessoa", "manter"

    alvo = seletor_pessoas.escolher(pessoas)
    erro = round(alvo["centro_x"] - LARGURA_REFERENCIA_ANGULO / 2, 1)
    if abs(erro) <= 35:
        comando = "manter"
    elif erro < 0:
        comando = "direita"
    else:
        comando = "esquerda"
    ultimo_tracking = {
        "pessoa_detectada": True, "tracking_id": tracking_id,
        "comando_cabeca": comando, "erro_x": erro, "ajuste_graus": 0
    }
    enviar_tracking_udp()
    return len(pessoas), alvo["modo_foco"], comando


async def trabalhador_yolo_duas_cameras():
    """Processa UMA imagem por vez. Se surgirem 10 quadros enquanto o
    YOLO esta ocupado, guarda apenas o mais novo por camera (latest wins).
    Round-robin evita que o olho rapido sufoque o olho mais lento.
    """
    proximo = 0
    while True:
        try:
            alvo = None
            for passo in range(len(CAMERAS)):
                indice = (proximo + passo) % len(CAMERAS)
                lado = CAMERAS[indice]
                estado = estado_cameras[lado]
                if estado["jpeg"] is not None and estado["versao"] != estado["processada"]:
                    alvo = (lado, indice, estado["versao"], bytes(estado["jpeg"]), estado["timestamp"])
                    break
            if alvo is None:
                await asyncio.sleep(0.012)
                continue
            lado, indice, versao, conteudo, timestamp_quadro = alvo
            proximo = (indice + 1) % len(CAMERAS)
            if time.time() - timestamp_quadro > CAMERA_TRACK_TTL_S:
                estado_cameras[lado]["processada"] = versao
                continue
            inicio_yolo = time.perf_counter()
            buf = np.frombuffer(conteudo, dtype=np.uint8)
            quadro = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            quadro = orientar_quadro_camera(lado, quadro)
            if quadro is None:
                estado_cameras[lado]["processada"] = versao
                print(f"[ERRO IMG] JPEG invalido: {lado}")
                continue

            altura, largura = quadro.shape[:2]
            x0_roi, y0_roi, x1_roi, y1_roi = roi_central_fisheye(lado, largura, altura)
            quadro_yolo = quadro[y0_roi:y1_roi, x0_roi:x1_roi]
            largura_yolo = x1_roi - x0_roi
            resultados = await asyncio.to_thread(
                executar_yolo, quadro_yolo,
                imgsz=YOLO_TRACKING_IMGSZ, classes=[0],
                conf=YOLO_TRACKING_CONF, max_det=YOLO_TRACKING_MAX_DET
            )
            tempo_ms = (time.perf_counter() - inicio_yolo) * 1000
            pessoas = []
            for resultado in resultados:
                for caixa in resultado.boxes:
                    confianca = float(caixa.conf[0])
                    x1, y1, x2, y2 = caixa.xyxy[0].tolist()
                    virtual, angulo = projetar_centro_para_referencia(
                        lado, (x1 + x2) / 2, largura_yolo)
                    # Coordenadas da imagem inteira orientada, antes do recorte.
                    y1_original = y1 + y0_roi
                    y2_original = y2 + y0_roi
                    pessoas.append({
                        "camera": lado, "confianca": confianca,
                        "centro_x": virtual, "angulo": angulo,
                        "y_normalizado": (y1_original + y2_original) / (2 * altura),
                        "altura_normalizada": (y2_original - y1_original) / altura,
                    })

            estado = estado_cameras[lado]
            # Coordenadas locais para desenhar caixas, sem alterar a fusao.
            caixas_locais = []
            for resultado in resultados:
                for caixa in resultado.boxes:
                    x1, y1, x2, y2 = caixa.xyxy[0].tolist()
                    caixas_locais.append((int(x1+x0_roi), int(y1+y0_roi),
                                          int(x2+x0_roi), int(y2+y0_roi), float(caixa.conf[0])))
            estado["caixas_yolo"] = caixas_locais
            estado["deteccoes"] = pessoas
            estado["deteccoes_timestamp"] = timestamp_quadro
            estado["processada"] = versao
            estado["largura"] = largura
            estado["altura"] = altura

            quantidade, modo, comando = atualizar_tracking_fundido()
            print(f"[IMG] {lado} | YOLO {tempo_ms:.1f}ms | "
                  f"{len(pessoas)} deteccao(oes) local(is) | "
                  f"{quantidade} pessoa(s) fundidas | {modo} | {comando}")
        except asyncio.CancelledError:
            raise
        except Exception as erro:
            print("[ERRO IMG] trabalhador YOLO:", erro)
            await asyncio.sleep(0.10)



# ============================================================
# MONITOR DE VISAO - SOMENTE LEITURA
# ============================================================
# Nao aciona uma segunda inferencia, nao altera UDP nem captura.
@app.get("/monitor/camera/{lado}")
def monitor_camera(lado: str, yolo: int = 0):
    if lado not in CAMERAS:
        return Response(status_code=404, content="Camera invalida")
    estado = estado_cameras[lado]
    jpeg = estado["jpeg"]
    if jpeg is None:
        return Response(status_code=503, content="Sem imagem")
    if not yolo:
        return Response(content=jpeg, media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})
    imagem = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    imagem = orientar_quadro_camera(lado, imagem)
    if imagem is None:
        return Response(status_code=503, content="Imagem invalida")
    # A borda azul delimita a area recortada que o YOLO realmente analisou.
    h_roi, w_roi = imagem.shape[:2]
    xa, ya, xb, yb = roi_central_fisheye(lado, w_roi, h_roi)
    if lado in FISHEYE_RECORTE_LADOS:
        cv2.rectangle(imagem, (xa, ya), (xb-1, yb-1), (255, 150, 0), 2)
        cv2.putText(imagem, "ROI YOLO 70%", (xa+5, min(h_roi-5, ya+22)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 150, 0), 2)
    # As caixas foram produzidas pelo ultimo frame processado.
    # Se o ultimo YOLO estiver muito defasado do JPEG atual,
    # nao desenhamos para nao sugerir uma deteccao falsa.
    if (time.time() - estado["deteccoes_timestamp"] <= 0.7 and
            estado["processada"] == estado["versao"]):
        for x1,y1,x2,y2,conf in list(estado["caixas_yolo"]):
            cv2.rectangle(imagem,(x1,y1),(x2,y2),(0,220,80),2)
            cv2.putText(imagem, f"person {conf:.2f}", (x1,max(20,y1-6)),
                        cv2.FONT_HERSHEY_SIMPLEX,.6,(0,220,80),2)
    ok, buffer = cv2.imencode('.jpg',imagem,[cv2.IMWRITE_JPEG_QUALITY,78])
    if not ok:
        return Response(status_code=500)
    return Response(content=buffer.tobytes(),media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.get("/monitor/recorte/{lado}")
def monitor_recorte(lado: str):
    """Previa do recorte central recebido pelo YOLO; nao executa YOLO novo."""
    if lado not in CAMERAS:
        return Response(status_code=404, content="Camera invalida")
    jpeg = estado_cameras[lado]["jpeg"]
    if jpeg is None:
        return Response(status_code=503, content="Sem imagem")
    quadro = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    quadro = orientar_quadro_camera(lado, quadro)
    if quadro is None:
        return Response(status_code=503, content="Imagem invalida")
    h, w = quadro.shape[:2]
    x0, y0, x1, y1 = roi_central_fisheye(lado, w, h)
    recorte = quadro[y0:y1, x0:x1]
    ok, buffer = cv2.imencode(".jpg", recorte, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        return Response(status_code=500, content="Falha codificando recorte")
    return Response(content=buffer.tobytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.get("/olhos/calibracao")
def calibracao_olhos(direcao: float = 0.0):
    """Simula dois alvos angulares; NENHUM comando e enviado a servo/UDP."""
    direcao_limitada = max(-1.0, min(1.0, float(direcao)))
    return {"modo": "SIMULACAO_SEM_PWM", "direcao": direcao_limitada,
            "alvos_graus": alvos_angulares_olhos(direcao_limitada),
            "observacao": "Simulacao virtual com tabela legada; nao usar para calibracao fisica. Nenhum motor e comandado."}


@app.get("/monitor/qwen/{lado}")
def monitor_qwen(lado: str):
    """Copia redimensionada nos mesmos parametros visuais usados pelo Qwen."""
    if lado not in CAMERAS:
        return Response(status_code=404,content="Camera invalida")
    jpeg = estado_cameras[lado]["jpeg"]
    if jpeg is None:
        return Response(status_code=503,content="Sem imagem")
    quadro = cv2.imdecode(np.frombuffer(jpeg,dtype=np.uint8),cv2.IMREAD_COLOR)
    quadro = orientar_quadro_camera(lado, quadro)
    if quadro is None:
        return Response(status_code=503)
    h,w=quadro.shape[:2]
    if w>QWEN_LARGURA_IMAGEM:
        w2=QWEN_LARGURA_IMAGEM
        quadro=cv2.resize(quadro,(w2,max(1,round(h*w2/w))),interpolation=cv2.INTER_AREA)
    ok,buffer=cv2.imencode('.jpg',quadro,[cv2.IMWRITE_JPEG_QUALITY,80])
    if not ok:
        return Response(status_code=500)
    return Response(content=buffer.tobytes(),media_type="image/jpeg",
                    headers={"Cache-Control":"no-store"})


@app.get("/monitor", response_class=HTMLResponse)
def monitor():
    return MONITOR_HTML


MONITOR_HTML = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Robertão · Monitor dos Olhos</title>
<style>
:root{font-family:system-ui,Segoe UI,sans-serif;color:#e8eef7;background:#101827}*{box-sizing:border-box}
body{margin:0 auto;max-width:1260px;padding:22px}h1{margin:0 0 5px;font-size:24px}
p,.muted{color:#aab9ce}.top{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.panel{background:#192437;border:1px solid #34445d;border-radius:14px;padding:14px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:15px}img{width:100%;aspect-ratio:4/3;object-fit:contain;background:#0a101b;border-radius:9px}
small{color:#aab9ce}button,select{background:#294365;border:1px solid #6885ae;border-radius:8px;padding:9px 12px;color:white}
.controls{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:16px 0}
.compare{position:relative;max-width:850px;margin:auto;aspect-ratio:4/3;overflow:hidden;background:#0a101b;border-radius:9px}
.compare img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.compare .over{mix-blend-mode:screen}input[type=range]{width:190px}#status{font-size:13px;white-space:pre-wrap}
@media(max-width:740px){.two{grid-template-columns:1fr}}
</style></head><body>
<div class="top"><div><h1>Robertão · Monitor dos Olhos</h1><p>Imagem recebida no servidor, sem criar outro stream nas câmeras.</p></div><div id="status">Conectando...</div></div>
<div class="controls"><label>Visualização <select id="modo"><option value="yolo">Visão corrigida + YOLO</option><option value="raw">JPEG original da câmera</option><option value="qwen">Imagem reduzida para Qwen</option></select></label>
<label>Atualizar <select id="intervalo"><option value="1000">1 s</option><option value="500">0,5 s</option><option value="2000">2 s</option></select></label>
<button id="pausar">Pausar</button></div>
<div class="two"><section class="panel"><h3>Olho esquerdo</h3><img id="esquerda" alt="Câmera esquerda"><small id="txt-esquerda"></small></section>
<section class="panel"><h3>Olho direito</h3><img id="direita" alt="Câmera direita"><small id="txt-direita"></small></section></div>
<h2>Comparador de sobreposição</h2><p>Sobrepõe as imagens para observar regiões repetidas. Ajuste transparência e compare pessoas ou objetos; isto <strong>não</strong> faz alinhamento geométrico nem mede automaticamente o FOV.</p>
<div class="panel"><div class="compare"><img id="base"><img id="sobre" class="over"></div><div class="controls"><label>Transparência do olho direito <input type="range" id="alpha" min="0" max="100" value="50"></label><span id="alphaLabel">50%</span></div></div>
<p><small>O modo YOLO mostra caixas somente quando a detecção corresponde ao JPEG atualmente apresentado. O modo Qwen aproxima o pré-processamento visual configurado, mas não exibe os frames históricos efetivamente enviados durante uma conversa. O monitor só é acessível a quem alcança o servidor nesta rede; evite abri-lo em rede pública.</small></p>
<script>
let ligado=true,busy=false,timer=null;const lados=['esquerda','direita'];
const $=id=>document.getElementById(id);
function atualizarAlpha(){ $('sobre').style.opacity=String(+$('alpha').value/100);$('alphaLabel').textContent=$('alpha').value+'%';}
$('alpha').addEventListener('input',atualizarAlpha);atualizarAlpha();
$('pausar').onclick=()=>{ligado=!ligado;$('pausar').textContent=ligado?'Pausar':'Retomar';};
async function quadro(lado){const tipo=$('modo').value;let url=tipo==='qwen'?'/monitor/qwen/': '/monitor/camera/';url+=lado;
if(tipo==='yolo')url+='?yolo=1';const response=await fetch(url,{cache:'no-store'});
if(!response.ok)throw Error(response.status);const blob=await response.blob();return URL.createObjectURL(blob);}
let anteriores={};async function loop(){if(!ligado||busy)return;busy=true;try{
 const data=await (await fetch('/cameras_status',{cache:'no-store'})).json();
 const urls=await Promise.all(lados.map(async lado=>{try{return await quadro(lado)}catch(e){return null}}));
 for(let i=0;i<lados.length;i++){const lado=lados[i],url=urls[i];const info=data[lado]||{};
 $('txt-'+lado).textContent=(info.conectada?'Online':'Offline')+' | idade: '+(info.idade_jpeg_s??'—')+'s | detecções: '+(info.deteccoes??'—');
 if(url){ $(lado).src=url;$(i?'sobre':'base').src=url;const antigo=anteriores[lado];anteriores[lado]=url;if(antigo)setTimeout(()=>URL.revokeObjectURL(antigo),1200);}}
 $('status').textContent='Olho E: '+(data.esquerda?.conectada?'online':'offline')+' · Olho D: '+(data.direita?.conectada?'online':'offline');
}catch(e){$('status').textContent='Monitor indisponível: '+e.message;}finally{busy=false;}}
function agenda(){clearInterval(timer);timer=setInterval(loop,Number($('intervalo').value));loop();} $('intervalo').onchange=agenda;agenda();
</script></body></html>"""


@app.get("/cameras_status")
def cameras_status():
    agora = time.time()
    return {
        lado: {
            "conectada": estado_cameras[lado]["jpeg"] is not None
                         and agora - estado_cameras[lado]["timestamp"] <= 2.0,
            "idade_jpeg_s": round(agora - estado_cameras[lado]["timestamp"], 2)
                            if estado_cameras[lado]["timestamp"] else None,
            "processada": estado_cameras[lado]["processada"],
            "recebida": estado_cameras[lado]["versao"],
            "deteccoes": len(estado_cameras[lado]["deteccoes"]),
        }
        for lado in CAMERAS
    }


@app.get("/rede_v4_config")
def rede_v4_config():
    """Estado das protecoes da migracao (sem senha de Wi-Fi)."""
    return {
        "etapa": "V4 Huawei - migracao de rede com camera esquerda",
        "pc_ip_esperado": "192.168.3.10",
        "roteador_ip_esperado": "192.168.3.100",
        "cam_esquerda_ip_esperado": "192.168.3.21",
        "audio_temporario_ip_esperado": "192.168.3.22",
        "cabeca_ip_esperado": "192.168.3.107",
        "central_udp_legada_ip": TRACKING_UDP_IP,
        "cabeca_protocolo": "HTTP porta 80; integracao futura",
        "camera_recorte_lados": list(FISHEYE_RECORTE_LADOS),
        "camera_recorte_fracao": FISHEYE_RECORTE_FRACAO,
        "camera_rotacao_graus": dict(CAMERA_ROTACAO_GRAUS),
        "tracking_udp_habilitado": FISHEYE_PUBLICAR_TRACKING_UDP,
        "comandos_udp_habilitados": V4_PUBLICAR_COMANDOS_UDP,
        "observacao": "Nao habilite motores nesta etapa.",
    }


@app.get("/rede_status")
def rede_status():
    """Mostra a origem e a idade de cada POST visto pelo processo Python."""
    agora = time.time()
    return {
        "uptime_s": round(time.monotonic() - SERVER_START_MONOTONIC, 1),
        "audio": {
            "posts_recebidos": rede_audio_posts,
            "ultimo_post_ha_s": round(agora - rede_ultimo_audio_em, 1)
                               if rede_ultimo_audio_em else None,
            "origem": rede_audio_origem,
        },
        "cameras": {
            lado: {
                "posts_recebidos": estado_cameras[lado]["versao"],
                "ultimo_post_ha_s": round(agora - estado_cameras[lado]["timestamp"], 1)
                                   if estado_cameras[lado]["timestamp"] else None,
                "origem": rede_ultima_origem_camera[lado],
            }
            for lado in CAMERAS
        },
    }


async def heartbeat_da_rede():
    """Continua dando sinal de vida mesmo quando nenhuma ESP envia dados."""
    while True:
        await asyncio.sleep(REDE_HEARTBEAT_SEGUNDOS)
        agora = time.time()
        # Reset real por tempo: mesmo que ninguem volte a conversar,
        # a sessao anterior e descartada no heartbeat (aprox. 10 s).
        # Nunca descarte contexto enquanto a resposta esta em andamento.
        if (historico_conversa and ultima_interacao_memoria
                and not qwen_processando
                and agora - ultima_interacao_memoria > TEMPO_RESET_MEMORIA_SEGUNDOS):
            limpar_memoria_automatica("inatividade - limpeza periodica")
        partes = []
        for lado in CAMERAS:
            e = estado_cameras[lado]
            idade = f"{agora - e['timestamp']:.1f}s" if e["timestamp"] else "sem JPEG"
            partes.append(f"{lado}={e['versao']} ({idade})")
        idade_audio = f"{agora - rede_ultimo_audio_em:.1f}s" if rede_ultimo_audio_em else "sem POST"
        _print_original(
            f"[REDE] uptime={time.monotonic() - SERVER_START_MONOTONIC:.0f}s "
            f"| {' | '.join(partes)} | audio={rede_audio_posts} ({idade_audio})",
            flush=True,
        )


@app.on_event("startup")
async def iniciar_heartbeat_da_rede():
    asyncio.create_task(heartbeat_da_rede())


@app.get("/health")
def health():
    """Diagnostico leve: confirma se o processo e o event loop respondem."""
    agora = time.time()
    cameras = {}
    for lado, estado in estado_cameras.items():
        idade = (agora - estado["timestamp"]) if estado["timestamp"] else None
        cameras[lado] = {
            "recebida": estado["versao"],
            "processada": estado["processada"],
            "idade_jpeg_s": round(idade, 2) if idade is not None else None,
            "conectada": idade is not None and idade <= 2.0,
        }
    return {
        "status": "ok",
        "uptime_s": round(time.monotonic() - SERVER_START_MONOTONIC, 1),
        "yolo_worker_running": tarefa_yolo_duas_cameras is not None and not tarefa_yolo_duas_cameras.done(),
        "audio_pc_worker_running": pc_tts_worker is not None and pc_tts_worker.is_alive(),
        "audio_pc_speaking_or_queued": pc_tts_gate.is_set(),
        "audio_posts_recebidos": rede_audio_posts,
        "idade_ultimo_audio_s": round(agora - rede_ultimo_audio_em, 1)
                                 if rede_ultimo_audio_em else None,
        "cameras": cameras,
    }


@app.post("/detect_raw")
async def detectar_raw(request: Request):
    """Compativel com a CAM1 antiga que manda /detect_raw sem query.
    CAM2 manda /detect_raw?camera=direita.
    Recebe e confirma o JPEG sem esperar o YOLO terminar.
    """
    global tarefa_yolo_duas_cameras
    inicio_http = time.perf_counter()
    lado = request.query_params.get("camera", "esquerda").lower().strip()
    if lado not in CAMERAS:
        return Response(content='camera invalida', status_code=400)
    conteudo = await request.body()
    if not conteudo or not conteudo.startswith(b'\xff\xd8'):
        return Response(content='JPEG invalido', status_code=400)

    estado = estado_cameras[lado]
    estado["jpeg"] = bytes(conteudo)
    estado["timestamp"] = time.time()
    estado["versao"] += 1
    rede_ultima_origem_camera[lado] = request.client.host if request.client else "desconhecida"

    if tarefa_yolo_duas_cameras is None or tarefa_yolo_duas_cameras.done():
        tarefa_yolo_duas_cameras = asyncio.create_task(trabalhador_yolo_duas_cameras())
    if lado == "esquerda":
        # Preserva um ritmo proximo do comportamento antigo da CAM1
        # sem mudar seu firmware que ja funciona.
        await asyncio.sleep(CAM1_PAUSA_ACK_S)

    tempo_http_ms = (time.perf_counter() - inicio_http) * 1000.0
    # Log discreto: uma linha a cada 20 imagens por câmera.
    # Ajuda a confirmar se o processo FastAPI continua recebendo e respondendo.
    if estado["versao"] % 20 == 0:
        _print_original(
            f"[CAMERA HTTP] {lado} | recebida={estado['versao']} "
            f"| JPEG={len(conteudo) / 1024:.1f} KB "
            f"| resposta={tempo_http_ms:.1f} ms"
        )

    return {"ok": True, "camera": lado, "bytes": len(conteudo)}

@app.post("/interagir_raw")
async def interagir_raw(request: Request):

    # Rota antiga mantida apenas para nao quebrar firmware
    # antigo da ESP32-CAM. Ela NAO aciona mais o Qwen.
    await request.body()

    return {
        "pessoa_detectada": ultimo_tracking.get(
            "pessoa_detectada",
            False
        ),
        "qwen_acionado": False,
        "motivo": "qwen_agora_e_acionado_somente_pela_voz"
    }


@app.get("/comando_atual")
def comando_atual():

    global ultimo_comando

    # ====================================================
    # NÃO EXISTE COMANDO NOVO
    # ====================================================

    if not ultimo_comando["novo_comando"]:

        return {
            "novo_comando": False
        }


    # ====================================================
    # EXISTE COMANDO NOVO
    # ====================================================

    resposta = ultimo_comando.copy()

    # Marca como consumido
    ultimo_comando["novo_comando"] = False

    print()
    print("==============================")
    print("COMANDO ENVIADO AO ESP32")
    print("==============================")
    print(resposta)

    return resposta


@app.get("/tracking_atual")
def tracking_atual():

    global ultimo_tracking

    return ultimo_tracking


@app.get("/tracking_fast")
def tracking_fast():
    """
    Endpoint ultraleve para a central de tracking.
    Formato:
    tracking_id|pessoa_detectada|comando|erro_x

    Exemplo:
    381|1|esquerda|61.8

    Evita JSON/ArduinoJson no ESP32 e reduz alocacoes.
    """

    tracking_id_local = int(
        ultimo_tracking.get(
            "tracking_id",
            0
        )
    )

    pessoa = (
        1
        if ultimo_tracking.get(
            "pessoa_detectada",
            False
        )
        else 0
    )

    comando = str(
        ultimo_tracking.get(
            "comando_cabeca",
            "manter"
        )
    )

    erro_x = float(
        ultimo_tracking.get(
            "erro_x",
            0.0
        )
    )

    conteudo = (
        f"{tracking_id_local}|"
        f"{pessoa}|"
        f"{comando}|"
        f"{erro_x:.1f}\n"
    )

    return Response(
        content=conteudo,
        media_type="text/plain",
        headers={
            "Cache-Control": "no-store"
        }
    )

@app.post("/acionar_qwen")
async def acionar_qwen(request: Request):

    # Compatibilidade com firmware antigo: consome o corpo,
    # mas nao deixa a camera acionar o Qwen sozinha.
    await request.body()

    return {
        "qwen_acionado": False,
        "motivo": "qwen_agora_e_acionado_somente_pela_voz"
    }


# ============================================================
# COMPATIBILIDADE COM FIRMWARE ANTIGO DE AUDIO
# ============================================================
# A saida TTS agora e local no PC. Estas rotas ficam inativas para
# impedir que um firmware antigo baixe e toque a mesma fala no MAX98357A.

@app.get("/tts_status")
def tts_status():
    return Response(
        content="0|22050|0",
        media_type="text/plain",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/tts_audio")
def tts_audio(id: int = 0):
    return Response(
        content="TTS agora e reproduzido pelo PC.",
        media_type="text/plain",
        status_code=410,
    )


@app.post("/audio_chunk")
async def audio_chunk(request: Request):

    global rede_audio_posts, rede_ultimo_audio_em, rede_audio_origem
    global audio_em_fala
    global audio_frase
    global silencio_acumulado_ms
    global blocos_com_voz
    global pre_audio

    dados = await request.body()
    rede_ultimo_audio_em = time.time()
    rede_audio_posts += 1
    rede_audio_origem = request.client.host if request.client else "desconhecida"

    if len(dados) == 0:

        return {
            "ok": False,
            "motivo": "audio_vazio"
        }

    # O proprio Robertao esta falando pela caixa Bluetooth: drena e confirma
    # o POST, mas nao deixa a voz sintetizada iniciar uma transcricao.
    if pc_tts_gate.is_set():
        return {"ok": True, "ignorado": "tts_pc_em_reproducao"}

    # Limpa qualquer frase parcial/pre-buffer que tenha ficado antes do TTS.
    if pc_tts_reset_needed.is_set():
        audio_em_fala = False
        audio_frase = bytearray()
        silencio_acumulado_ms = 0.0
        blocos_com_voz = 0
        pre_audio.clear()
        pc_tts_reset_needed.clear()

    # ==================================================
    # NIVEL DO BLOCO
    # ==================================================

    rms = calcular_rms(dados)


    duracao_bloco_ms = (
        len(dados)
        /
        (
            AUDIO_SAMPLE_RATE
            *
            AUDIO_SAMPLE_WIDTH
        )
        *
        1000
    )


    # ==================================================
    # AINDA NAO ESTA GRAVANDO
    # ==================================================

    if not audio_em_fala:

        # Sempre guarda alguns blocos anteriores.
        # Isso evita cortar o começo da frase.
        pre_audio.append(
            bytes(dados)
        )


        # ----------------------------------------------
        # POSSIVEL VOZ
        # ----------------------------------------------

        if rms >= LIMIAR_INICIO_VOZ:

            blocos_com_voz += 1

            print(
                f"RMS: {rms} | "
                f"Possivel voz "
                f"{blocos_com_voz}/"
                f"{BLOCOS_CONFIRMAR_VOZ}"
            )


        else:

            blocos_com_voz = 0

            print(
                f"RMS: {rms} | "
                f"Estado: esperando"
            )


        # ----------------------------------------------
        # VOZ CONFIRMADA
        # ----------------------------------------------

        if (
            blocos_com_voz
            >= BLOCOS_CONFIRMAR_VOZ
        ):

            print(
                "[AUDIO] captacao iniciada"
            )

            audio_em_fala = True

            audio_frase = bytearray()

            silencio_acumulado_ms = 0.0


            # Adiciona o pré-buffer para recuperar
            # o início da frase.
            for bloco in pre_audio:

                audio_frase.extend(
                    bloco
                )


            pre_audio.clear()

            blocos_com_voz = 0


    # ==================================================
    # JA ESTA GRAVANDO
    # ==================================================

    else:

        audio_frase.extend(
            dados
        )


        print(
            f"RMS: {rms} | "
            f"Estado: gravando | "
            f"Bytes: {len(audio_frase)}"
        )


        # ----------------------------------------------
        # VERIFICA SILENCIO
        # ----------------------------------------------

        if rms <= LIMIAR_FIM_VOZ:

            silencio_acumulado_ms += (
                duracao_bloco_ms
            )

        else:

            silencio_acumulado_ms = 0.0


        # ----------------------------------------------
        # FIM DA FALA
        # ----------------------------------------------

        if (
            silencio_acumulado_ms
            >= SILENCIO_FINAL_MS
        ):

            duracao_frase_ms = (
                len(audio_frase)
                /
                (
                    AUDIO_SAMPLE_RATE
                    *
                    AUDIO_SAMPLE_WIDTH
                )
                *
                1000
            )


            print(
                f"[AUDIO] captacao encerrada | "
                f"{duracao_frase_ms / 1000:.2f} s"
            )


            # Só salva se tiver duração razoável

            if (
                duracao_frase_ms
                >= DURACAO_MINIMA_MS
            ):

                salvar_frase_audio(
                    bytes(
                        audio_frase
                    )
                )


            # ------------------------------------------
            # RESETA
            # ------------------------------------------

            audio_em_fala = False

            audio_frase = bytearray()

            silencio_acumulado_ms = 0.0

            blocos_com_voz = 0

            pre_audio.clear()


    return {
        "ok": True,
        "rms": rms,
        "falando": audio_em_fala
    }

# ============================================================
# INICIALIZAÇÃO
# ============================================================


# Tracking fisico por HTTP e separado do UDP legado, sempre opt-in.
# Nenhuma tarefa de movimento e iniciada no startup.
from rastreamento_olhos import registrar_rotas as registrar_rotas_tracking_olhos


def snapshot_tracking_olhos():
    return {
        **ultimo_tracking,
        "timestamp": max(e["deteccoes_timestamp"] for e in estado_cameras.values()),
    }


controle_tracking_olhos = registrar_rotas_tracking_olhos(
    app,
    snapshot_tracking_olhos,
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "cabeca_tracking_local.json"),
)

# Painel local integrado: biblioteca SQLite e execucao exclusivamente virtual.
# O modulo nao recebe o controlador fisico nem possui adaptadores ESP32.
from painel_robertao.api import registrar_painel


def snapshot_painel_robertao():
    return {
        "health": health(),
        "model": MODEL_NAME,
        "qwen_busy": qwen_processando,
        "whisper_loaded": whisper_model is not None,
        "piper_loaded": piper_voice is not None,
    }


painel_robertao = registrar_painel(app, snapshot_painel_robertao)


if __name__ == "__main__":
    print("================================")
    print("SERVIDOR DO ROBÔ HUMANOIDE")
    print("================================")
    print("Modelo:", MODEL_NAME)
    print("Porta: 3000")
    print("[SISTEMA] Robertao pronto | porta 3000")
    print()

    uvicorn.run(
        app,
        host="192.168.3.10",
        port=3000,
        access_log=False,
    )

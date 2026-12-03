"""Valida o ambiente antes de carregar o servidor do robô."""

from importlib.util import find_spec
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys


RAIZ = Path(__file__).resolve().parent.parent
DEPENDENCIAS = {
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "websockets": "websockets",
    "ollama": "ollama",
    "ultralytics": "ultralytics",
    "torch": "torch",
    "faster_whisper": "faster-whisper",
    "piper": "piper-tts",
    "cv2": "opencv-python",
    "numpy": "numpy",
}
VOZ = Path("vozes/pt_BR-jeff-medium.onnx")


def main():
    sys.path.insert(0, str(RAIZ))
    ausentes = [pacote for modulo, pacote in DEPENDENCIAS.items() if find_spec(modulo) is None]
    try:
        version("python-multipart")
    except PackageNotFoundError:
        ausentes.append("python-multipart")
    modelos = [arquivo for arquivo in (VOZ, VOZ.with_suffix(".onnx.json")) if not (RAIZ / arquivo).is_file()]
    if ausentes or modelos:
        print(f"Python usado: {sys.executable}")
        if ausentes:
            print("Pacotes ausentes:", ", ".join(ausentes))
            print("Execute INICIAR_ROBERTRON.bat com o caminho do Python do ambiente original.")
        if modelos:
            print("Arquivos Piper ausentes:", ", ".join(str(arquivo) for arquivo in modelos))
        return 1

    from iniciar_servidor import iniciar

    iniciar()
    return 0


if __name__ == "__main__":
    sys.exit(main())

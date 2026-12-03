"""Instala somente os arquivos locais de visao para o painel, sem iniciar a camera."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent / "dados_locais" / "vision"
SDK = "https://registry.npmjs.org/@mediapipe/tasks-vision/-/tasks-vision-0.10.21.tgz"
MODELS = "https://storage.googleapis.com/mediapipe-models/"
FILES = {
    "vision_bundle.mjs": "40f4123dfcd75cfa58add046919cc6f52fde66f009ff582997c09ba54c6ba27c",
    "vision_wasm_internal.js": "4a97e2520ba506c680ecd6ba6acfb146888afa0e2746d57f205352bc6ebb82eb",
    "vision_wasm_internal.wasm": "f00ec4731faa23b3e714d00e88d4d10e2df5c0a427d3a2b4ae6e3526fdd14ef7",
    "vision_wasm_nosimd_internal.js": "927def7b465c51b86e4b3060f93646aca4e27121f4b8fc0483786e407ea9cf1f",
    "vision_wasm_nosimd_internal.wasm": "3821ea9b1f7fb8c549ef2a064ef5c85750bf375c545a49fd6eea0df44a95f1f4",
}
TASKS = {
    "face_landmarker": ("face_landmarker", "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"),
    "hand_landmarker": ("hand_landmarker", "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"),
    "pose_landmarker_lite": ("pose_landmarker", "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"),
}


def download(url):
    with urlopen(url, timeout=45) as response:
        return response.read()


def installed(name, expected):
    path = ROOT / name
    return path.is_file() and sha256(path.read_bytes()).hexdigest() == expected


def save(name, data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 divergente: {name}")
    path = ROOT / name
    partial = path.with_suffix(path.suffix + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def models():
    for name, (family, checksum) in TASKS.items():
        filename = name + ".task"
        if not installed(filename, checksum):
            data = download(f"{MODELS}{family}/{name}/float16/1/{filename}")
            save(filename, data, checksum)


def runtime():
    if all(installed(name, checksum) for name, checksum in FILES.items()):
        return
    with tarfile.open(fileobj=BytesIO(download(SDK)), mode="r:gz") as archive:
        for name, checksum in FILES.items():
            member = f"package/{name}" if name.endswith(".mjs") else f"package/wasm/{name}"
            with archive.extractfile(member) as payload:
                save(name, payload.read(), checksum)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(runtime), pool.submit(models)]
        for job in jobs:
            job.result()
    print("Modelos e runtime locais verificados:", ROOT)

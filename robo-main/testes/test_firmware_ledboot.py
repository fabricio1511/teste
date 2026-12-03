"""Versoes LEDBOOT: LED piscando 10 s no boot, sem bloquear; protocolo identico ao das anteriores."""
import io, json, re, unittest
from pathlib import Path
from unittest.mock import patch

import rastreamento_olhos
from firmware_equivalente import EQUIVALENTES, normalizar
from painel_robertao import tronco

RAIZ = Path(__file__).resolve().parents[1]
PARES = [  # (pasta, anterior, nova, arquivo da versao)
    ("cabeca", "ROBERTAO_CABECA_V5_30_HORIZONTAL9_2026_11_24", "ROBERTAO_CABECA_V5_31_LEDBOOT_2026_11_27", "tracking_olhos.h"),
    ("tronco", "ROBERTAO_TRONCO_V6_7_DIAGNOSTICO_2026_11_26", "ROBERTAO_TRONCO_V6_8_LEDBOOT_2026_11_27", "bancada_tronco.h"),
    ("bracos", "ROBERTAO_BRACO_ESQUERDO_V7_4_DIAGNOSTICO_2026_11_26", "ROBERTAO_BRACO_ESQUERDO_V7_5_LEDBOOT_2026_11_27", "executor_braco.h"),
    ("bracos", "ROBERTAO_BRACO_DIREITO_V6_4_DIAGNOSTICO_LIMITES_2026_11_26", "ROBERTAO_BRACO_DIREITO_V6_5_LEDBOOT_2026_11_27", "executor_braco.h"),
]


class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _opener(payload):
    class O:
        def open(self, req, timeout=None): return _Resp(json.dumps(payload).encode())
    return lambda *a, **k: O()


class Equivalencia(unittest.TestCase):
    def test_nome_novo_vira_o_equivalente_e_guarda_o_real(self):
        for novo, antigo in EQUIVALENTES.items():
            r = normalizar({"firmware": novo, "boot_id": 7})
            self.assertEqual((r["firmware"], r["firmware_instalado"], r["boot_id"]), (antigo, novo, 7))
        self.assertEqual(normalizar({"firmware": "V9-OUTRA"}), {"firmware": "V9-OUTRA"})
        self.assertEqual(normalizar([1]), [1])

    def test_transportes_reais_aplicam_a_equivalencia(self):
        with patch.object(tronco, "build_opener", _opener({"firmware": "V6.8-LEDBOOT-TRONCO-2026-11-27"})):
            r = tronco.transport({"url": "http://192.168.3.110", "token": "t"}, "/api/servos/status")
        self.assertEqual(r["firmware"], "V6.7-DIAGNOSTICO-TRONCO-2026-11-26")
        with patch.object(rastreamento_olhos.urllib.request, "build_opener", _opener({"firmware": "V5.31-LEDBOOT-2026-11-27"})):
            r = rastreamento_olhos.consultar_cabeca({"url": "http://192.168.3.107", "token": "t"}, "/api/servos/status")
        self.assertEqual((r["firmware"], r["firmware_instalado"]), ("V5.30-HORIZONTAL9-2026-11-24", "V5.31-LEDBOOT-2026-11-27"))


class FontesLedBoot(unittest.TestCase):
    def test_so_led_e_nome_mudam(self):
        for pasta, ant, nova, arq_versao in PARES:
            a, n = RAIZ / "firmware" / pasta / ant, RAIZ / "firmware" / pasta / nova
            self.assertTrue((n / "led_boot.h").is_file(), nova)
            for f in sorted(p.name for p in a.iterdir() if p.suffix in {".h", ".ino"} and p.name != "config_local.h"):
                velho = (a / f).read_text(encoding="utf-8")
                alvo = n / (f.replace(ant, nova))
                novo = alvo.read_text(encoding="utf-8")
                if f == arq_versao:
                    velha_v = re.search(r'"(V[0-9.]+-[A-Z0-9-]+)"', velho).group(1)
                    nova_v = next(k for k, v in EQUIVALENTES.items() if v == velha_v)
                    self.assertEqual(novo, velho.replace(f'"{velha_v}"', f'"{nova_v}"'), f)
                elif f.endswith(".ino"):
                    extra = [l for l in novo.splitlines() if l not in velho.splitlines()]
                    self.assertTrue(all("led_boot" in l.lower() or "LedBoot" in l for l in extra), (nova, extra))
                    self.assertIn('#include "led_boot.h"', novo)
                else:
                    self.assertEqual(novo, velho, (nova, f))

    def test_led_nao_bloqueia_e_tronco_inibe_a_pca_antes(self):
        led = (RAIZ / "firmware" / "tronco" / "ROBERTAO_TRONCO_V6_8_LEDBOOT_2026_11_27" / "led_boot.h").read_text(encoding="utf-8")
        self.assertIn("esp_timer_start_periodic", led)
        self.assertIn("10LL * 1000 * 1000", led)
        self.assertNotRegex(led, r"\bdelay\s*\(")
        ino = (RAIZ / "firmware" / "tronco" / "ROBERTAO_TRONCO_V6_8_LEDBOOT_2026_11_27" / "ROBERTAO_TRONCO_V6_8_LEDBOOT_2026_11_27.ino").read_text(encoding="utf-8")
        setup = ino[ino.index("void setup()"):]
        self.assertLess(setup.index("bloquearOE();"), setup.index("iniciarLedBoot();"))


if __name__ == "__main__":
    unittest.main()

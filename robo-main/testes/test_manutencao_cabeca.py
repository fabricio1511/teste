"""Invariantes estaticas: boot e manutencao nao dependem da PCA ou de PWM."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "firmware/cabeca/ROBERTAO_CABECA_V5_10_DIAGNOSTICO_2026_11_16"
MAIN = (SKETCH / (SKETCH.name + ".ino")).read_text(encoding="utf-8")
MAINT = (SKETCH / "manutencao.h").read_text(encoding="utf-8")
TRACK = (SKETCH / "tracking_olhos.h").read_text(encoding="utf-8")
OFFICIAL = next((ROOT / "firmware/cabeca/referencias_locais").rglob("*.ino")).read_text(encoding="utf-8-sig")


def corpo(texto, nome):
    inicio = re.search(r"\b(?:void|bool|int16_t)\s+" + nome + r"\([^)]*\)\s*\{", texto).end()
    nivel = 1
    fim = inicio
    while nivel:
        if texto[fim] == "{":
            nivel += 1
        elif texto[fim] == "}":
            nivel -= 1
        fim += 1
    return texto[inicio:fim - 1]


class ManutencaoCabeca(unittest.TestCase):
    def test_boot_sem_i2c_attach_ou_neutro_fisico(self):
        boot = corpo(MAIN, "setup")
        for chamada in ["Wire.begin", "pwm.", "escreverServo(", "inicializarServosExternos(",
                        "aplicarExpressao(", "ativarAtuadoresConferidos("]:
            self.assertNotIn(chamada, boot)
        self.assertIn("bool atuadoresHabilitados = false;", MAIN)
        self.assertLess(boot.index("entrarManutencao("), boot.index("iniciarWiFi("))
        self.assertIn("configurarServidorControle();", boot)
        self.assertIn("configurarOTA();", boot)

    def test_manutencao_nao_tenta_escrever_em_pca_desligada(self):
        manter = corpo(MAINT, "entrarManutencao") + corpo(MAINT, "liberarBarramentoPca")
        for chamada in ["pwm.", "Wire.begin", ".attach(", ".write(", "INPUT_PULLUP"]:
            self.assertNotIn(chamada, manter)
        self.assertIn("pinMode(I2C_SDA, INPUT);", manter)
        self.assertIn("pinMode(I2C_SCL, INPUT);", manter)
        self.assertIn("s.driver->detach();", manter)

    def test_i2c_e_neutros_somente_na_ativacao_explicita(self):
        ativacao = corpo(MAINT, "ativarAtuadoresConferidos")
        self.assertIn("Wire.begin(I2C_SDA, I2C_SCL)", ativacao)
        self.assertIn("pwm.begin()", ativacao)
        self.assertIn("escreverServo(i, posicaoAtual[i]);", ativacao)
        self.assertEqual(len(re.findall(r"\bativarAtuadoresConferidos\(", MAIN + MAINT + TRACK)), 2)
        rota = corpo(MAINT, "receberManutencaoControle")
        self.assertLess(rota.index("autorizarTrackingHttp()"), rota.index("ativarAtuadoresConferidos()"))
        self.assertIn('"PCA_E_ATUADORES_CONFERIDOS"', rota)

    def test_rede_e_ota_atendidos_antes_do_bloqueio_de_movimentos(self):
        loop = corpo(MAIN, "loop")
        bloqueio = loop.index("if (!atuadoresHabilitados) return;")
        self.assertLess(loop.index("cuidarWiFiEOta(agora)"), bloqueio)
        self.assertLess(loop.index("cuidarServidorControle()"), bloqueio)
        self.assertLess(bloqueio, loop.index("atualizarMovimentos("))

    def test_saidas_e_comandos_bloqueados_em_manutencao(self):
        for nome in ["escreverServo", "inicializarServosExternos", "moverMandibula",
                     "atualizarServosExternos", "executarComando", "receberComandoHttp"]:
            self.assertIn("!atuadoresHabilitados", corpo(MAIN, nome), nome)
        self.assertIn("!atuadoresHabilitados", corpo(TRACK, "receberTrackingControle"))
        self.assertIn('entrarManutencao("ota")', MAIN)

    def test_calibracoes_canais_e_pinos_oficiais_preservados(self):
        padrao = r"const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};"
        self.assertEqual(re.search(padrao, OFFICIAL, re.S).group(), re.search(padrao, MAIN, re.S).group())
        constantes = re.findall(r"^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;", OFFICIAL, re.M)
        self.assertGreater(len(constantes), 50)
        for constante in constantes:
            self.assertIn(constante, MAIN)

    def test_agendamento_horizontal_nao_e_filtrado_pelo_rosto(self):
        movimento = corpo(MAIN, "atualizarMovimentos")
        self.assertIn("movimentoServoPermitido(ehOlhoTracking, ehPalpebra, moverOlhosTracking,", movimento)
        self.assertNotIn("if (ehPalpebra ? !moverPalpebras : !moverRosto) continue;", movimento)
        self.assertIn("!moverRosto && !moverPalpebras && !moverOlhosTracking", movimento)
        self.assertIn("atualizarMovimentos(millis());", corpo(MAIN, "loop"))
        header = (SKETCH / "agendamento_tracking.h").read_text(encoding="utf-8")
        self.assertEqual(header.count("static_assert("), 8)


if __name__ == "__main__":
    unittest.main()

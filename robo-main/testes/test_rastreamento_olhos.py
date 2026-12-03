import asyncio
import json
import tempfile
import threading
import unittest
from pathlib import Path

from rastreamento_olhos import ControleTrackingOlhos, preparar_tracking_legado


class TransporteFalso:
    def __init__(self):
        self.calls = []
        self.mac = "F4:2D:C9:71:87:5C"
        self.manutencao = False
        self.version = "V5.9-MANUTENCAO-2026-11-16"
        self.first_target = threading.Event()
        self.on_target = lambda: None

    def __call__(self, config, caminho, dados=None):
        self.calls.append((caminho, dict(dados) if dados else None))
        if caminho.endswith("status"):
            return {"mac": self.mac, "firmware": self.version, "armado": False,
                    "manutencao": self.manutencao, "atuadores_habilitados": not self.manutencao}
        if caminho.endswith("alvo"):
            self.on_target()
            self.first_target.set()
        return {"ok": True, "armado": bool(dados and dados.get("acao") == "armar")}


class TesteTrackingOlhos(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.json"
        self.config = {"url": "http://192.168.3.107", "mac": "F4:2D:C9:71:87:5C",
                       "token": "token_falso_exclusivo_dos_testes_123", "liberar_teste_fisico": False}
        self.save()
        self.fonte = {"pessoa_detectada": True, "timestamp": 100, "erro_x": 160,
                      "tracking_id": 3, "comando_cabeca": "esquerda"}
        self.http = TransporteFalso()
        self.ctrl = ControleTrackingOlhos(lambda: dict(self.fonte), self.path,
                                         transporte=self.http, relogio=lambda: 100)

    def save(self):
        self.path.write_text(json.dumps(self.config), encoding="utf8")

    async def asyncTearDown(self):
        await self.ctrl.parar()
        self.tmp.cleanup()

    async def test_sem_movimento_por_padrao(self):
        self.assertFalse(self.ctrl.snapshot()["ativo"])
        self.assertEqual(self.http.calls, [])
        with self.assertRaisesRegex(ValueError, "bloqueado"):
            await self.ctrl.iniciar()
        self.assertEqual(self.http.calls, [])

    async def test_sem_pessoa_ou_alvo_antigo_nao_arma(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        for campo, valor in [("pessoa_detectada", False), ("timestamp", 98)]:
            original = dict(self.fonte)
            self.fonte[campo] = valor
            with self.assertRaises(ValueError):
                await self.ctrl.iniciar()
            self.assertEqual(self.http.calls, [])
            self.fonte = original

    async def test_identidade_errada_impede_armamento(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        self.http.mac = "00:00:00:00:00:00"
        with self.assertRaisesRegex(ValueError, "Identidade"):
            await self.ctrl.iniciar()
        self.assertEqual([x[0] for x in self.http.calls], ["/api/olhos/status"])

    async def test_parada_apos_alvo_sem_envio_posterior(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        await self.ctrl.iniciar(20)
        self.assertTrue(await asyncio.to_thread(self.http.first_target.wait, 1))
        await self.ctrl.parar()
        self.assertFalse(self.ctrl.snapshot()["ativo"])
        self.assertEqual(self.http.calls[-1][1]["acao"], "parar")
        alvos = [d for p, d in self.http.calls if p.endswith("alvo")]
        self.assertTrue(alvos)
        self.assertTrue(all(set(d) == {"sessao", "id", "tracking_id", "comando", "erro_x"}
                            for d in alvos))
        self.assertEqual(alvos[0]["comando"], "esquerda")
        self.assertEqual(alvos[0]["erro_x"], "160.0")
        self.assertEqual(alvos[0]["tracking_id"], 3)
        self.assertEqual([d["id"] for d in alvos], list(range(1, len(alvos) + 1)))
        self.assertEqual(self.http.calls[1][1]["janela"], 2)

    async def test_perda_de_imagem_interrompe_e_desarma(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        self.http.on_target = lambda: self.fonte.update(timestamp=0)
        await self.ctrl.iniciar()
        await asyncio.wait_for(self.ctrl.tarefa, timeout=2)
        self.assertEqual(self.ctrl.snapshot()["motivo"], "alvo_ausente_ou_antigo")
        self.assertEqual(self.http.calls[-1][1]["acao"], "parar")

    async def test_teste_tem_duracao_limitada(self):
        for valor in [0, 21, True, 1.5]:
            with self.assertRaises(ValueError):
                await self.ctrl.iniciar(valor)
        self.assertEqual(self.http.calls, [])

    async def test_inversao_invalida_nao_chega_a_cabeca(self):
        self.config.update(liberar_teste_fisico=True, inverter_h="false")
        self.save()
        with self.assertRaisesRegex(ValueError, "booleana"):
            await self.ctrl.iniciar()
        self.assertEqual(self.http.calls, [])

    async def test_preserva_erro_pixels_comando_e_inversao(self):
        dados = preparar_tracking_legado(self.fonte)
        self.assertEqual(dados, {"tracking_id": 3, "comando": "esquerda", "erro_x": "160.0"})
        inverso = preparar_tracking_legado(self.fonte, True)
        self.assertEqual(inverso, {"tracking_id": 3, "comando": "direita", "erro_x": "-160.0"})
        for erro in [-35, 0, 35]:
            dados = preparar_tracking_legado({**self.fonte, "erro_x": erro,
                                              "comando_cabeca": "manter"})
            self.assertEqual(dados["comando"], "manter")
        for valor in [float("nan"), float("inf"), 1000]:
            with self.assertRaises(ValueError):
                preparar_tracking_legado({**self.fonte, "erro_x": valor})

    async def test_mesmo_tracking_id_nao_acumula_duas_vezes(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        await self.ctrl.iniciar()
        self.assertTrue(await asyncio.to_thread(self.http.first_target.wait, 1))
        await asyncio.sleep(0.32)
        alvos = [d for p, d in self.http.calls if p.endswith("alvo")]
        self.assertEqual(len(alvos), 1)
        self.fonte["tracking_id"] = 4
        await asyncio.sleep(0.2)
        await self.ctrl.parar()
        alvos = [d for p, d in self.http.calls if p.endswith("alvo")]
        self.assertEqual([d["tracking_id"] for d in alvos], [3, 4])

    async def test_id_regressivo_interrompe_sem_nova_correcao(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        self.http.on_target = lambda: self.fonte.update(tracking_id=2)
        await self.ctrl.iniciar()
        await asyncio.wait_for(self.ctrl.tarefa, timeout=2)
        self.assertEqual(self.ctrl.snapshot()["motivo"], "alvo_invalido_ou_rejeitado")
        self.assertEqual(len([p for p, _ in self.http.calls if p.endswith("alvo")]), 1)
        self.assertEqual(self.http.calls[-1][1]["acao"], "parar")

    async def test_comando_inconsistente_nao_arma(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        self.fonte["comando_cabeca"] = "direita"
        with self.assertRaisesRegex(ValueError, "contrato"):
            await self.ctrl.iniciar()
        self.assertEqual(self.http.calls, [])

    async def test_manutencao_nao_e_ativada_automaticamente_pelo_tracking(self):
        self.config["liberar_teste_fisico"] = True
        self.save()
        self.http.manutencao = True
        with self.assertRaisesRegex(ValueError, "manutencao"):
            await self.ctrl.iniciar()
        self.assertEqual([p for p, _ in self.http.calls], ["/api/olhos/status"])

    async def test_versao_configurada_precisa_corresponder_ao_dispositivo(self):
        self.config.update(liberar_teste_fisico=True, firmware_esperado="V5.10-DIAGNOSTICO-2026-11-16")
        self.save()
        with self.assertRaisesRegex(ValueError, "Identidade"):
            await self.ctrl.iniciar()
        self.assertEqual([p for p, _ in self.http.calls], ["/api/olhos/status"])
        self.http.version = "V5.10-DIAGNOSTICO-2026-11-16"
        await self.ctrl.iniciar()
        self.assertTrue(await asyncio.to_thread(self.http.first_target.wait, 1))
        await self.ctrl.parar()


if __name__ == "__main__":
    unittest.main()

"""O inicializador escuta so em 127.0.0.1 e no IP configurado, nunca em todos (0.0.0.0)."""
import unittest
from unittest.mock import patch

import iniciar_servidor


class Inicializador(unittest.TestCase):
    def test_enderecos_local_e_ip_exato(self):
        with patch.object(iniciar_servidor, "PERMITIDOS", frozenset({"127.0.0.1", "::1", "192.168.3.10"})):
            self.assertEqual(iniciar_servidor.enderecos(), ["127.0.0.1", "192.168.3.10"])
        with patch.object(iniciar_servidor, "PERMITIDOS", frozenset({"127.0.0.1", "::1"})):
            self.assertEqual(iniciar_servidor.enderecos(), ["127.0.0.1"])

    def test_nunca_curinga(self):
        self.assertNotIn("0.0.0.0", iniciar_servidor.enderecos())
        self.assertNotIn("0.0.0.0", open(iniciar_servidor.__file__, encoding="utf-8").read().split('"""')[2])

    def test_arquivo_principal_nao_foi_alterado(self):
        import hashlib, pathlib
        principal = pathlib.Path(iniciar_servidor.RAIZ) / (iniciar_servidor.MODULO + ".py")
        self.assertEqual(hashlib.sha256(principal.read_bytes()).hexdigest(),
                         "aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1")


if __name__ == "__main__":
    unittest.main()

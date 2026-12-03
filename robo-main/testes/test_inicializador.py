"""O inicializador escuta so em 127.0.0.1 e no IP configurado, nunca em todos (0.0.0.0)."""
import unittest
from unittest.mock import Mock, patch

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

    def test_fecha_socket_quando_bind_falha(self):
        soquete = Mock()
        soquete.bind.side_effect = OSError("porta ocupada")
        with patch.object(iniciar_servidor.socket, "socket", return_value=soquete):
            with self.assertRaisesRegex(OSError, "porta ocupada"):
                iniciar_servidor.abrir("127.0.0.1", 3000)
        soquete.close.assert_called_once_with()

    def test_fecha_socket_quando_importacao_do_app_falha(self):
        soquete = Mock()
        soquete.getsockname.return_value = ("127.0.0.1", 3000)
        with (
            patch.object(iniciar_servidor, "enderecos", return_value=["127.0.0.1"]),
            patch.object(iniciar_servidor, "abrir", return_value=soquete),
            patch.object(iniciar_servidor.importlib, "import_module", side_effect=RuntimeError("app indisponivel")),
        ):
            with self.assertRaisesRegex(RuntimeError, "app indisponivel"):
                iniciar_servidor.iniciar()
        soquete.close.assert_called_once_with()

    def test_arquivo_principal_nao_foi_alterado(self):
        import hashlib, pathlib
        principal = pathlib.Path(iniciar_servidor.RAIZ) / (iniciar_servidor.MODULO + ".py")
        self.assertEqual(hashlib.sha256(principal.read_bytes()).hexdigest(),
                         "aa18b072c3c81f5b637467a3d95fd35f5509b591f39dedd83be0adb5231195c1")


if __name__ == "__main__":
    unittest.main()

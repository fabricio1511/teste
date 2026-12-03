"""Verifica o backend WS do Uvicorn real, sem subir outro servidor ou IA."""
import unittest
from uvicorn import Config


async def asgi_noop(scope, receive, send):
    pass


class WebSocketRuntime(unittest.TestCase):
    def test_uvicorn_auto_resolves_installed_websocket_backend(self):
        config = Config(asgi_noop, ws="auto", log_level="error")
        config.load()
        self.assertIsNotNone(config.ws_protocol_class,
                             "Instale requirements-painel.txt no mesmo Python do servidor.")


if __name__ == "__main__":
    unittest.main()

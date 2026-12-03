"""Controle pelo celular: pareamento aprovado no PC e trava de um controlador por vez.

Regras (iguais no servidor para todos os clientes; a interface só mostra):
  - Comandar continua restrito ao PC do robô (controlador.py) OU a um celular pareado.
  - Pareamento: o celular pede, recebe um código de 6 dígitos e o mostra; o operador do PC digita
    esse código e aprova. O celular recebe um token (guardado só como hash), válido por 8 h e
    revogável no PC a qualquer momento.
  - Um controlador por vez: quem manda um comando assume a trava, que expira 4 s após o último.
    Enquanto ela vale, os outros recebem 409. "parar" é sempre aceito de quem está autorizado.
    O PC pode tomar o controle a qualquer momento (tomar()).
  - Pedido vindo do app do celular (origem http://localhost) só passa com token válido; o token
    num cabeçalho próprio não é enviado sozinho pelo navegador, então dispensa o CSRF.
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from fastapi import HTTPException

from .controlador import autorizado

ARQUIVO_PADRAO = Path(__file__).resolve().parents[1] / "dados_locais" / "aparelhos_remotos.json"
CABECALHO = "x-robertron-token"
ORIGEM_APP = "http://localhost"
VALIDADE_S = 8 * 3600
PEDIDO_S = 120
TRAVA_S = 4.0
MAX_PEDIDOS = 5
NOME = re.compile(r"^[\w .,'()\-]{1,40}$", re.UNICODE)


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class ControleRemoto:
    def __init__(self, arquivo=ARQUIVO_PADRAO, relogio=time.time):
        self.arquivo = Path(arquivo)
        self.relogio = relogio
        self.trava = threading.RLock()
        self.pedidos = {}
        self.aparelhos = self._ler()
        self.dono = None          # "pc" ou "cel:<id>"
        self.ultimo = 0.0
        self.desde = 0.0
        self.tomado = {}          # id do celular -> horário em que o PC tomou o controle

    # ------------------------------------------------------------ persistência
    def _ler(self):
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        agora = self.relogio()
        return {k: v for k, v in dados.items() if isinstance(v, dict) and v.get("expira", 0) > agora
                and isinstance(v.get("hash"), str) and isinstance(v.get("nome"), str)}

    def _gravar(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.aparelhos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.arquivo)

    def _limpar(self):
        agora = self.relogio()
        for pid in [p for p, d in self.pedidos.items() if agora - d["criado"] > PEDIDO_S and d["estado"] != "aprovado"]:
            self.pedidos[pid]["estado"] = "expirado"
        for pid in [p for p, d in self.pedidos.items() if agora - d["criado"] > PEDIDO_S * 3]:
            del self.pedidos[pid]
        vencidos = [k for k, v in self.aparelhos.items() if v["expira"] <= agora]
        for k in vencidos:
            del self.aparelhos[k]
        if vencidos:
            self._gravar()

    # ------------------------------------------------------------- pareamento
    def pedir(self, nome, ip):
        nome = str(nome or "").strip()
        if not NOME.match(nome):
            raise HTTPException(422, "Nome do aparelho: 1 a 40 letras, números ou espaços.")
        with self.trava:
            self._limpar()
            for pid in [p for p, d in self.pedidos.items() if d["ip"] == ip and d["estado"] == "pendente"]:
                del self.pedidos[pid]
            if sum(1 for d in self.pedidos.values() if d["estado"] == "pendente") >= MAX_PEDIDOS:
                raise HTTPException(429, "Muitos pedidos de pareamento pendentes. Aguarde.")
            pid = secrets.token_urlsafe(12)
            codigo = f"{secrets.randbelow(10 ** 6):06d}"
            self.pedidos[pid] = dict(nome=nome, ip=ip, codigo=codigo, criado=self.relogio(), estado="pendente", token=None)
            return {"pedido": pid, "codigo": codigo, "expira_s": PEDIDO_S}

    def estado_pedido(self, pid):
        with self.trava:
            self._limpar()
            d = self.pedidos.get(str(pid))
            if not d:
                return {"estado": "desconhecido"}
            resposta = {"estado": d["estado"]}
            if d["estado"] == "aprovado" and d["token"]:
                resposta.update(token=d["token"], aparelho=d["aparelho"], nome=d["nome"], expira_s=VALIDADE_S)
                d["token"] = None   # entregue uma única vez
            return resposta

    def pendentes(self):
        with self.trava:
            self._limpar()
            agora = self.relogio()
            return [dict(pedido=p, nome=d["nome"], ip=d["ip"], restante_s=max(0, int(PEDIDO_S - (agora - d["criado"]))))
                    for p, d in self.pedidos.items() if d["estado"] == "pendente"]

    def aprovar(self, pid, codigo):
        with self.trava:
            self._limpar()
            d = self.pedidos.get(str(pid))
            if not d or d["estado"] != "pendente":
                raise HTTPException(409, "Pedido inexistente, expirado ou já respondido.")
            if not secrets.compare_digest(str(codigo or "").strip(), d["codigo"]):
                raise HTTPException(409, "Código diferente do mostrado no celular.")
            token = secrets.token_urlsafe(32)
            ident = secrets.token_hex(6)
            agora = self.relogio()
            self.aparelhos[ident] = dict(nome=d["nome"], hash=_hash(token), criado=agora, expira=agora + VALIDADE_S, ip=d["ip"])
            self._gravar()
            d.update(estado="aprovado", token=token, aparelho=ident)
            return {"aparelho": ident, "nome": d["nome"], "expira_s": VALIDADE_S}

    def negar(self, pid):
        with self.trava:
            d = self.pedidos.get(str(pid))
            if d and d["estado"] == "pendente":
                d["estado"] = "negado"
            return {"ok": True}

    def listar(self):
        with self.trava:
            self._limpar()
            vivo = self._vivo()
            return [dict(aparelho=k, nome=v["nome"], criado=v["criado"], expira=v["expira"],
                         controlando=vivo and self.dono == "cel:" + k) for k, v in self.aparelhos.items()]

    def revogar(self, ident):
        with self.trava:
            if self.aparelhos.pop(str(ident), None) is None:
                raise HTTPException(404, "Aparelho não encontrado.")
            if self.dono == "cel:" + str(ident):
                self.dono = None
            self._gravar()
            return {"ok": True}

    # --------------------------------------------------------------- identidade
    def aparelho(self, request):
        """Id do celular pareado que fez o pedido, ou None."""
        token = request.headers.get(CABECALHO)
        if not token or len(token) > 200:
            return None
        h = _hash(token)
        with self.trava:
            agora = self.relogio()
            for k, v in self.aparelhos.items():
                if v["expira"] > agora and secrets.compare_digest(v["hash"], h):
                    return k
        return None

    # -------------------------------------------------------------------- trava
    def _vivo(self):
        return self.dono is not None and self.relogio() - self.ultimo < TRAVA_S

    def status(self, request=None):
        with self.trava:
            vivo = self._vivo()
            dono = self.dono if vivo else None
            meu = None
            if request is not None:
                ap = self.aparelho(request)
                meu = "pc" if autorizado(request) else ("cel:" + ap if ap else None)
            nome = "PC do robô" if dono == "pc" else self.aparelhos.get((dono or "")[4:], {}).get("nome") if dono else None
            return {"dono": None if not dono else ("pc" if dono == "pc" else "celular"), "nome": nome,
                    "desde": self.desde if dono else None, "voce": meu is not None and meu == dono,
                    "autorizado": meu is not None, "trava_s": TRAVA_S,
                    "tomado_pelo_pc": bool(meu and meu.startswith("cel:") and meu[4:] in self.tomado)}

    def quem(self, request):
        if autorizado(request):
            return "pc"
        ap = self.aparelho(request)
        if ap:
            return "cel:" + ap
        raise HTTPException(403, "Comandos só no PC do robô ou num celular pareado.")

    def verificar(self, request, acao):
        """Autoriza um comando de movimento e renova a trava de quem comanda."""
        quem = self.quem(request)
        if quem != "pc" and acao in {"desabilitar_pwm", "manutencao", "seguranca"}:
            raise HTTPException(403, "Desligar sinais, manutenção e segurança só no PC do robô.")
        with self.trava:
            agora = self.relogio()
            if acao == "parar":
                if self.dono == quem:
                    self.ultimo = agora
                return quem
            if self._vivo() and self.dono != quem:
                if self.dono == "pc":
                    raise HTTPException(409, "O PC do robô está controlando. Aguarde ele pausar.")
                nome = self.aparelhos.get(self.dono[4:], {}).get("nome", "outro celular")
                raise HTTPException(409, f"O celular {nome} está controlando. "
                                    + ("Use Tomar controle no app do PC." if quem == "pc" else "Aguarde ele pausar."))
            if self.dono != quem:
                self.desde = agora
            self.dono, self.ultimo = quem, agora
            if quem.startswith("cel:"):
                self.tomado.pop(quem[4:], None)
            return quem

    def tomar(self, request):
        if not autorizado(request):
            raise HTTPException(403, "Só o PC do robô toma o controle.")
        with self.trava:
            if self.dono and self.dono.startswith("cel:") and self._vivo():
                self.tomado[self.dono[4:]] = self.relogio()
            self.dono, self.ultimo, self.desde = "pc", self.relogio(), self.relogio()
            return self.status(request)


_instancia = ControleRemoto()


def configurar(arquivo=None, relogio=time.time):
    """Recria o controle (testes e servidor simulado usam arquivo próprio)."""
    global _instancia
    _instancia = ControleRemoto(arquivo or ARQUIVO_PADRAO, relogio)
    return _instancia


def remoto():
    return _instancia

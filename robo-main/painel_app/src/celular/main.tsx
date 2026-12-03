/**
 * Controle pelo celular. Carregado do servidor do robô pela casca do APK (http://localhost),
 * que é contexto seguro: a câmera frontal funciona. Atualiza sozinho a cada publicação no PC.
 *
 * Fluxo: sem token → pareamento (o celular mostra um código; o operador digita no PC e aprova).
 * Com token → o mesmo app do PC (sessão, rampa, retomada segura, câmera) com as telas do celular.
 * O servidor garante: um controlador por vez, "parar" sempre aceito, o PC toma o controle quando
 * quiser e o celular nunca desliga sinais nem edita.
 */
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import "../shared/estilo.css";
import "../app/app.css";
import { abrirSessao, api, configurarApi, medirPedidos, post } from "../app/api";
import { Sessao } from "../app/sessao";
import { Telemetria } from "../app/telemetria";
import { definirServidorLeitura, leitura } from "../shared/leitura";
import { Icone } from "../shared/icones";

const SERVIDOR: string = ((window as any).ROBERTRON_SERVIDOR || location.origin).replace(/\/$/, "");
const CHAVE = "robertron.token.v1";
const lerToken = () => { try { return localStorage.getItem(CHAVE); } catch { return null; } };
const gravarToken = (t: string | null) => { try { t ? localStorage.setItem(CHAVE, t) : localStorage.removeItem(CHAVE); } catch { /* sem armazenamento */ } };

function Pareamento({ aoParear }: { aoParear(token: string): void }) {
  const [nome, setNome] = useState(() => { try { return localStorage.getItem("robertron.nome") || "Celular"; } catch { return "Celular"; } });
  const [pedido, setPedido] = useState<{ pedido: string; codigo: string; expira: number } | null>(null);
  const [msg, setMsg] = useState("");
  const [agora, setAgora] = useState(Date.now());

  useEffect(() => {
    if (!pedido) return;
    const t = setInterval(async () => {
      setAgora(Date.now());
      try {
        const r = await fetch(`${SERVIDOR}/painel/api/v1/remote/pair/status?pedido=${encodeURIComponent(pedido.pedido)}`, { cache: "no-store" });
        const e = await r.json();
        if (e.estado === "aprovado" && e.token) { clearInterval(t); aoParear(e.token); }
        else if (e.estado !== "pendente") { clearInterval(t); setPedido(null); setMsg(e.estado === "negado" ? "O PC negou o pareamento." : "O pedido expirou. Peça de novo."); }
      } catch { /* tenta de novo no próximo ciclo */ }
    }, 1500);
    return () => clearInterval(t);
  }, [pedido, aoParear]);

  const pedir = async () => {
    setMsg("");
    try { localStorage.setItem("robertron.nome", nome); } catch { /* opcional */ }
    try {
      const r = await fetch(`${SERVIDOR}/painel/api/v1/remote/pair/request`, { method: "POST", cache: "no-store",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nome: nome.trim() || "Celular" }) });
      const d = await r.json();
      if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Pedido recusado.");
      setPedido({ pedido: d.pedido, codigo: d.codigo, expira: Date.now() + d.expira_s * 1000 });
    } catch (e: any) { setMsg(e.message || "Servidor sem resposta. Confira o Wi-Fi do robô."); }
  };

  const restante = pedido ? Math.max(0, Math.ceil((pedido.expira - agora) / 1000)) : 0;
  return (
    <div className="pareamento">
      <section className="cartao">
        <span className="logo grande" aria-hidden="true">R</span>
        <h1 style={{ margin: 0 }}>Controlar pelo celular</h1>
        {!pedido ? (
          <>
            <p className="muted" style={{ margin: 0 }}>Este celular precisa ser aprovado no PC do robô antes de comandar. A aprovação vale 8 horas e pode ser revogada no PC.</p>
            <label className="campo">Nome deste aparelho
              <input type="text" maxLength={40} value={nome} onChange={(e) => setNome(e.target.value)} /></label>
            <button className="primario" onClick={pedir}><Icone nome="link" />Pedir pareamento</button>
          </>
        ) : (
          <>
            <p style={{ margin: 0 }}>No PC, abra a tela <strong>Celular</strong> e digite este código:</p>
            <div className="codigo-grande" aria-label={"Código " + pedido.codigo.split("").join(" ")}>{pedido.codigo}</div>
            <p className="muted pequeno" style={{ margin: 0 }}><span className="anel pequeno-anel" aria-hidden="true" /> Aguardando aprovação… expira em {restante} s</p>
            <button className="fantasma-botao" onClick={() => setPedido(null)}>Cancelar</button>
          </>
        )}
        {msg && <p className="aviso erro" role="alert">{msg}</p>}
        <p className="pequeno muted" style={{ margin: 0 }}>Servidor: {SERVIDOR}</p>
      </section>
    </div>
  );
}

async function iniciarApp(raiz: ReturnType<typeof createRoot>, token: string) {
  configurarApi({ servidor: SERVIDOR, token });
  definirServidorLeitura(SERVIDOR);
  await abrirSessao();
  const estado = await api("/remote/status");
  if (!estado.autorizado) throw Object.assign(new Error("Pareamento expirado ou revogado no PC."), { revogado: true });
  // Importados só agora: as telas leem o modo celular ao carregar.
  const [{ ProvedorDados }, { App }] = await Promise.all([import("../app/contexto"), import("../app/App")]);
  const { calibration_revision, joints } = await leitura.juntas();
  const telemetria = new Telemetria();
  medirPedidos((m) => {
    telemetria.pedido(m);
    // Token revogado no PC: volta ao pareamento.
    if (m.status === 403 && /não pareado/i.test(m.erro || "")) { gravarToken(null); location.reload(); }
  });
  const sessao = new Sessao(
    { post: (c, corpo, cab, manter) => post(c, corpo, cab, manter), get: (c) => api(c) },
    { agora: () => performance.now(), agendar: (fn, ms) => window.setTimeout(fn, ms), cancelar: (id) => window.clearTimeout(id as number), oculto: () => document.hidden },
  );
  sessao.aoEvento = (e) => telemetria.sessao(e);
  sessao.observarJanela(window, document);
  raiz.render(<ProvedorDados sessao={sessao} telemetria={telemetria} juntas={joints} revisao={calibration_revision}><App /></ProvedorDados>);
}

function iniciar() {
  const raiz = createRoot(document.getElementById("raiz")!);
  const comToken = (token: string) => {
    gravarToken(token);
    raiz.render(<div className="abertura"><span className="logo grande">R</span><div className="carregando"><span className="anel" />Conectando ao robô…</div></div>);
    iniciarApp(raiz, token).catch((e: any) => {
      if (e?.revogado) { gravarToken(null); raiz.render(<Pareamento aoParear={comToken} />); return; }
      raiz.render(<div className="abertura"><span className="logo grande">R</span>
        <div className="aviso erro" role="alert">Não foi possível conectar ao servidor: {e.message}</div>
        <p className="muted">Confira se o celular está no Wi-Fi do robô e se o servidor está ligado.</p>
        <button className="primario" onClick={() => location.reload()}>Tentar de novo</button></div>);
    });
  };
  const token = lerToken();
  if (token) comToken(token); else raiz.render(<Pareamento aoParear={comToken} />);
}
iniciar();

import { createRoot } from "react-dom/client";
import "../shared/estilo.css";
import "./app.css";
import { abrirSessao, api, medirPedidos, post } from "./api";
import { Sessao } from "./sessao";
import { Telemetria } from "./telemetria";
import { leitura } from "../shared/leitura";
import { ProvedorDados } from "./contexto";
import { App } from "./App";

function Abertura({ erro }: { erro?: string }) {
  return (
    <div className="abertura">
      <span className="logo grande" aria-hidden="true">R</span>
      <h1>Robertron Motion Control</h1>
      <p className="muted">Controle de movimentos do robô Robertron</p>
      {erro ? (
        <>
          <div className="aviso erro" role="alert">Não foi possível conectar ao servidor: {erro}</div>
          <p className="muted">Confira se o servidor do robô está ligado neste PC e tente de novo.</p>
          <button className="primario" onClick={() => location.reload()}>Tentar de novo</button>
        </>
      ) : (
        <div className="carregando" role="status"><span className="anel" aria-hidden="true" />Conectando ao servidor…</div>
      )}
    </div>
  );
}

async function iniciar() {
  const raiz = createRoot(document.getElementById("raiz")!);
  raiz.render(<Abertura />);
  try {
    await abrirSessao();
    const { calibration_revision, joints } = await leitura.juntas();
    const telemetria = new Telemetria();
    medirPedidos((m) => telemetria.pedido(m));
    const sessao = new Sessao(
      { post: (c, corpo, cab, manter) => post(c, corpo, cab, manter), get: (c) => api(c) },
      { agora: () => performance.now(), agendar: (fn, ms) => window.setTimeout(fn, ms), cancelar: (id) => window.clearTimeout(id as number), oculto: () => document.hidden },
    );
    sessao.aoEvento = (e) => telemetria.sessao(e);
    sessao.observarJanela(window, document);
    // Usados pelo app Windows ao fechar, suspender ou bloquear o PC.
    (window as any).robertronSessaoAtiva = () => sessao.ativos.size > 0;
    (window as any).robertronPausar = (motivo: string) => {
      if (sessao.retomada) sessao.cancelarRetomada(motivo);
      return sessao.ativos.size ? sessao.parar(motivo) : null;
    };
    raiz.render(<ProvedorDados sessao={sessao} telemetria={telemetria} juntas={joints} revisao={calibration_revision}><App /></ProvedorDados>);
  } catch (e: any) {
    raiz.render(<Abertura erro={e.message} />);
  }
}
iniciar();

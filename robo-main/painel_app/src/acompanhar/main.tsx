/**
 * Robertron · Acompanhamento (celular). Somente leitura.
 * Importa só o cliente de leitura e a ilustração: nenhum código de controle entra neste pacote.
 * Não mantém nem renova a sessão do robô; fechar ou perder a rede não muda nada no PC.
 */
import { createRoot } from "react-dom/client";
import { useEffect, useMemo, useRef, useState } from "react";
import "../shared/estilo.css";
import "./acompanhar.css";
import { leitura } from "../shared/leitura";
import { Icone } from "../shared/icones";
import { RoboVista, type Vista } from "../shared/RoboVista";
import type { Catalogo, Expressao, Junta, MembroId, Observacao, Programa, RegistroMovimento } from "../shared/tipos";
import { ICONE_ESTADO, MEMBROS, NOME_MEMBRO, ROTULO_ESTADO, poseNoTempo } from "../shared/tipos";

type Aba = "robo" | "membros" | "biblioteca" | "sobre";
const SEM_ATUALIZACAO_MS = 5000;

function hora(t: number | null | undefined) { return t ? new Date(t * 1000).toLocaleTimeString("pt-BR") : "—"; }

function App() {
  const [aba, setAba] = useState<Aba>("robo");
  const [obs, setObs] = useState<Observacao | null>(null);
  const [recebidoEm, setRecebido] = useState(0);
  const [agora, setAgora] = useState(Date.now());
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null);
  const [juntas, setJuntas] = useState<Junta[]>([]);

  useEffect(() => {
    let ocupado = false;
    const ler = async () => {
      if (ocupado || document.hidden) return;
      ocupado = true;
      try { setObs(await leitura.observar()); setRecebido(Date.now()); } catch { /* fica "sem atualização" */ } finally { ocupado = false; }
    };
    ler();
    leitura.catalogo().then(setCatalogo).catch(() => {});
    leitura.juntas().then((r) => setJuntas(r.joints)).catch(() => {});
    const a = setInterval(ler, 1000), b = setInterval(() => setAgora(Date.now()), 1000);
    return () => { clearInterval(a); clearInterval(b); };
  }, []);

  const atual = !!obs && agora - recebidoEm < SEM_ATUALIZACAO_MS;
  return (
    <div className="celular">
      <header className="topo">
        <div className="linha entre">
          <span className="marca-celular"><span className="logo" aria-hidden="true">R</span><strong>Robertron<small>Acompanhamento</small></strong></span>
          <span className={"estado " + (atual ? "estado-consultado" : "estado-incerto")}>
            <span aria-hidden="true"><Icone nome={atual ? "check" : "alerta"} tamanho={13} strokeWidth={2.4} /></span>{atual ? "Atualizado " + hora(obs!.server_time) : "Sem atualização desde " + (recebidoEm ? new Date(recebidoEm).toLocaleTimeString("pt-BR") : "—")}
          </span>
        </div>
        <p className="aviso info pequeno" role="note"><Icone nome="olho" tamanho={16} />Acompanhamento. Os comandos e a parada ficam no PC e no corte físico.</p>
        {atual && obs!.timing.suspended && <p className="aviso pequeno" role="alert"><Icone nome="alerta" tamanho={16} />Limite de tempo suspenso no PC: {[!obs!.timing.connection_timeout && "perda de contato", !obs!.timing.pwm_timeout && "prazo de habilitação"].filter(Boolean).join(" e ")}.</p>}
      </header>
      <main>
        {aba === "robo" && <Robo obs={atual ? obs : null} catalogo={catalogo} />}
        {aba === "membros" && <Membros obs={obs} atual={atual} juntas={juntas} />}
        {aba === "biblioteca" && <BibliotecaLeitura catalogo={catalogo} />}
        {aba === "sobre" && <SobreCelular />}
      </main>
      <nav className="abas-inferiores" aria-label="Seções">
        {([["robo", "Robô", "robo"], ["membros", "Membros", "chip"], ["biblioteca", "Biblioteca", "biblioteca"], ["sobre", "Sobre", "sobre"]] as const).map(([id, n, i]) => (
          <button key={id} aria-current={aba === id ? "page" : undefined} onClick={() => setAba(id)}><Icone nome={i} tamanho={20} />{n}</button>
        ))}
      </nav>
    </div>
  );
}

function Robo({ obs, catalogo }: { obs: Observacao | null; catalogo: Catalogo | null }) {
  const [vista, setVista] = useState<Vista>("frente");
  const [zoom, setZoom] = useState<MembroId | null>(null);
  const { comandada, alvo } = useMemo(() => {
    const c: Record<string, number> = {}, a: Record<string, number> = {};
    for (const m of obs?.members || []) {
      if (m.stale) continue;
      for (const [j, v] of Object.entries(m.joints)) { if (v.commanded !== null) c[j] = v.commanded; if (v.target !== null) a[j] = v.target; }
    }
    return { comandada: c, alvo: a };
  }, [obs]);
  const estados = Object.fromEntries((obs?.members || []).map((m) => [m.id, m.state]));
  return (
    <section className="grade">
      <div className="segmentado" role="group" aria-label="Vista">
        {(["frente", "esquerda", "direita"] as Vista[]).map((v) => <button key={v} aria-pressed={vista === v} onClick={() => setVista(v)}>{v === "frente" ? "Frente" : v === "esquerda" ? "Lado esq." : "Lado dir."}</button>)}
      </div>
      <div className="segmentado" role="group" aria-label="Zoom">
        <button aria-pressed={zoom === null} onClick={() => setZoom(null)}>Todo</button>
        {MEMBROS.map((m) => <button key={m} aria-pressed={zoom === m} onClick={() => setZoom(m)}>{NOME_MEMBRO[m]}</button>)}
      </div>
      <div className="palco-celular">
        <RoboVista faixas={catalogo?.joints || {}} comandada={comandada} alvo={alvo} estados={estados} vista={vista} zoom={zoom} />
      </div>
      <div className="legenda">
        <span><i className="amostra" />Posição comandada</span><span><i className="amostra alvo" />Alvo</span>
        <span>{obs ? obs.notice : "Sem dado recente: exibindo o neutro salvo, esmaecido."}</span>
      </div>
    </section>
  );
}

function Membros({ obs, atual, juntas }: { obs: Observacao | null; atual: boolean; juntas: Junta[] }) {
  const nome = (j: string) => juntas.find((x) => x.id === j)?.name || j;
  return (
    <section className="grade">
      {MEMBROS.map((id) => {
        const m = obs?.members.find((x) => x.id === id);
        const recente = atual && m && !m.stale;
        return (
          <details key={id} className="cartao">
            <summary className="linha entre">
              <strong>{NOME_MEMBRO[id]}</strong>
              {recente ? <span className={"estado estado-" + m!.state}><span aria-hidden="true">{ICONE_ESTADO[m!.state]}</span>{ROTULO_ESTADO[m!.state]}</span>
                : <span className="estado estado-incerto"><span aria-hidden="true">?</span>Sem atualização</span>}
            </summary>
            <p className="pequeno muted">{m?.firmware || "Firmware não lido"} · lido às {hora(m?.observed_at)}{m?.age_s !== null && m?.age_s !== undefined ? ` (há ${m.age_s} s)` : ""}</p>
            {m?.reason && <p className="pequeno">Motivo informado: {m.reason}</p>}
            <table className="tabela pequeno">
              <thead><tr><th>Articulação</th><th>Comandado</th><th>Alvo</th><th>Faixa</th></tr></thead>
              <tbody>{Object.entries(m?.joints || {}).map(([j, v]) => (
                <tr key={j}><td>{nome(j)}</td><td>{recente && v.commanded !== null ? v.commanded + "°" : "—"}</td><td>{recente && v.target !== null ? v.target + "°" : "—"}</td><td>{v.min}–{v.max}°</td></tr>
              ))}</tbody>
            </table>
          </details>
        );
      })}
      <section className="cartao">
        <h3>Câmeras</h3>
        {Object.entries(obs?.cameras || {}).map(([lado, c]) => <p key={lado}>{lado}: {atual && c.connected ? "quadro recente" : "sem quadro recente"}</p>)}
        {!Object.keys(obs?.cameras || {}).length && <p className="muted">Sem informação das câmeras.</p>}
      </section>
    </section>
  );
}

function BibliotecaLeitura({ catalogo }: { catalogo: Catalogo | null }) {
  const [movs, setMovs] = useState<RegistroMovimento[]>([]);
  const [exps, setExps] = useState<Expressao[]>([]);
  const [progs, setProgs] = useState<Programa[]>([]);
  const [previa, setPrevia] = useState<{ nome: string; pose: Record<string, number> } | null>(null);
  const quadro = useRef(0);
  useEffect(() => {
    leitura.movimentos().then(setMovs).catch(() => {}); leitura.expressoes().then(setExps).catch(() => {}); leitura.programas().then(setProgs).catch(() => {});
    return () => cancelAnimationFrame(quadro.current);
  }, []);
  const tocar = (r: RegistroMovimento) => {
    cancelAnimationFrame(quadro.current);
    const inicio = performance.now(), fim = r.movement.keyframes.at(-1)!.time_ms;
    const passo = () => { const t = performance.now() - inicio; setPrevia({ nome: r.movement.name, pose: poseNoTempo(r.movement, t) }); if (t < fim) quadro.current = requestAnimationFrame(passo); };
    passo();
  };
  return (
    <section className="grade">
      {previa && (
        <div className="cartao">
          <p className="faixa-simulacao">PRÉVIA LOCAL · {previa.nome} · nada é enviado ao robô</p>
          <div className="palco-celular"><RoboVista faixas={catalogo?.joints || {}} comandada={previa.pose} rotulo="Prévia local do movimento" /></div>
          <button onClick={() => setPrevia(null)}>Fechar prévia</button>
        </div>
      )}
      <h2>Expressões</h2>
      <ul className="lista">{exps.map((e) => <li key={e.id}>{e.name} <span className="muted pequeno">· {Object.keys(e.targets).length} articulações</span></li>)}</ul>
      <h2>Movimentos</h2>
      <ul className="lista">{movs.map((r) => (
        <li key={r.id} className="linha entre"><span>{r.movement.name} <span className="muted pequeno">· {(r.movement.keyframes.at(-1)!.time_ms / 1000).toFixed(1)} s</span></span>
          <button onClick={() => tocar(r)}>Prévia</button></li>))}</ul>
      <h2>Poses e sequências</h2>
      <ul className="lista">{progs.map((p) => <li key={p.id}>{p.kind === "pose" ? "Pose" : "Sequência"}: {p.name}</li>)}
        {!progs.length && <li className="muted">Nenhuma pose ou sequência salva.</li>}</ul>
    </section>
  );
}

function SobreCelular() {
  return (
    <section className="cartao sobre">
      <span className="logo grande" aria-hidden="true">R</span>
      <h2>Robertron Motion Control</h2>
      <p>Controle de movimentos do robô Robertron.</p>
      <p>Este aparelho só acompanha. Conectar, liberar, mover, pausar e desligar sinais ficam no app Windows, no PC do servidor.</p>
      <p>A parada de emergência é o corte físico de energia.</p>
      <p className="muted">Equipe HeadTech · SENAI Roberto Simonsen.</p>
    </section>
  );
}

createRoot(document.getElementById("raiz")!).render(<App />);

import { memo, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { EstadoMembro, MembroId } from "../shared/tipos";
import { MEMBROS, NOME_MEMBRO, ROTULO_ESTADO } from "../shared/tipos";
import { RoboVista, type Vista } from "../shared/RoboVista";
import { useDados, useSessao } from "./contexto";
import { Icone, type NomeIcone } from "./icones";
import type { Nivel, Ponto } from "./telemetria";
import { filtrarSalto, TECLAS_DE_SALTO, type Gesto } from "./gesto";
import { grupoDoIcone, NOME_GRUPO } from "./navegacao";

const ICONE_DO_ESTADO: Record<EstadoMembro, NomeIcone | null> = {
  desconectado: null, consultado: "check", liberado: "play", pausado: "pausar", incerto: "alerta", falha: "erro",
};

export function Estado({ e }: { e: EstadoMembro }) {
  const nome = ICONE_DO_ESTADO[e];
  return (
    <span className={"estado estado-" + e}>
      <span aria-hidden="true">{nome ? <Icone nome={nome} tamanho={13} strokeWidth={2.4} /> : "○"}</span>{ROTULO_ESTADO[e]}
    </span>
  );
}

const ROTULO_NIVEL: Record<Nivel, string> = { ok: "Normal", atencao: "Atenção", critico: "Crítico", sem_dado: "Sem dado" };
export function SeloNivel({ nivel, texto }: { nivel: Nivel; texto?: string }) {
  return <span className={"selo-nivel nivel-" + nivel}><i aria-hidden="true" />{texto ?? ROTULO_NIVEL[nivel]}</span>;
}

/** Diálogo modal nativo: foco preso, Esc fecha, ação perigosa nunca é o padrão. */
export function Confirmar(p: {
  aberto: boolean; titulo: string; children: React.ReactNode; confirmar: string; perigo?: "parar" | "desligar";
  podeConfirmar?: boolean; aoConfirmar(): void; aoCancelar(): void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (p.aberto && !d.open) d.showModal();
    if (!p.aberto && d.open) d.close();
  }, [p.aberto]);
  return (
    <dialog ref={ref} className={"dialogo" + (p.perigo ? " dialogo-" + p.perigo : "")} onCancel={(e) => { e.preventDefault(); p.aoCancelar(); }} aria-labelledby={id}>
      <header className="dialogo-topo">
        {p.perigo && <span className="dialogo-icone" aria-hidden="true"><Icone nome={p.perigo === "desligar" ? "energia" : "alerta"} tamanho={20} /></span>}
        <h2 id={id}>{p.titulo}</h2>
      </header>
      <div className="dialogo-corpo">{p.children}</div>
      <div className="linha fim">
        <button autoFocus onClick={p.aoCancelar}>Cancelar</button>
        <button className={p.perigo || "primario"} disabled={p.podeConfirmar === false} onClick={p.aoConfirmar}>{p.confirmar}</button>
      </div>
    </dialog>
  );
}

/** Nome da articulação para listas; nos braços diz o lado (os dois têm "Mindinho", "Punho"…). */
export function nomeJunta(id: string, porId: Record<string, { name: string }>) {
  const lado = id.startsWith("braco_e.") ? " (braço esquerdo)" : id.startsWith("braco_d.") ? " (braço direito)" : "";
  return (porId[id]?.name || id) + (porId[id]?.name?.toLowerCase().includes("braço") ? "" : lado);
}

/** Faixa com preenchimento até o valor (o navegador não pinta o trilho sozinho). */
export function Deslizante({ min, max, value, saltoMaximo, aoIgnorar, ...resto }: React.InputHTMLAttributes<HTMLInputElement> & {
  min: number; max: number; value: number;
  /** Eixo do robô: toque na trilha a mais que isso do valor atual é ignorado, e Home/End/PageUp/PageDown não agem. */
  saltoMaximo?: number; aoIgnorar?(): void;
}) {
  const pct = max > min ? ((value - min) / (max - min)) * 100 : 0;
  const gesto = useRef<Gesto>("livre");
  if (saltoMaximo === undefined)
    return <input type="range" min={min} max={max} value={value} {...resto}
      style={{ ...(resto.style || {}), ["--pct" as any]: `${Math.max(0, Math.min(100, pct))}%` }} />;
  const { onChange, onPointerDown, onPointerUp, onPointerCancel, onKeyDown } = resto;
  return <input type="range" min={min} max={max} value={value} {...resto}
    style={{ ...(resto.style || {}), ["--pct" as any]: `${Math.max(0, Math.min(100, pct))}%` }}
    onPointerDown={(e) => { gesto.current = "inicio"; onPointerDown?.(e); }}
    onPointerUp={(e) => { gesto.current = "livre"; onPointerUp?.(e); }}
    onPointerCancel={(e) => { gesto.current = "livre"; onPointerCancel?.(e); }}
    onKeyDown={(e) => {
      gesto.current = "livre";
      if (TECLAS_DE_SALTO.has(e.key)) { e.preventDefault(); aoIgnorar?.(); }
      onKeyDown?.(e);
    }}
    onChange={(e) => {
      const r = filtrarSalto(gesto.current, Number(e.target.value), value, saltoMaximo);
      const ignorouAgora = gesto.current !== "ignorar" && r.gesto === "ignorar";
      gesto.current = r.gesto;
      if (r.aceitar) onChange?.(e); else if (ignorouAgora) aoIgnorar?.();
    }} />;
}

/** Interruptor acessível (checkbox com aparência de chave). */
export function Interruptor({ marcado, aoMudar, children, descricao, desabilitado }: {
  marcado: boolean; aoMudar(v: boolean): void; children: React.ReactNode; descricao?: React.ReactNode; desabilitado?: boolean;
}) {
  const id = useId();
  return (
    <label className="interruptor">
      <input type="checkbox" role="switch" checked={marcado} disabled={desabilitado} aria-describedby={descricao ? id : undefined}
        onChange={(e) => aoMudar(e.target.checked)} />
      <span className="chave" aria-hidden="true" />
      <span className="interruptor-texto"><strong>{children}</strong>{descricao && <span id={id} className="pequeno muted">{descricao}</span>}</span>
    </label>
  );
}

/** Mini-gráfico de linha. Escala automática; limiares opcionais desenhados como faixas. */
export const Linha = memo(function Linha({ pontos, janelaMs = 180000, min, max, faixas, rotulo, unidade = "", altura = 56, agora, vaoMinimo = 0, lacunaMs = 3000 }: {
  pontos: Ponto[]; janelaMs?: number; min?: number; max?: number; faixas?: { de: number; ate: number; nivel: Nivel }[];
  rotulo: string; unidade?: string; altura?: number; agora: number;
  /** Escala vertical mínima: ruído pequeno não vira onda grande. */ vaoMinimo?: number;
  /** Sem leitura por mais que isto, a linha é interrompida (não inventa rampa entre pontos distantes). */ lacunaMs?: number;
}) {
  const L = 240, A = altura;
  const vis = pontos.filter((p) => p.t >= agora - janelaMs);
  const valores = vis.map((p) => p.v);
  let lo = min ?? (valores.length ? Math.min(...valores) : 0), hi = max ?? (valores.length ? Math.max(...valores) : 1);
  if (hi - lo < vaoMinimo) {
    const meio = (hi + lo) / 2;
    if (min === undefined && max === undefined) { lo = meio - vaoMinimo / 2; hi = meio + vaoMinimo / 2; }
    else if (min !== undefined && max === undefined) hi = lo + vaoMinimo;
    else if (max !== undefined && min === undefined) lo = hi - vaoMinimo;
  }
  const folga = hi === lo ? 1 : (hi - lo) * 0.1;
  const y0 = lo - (min === undefined ? folga : 0), y1 = hi + (max === undefined ? folga : 0);
  const x = (t: number) => ((t - (agora - janelaMs)) / janelaMs) * L;
  const y = (v: number) => A - ((Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0)) * A;
  const segmentos: Ponto[][] = [];
  for (const p of vis) {
    const atual = segmentos.at(-1), ant = atual?.at(-1);
    if (!atual || !ant || p.t - ant.t > lacunaMs) segmentos.push([p]); else atual.push(p);
  }
  const caminho = (s: Ponto[]) => s.map((p, i) => (i ? "L" : "M") + x(p.t).toFixed(1) + " " + y(p.v).toFixed(1)).join(" ");
  const d = segmentos.map(caminho).join(" ");
  const area = segmentos.filter((s) => s.length > 1).map((s) => caminho(s) + ` L${x(s.at(-1)!.t).toFixed(1)} ${A} L${x(s[0].t).toFixed(1)} ${A} Z`).join(" ");
  const ultimo = vis.at(-1);
  return (
    <figure className="grafico" aria-label={`${rotulo}: ${ultimo ? ultimo.v + unidade : "sem dados"}`}>
      <svg viewBox={`0 0 ${L} ${A}`} preserveAspectRatio="none" role="img" aria-hidden="true">
        {faixas?.map((f, i) => {
          const ya = y(Math.min(y1, f.ate)), yb = y(Math.max(y0, f.de));
          return yb > ya ? <rect key={i} x={0} y={ya} width={L} height={yb - ya} className={"faixa-" + f.nivel} /> : null;
        })}
        {area && <path d={area} className="area-linha" />}
        {d && <path d={d} className="traco-linha" vectorEffect="non-scaling-stroke" />}
        {ultimo && <circle cx={x(ultimo.t)} cy={y(ultimo.v)} r={2.6} className="ponto-linha" />}
      </svg>
      {!vis.length && <figcaption className="pequeno muted">Sem dados ainda</figcaption>}
    </figure>
  );
});

/** Barra de posição dentro da faixa, com marca do neutro. */
export function Medidor({ valor, min, max, neutro, rotulo }: { valor: number | null; min: number; max: number; neutro?: number; rotulo: string }) {
  const pct = (v: number) => ((v - min) / Math.max(1, max - min)) * 100;
  return (
    <div className="medidor" role="meter" aria-label={rotulo} aria-valuemin={min} aria-valuemax={max} aria-valuenow={valor ?? undefined}>
      {neutro !== undefined && <i className="medidor-neutro" style={{ left: pct(neutro) + "%" }} />}
      {valor !== null && <i className="medidor-valor" style={{ left: pct(valor) + "%" }} />}
    </div>
  );
}

/** Pose comandada e alvo atuais, a partir das respostas da sessão (ou da leitura do servidor). */
export function usePoses() {
  const sessao = useSessao();
  const { observacao } = useDados();
  return useMemo(() => {
    const comandada: Record<string, number> = {}, alvo: Record<string, number> = {};
    for (const m of observacao?.members || []) {
      for (const [j, v] of Object.entries(m.joints)) {
        const s = sessao.valores(j);
        const c = s.comandado ?? (m.stale ? null : v.commanded), a = s.alvo ?? (m.stale ? null : v.target);
        if (Number.isInteger(c)) comandada[j] = c as number;
        if (Number.isInteger(a)) alvo[j] = a as number;
      }
    }
    return { comandada, alvo };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessao.versao, observacao, sessao]);
}

export function PainelRobo({ selecionada, aoSelecionar, zoomInicial = null, extra }: {
  selecionada?: string | null; aoSelecionar?: (j: string) => void; zoomInicial?: MembroId | null; extra?: React.ReactNode;
}) {
  const sessao = useSessao();
  const { comandada, alvo } = usePoses();
  const [vista, setVista] = useState<Vista>("frente");
  const [zoom, setZoom] = useState<MembroId | null>(zoomInicial);
  useEffect(() => { setZoom(zoomInicial); }, [zoomInicial]);
  const estados = Object.fromEntries(MEMBROS.map((m) => [m, sessao.estado(m)])) as Record<MembroId, EstadoMembro>;
  const semDado = !Object.keys(comandada).length;
  return (
    <section className="cartao painel-robo" aria-label="Robô virtual">
      <div className="painel-robo-barra">
        <div className="segmentado" role="group" aria-label="Vista">
          {(["frente", "esquerda", "direita"] as Vista[]).map((v) => (
            <button key={v} aria-pressed={vista === v} onClick={() => setVista(v)}>{v === "frente" ? "Frente" : v === "esquerda" ? "Lado esq." : "Lado dir."}</button>
          ))}
        </div>
        <div className="segmentado" role="group" aria-label="Zoom por membro">
          <button aria-pressed={zoom === null} onClick={() => setZoom(null)}>Todo</button>
          {MEMBROS.map((m) => <button key={m} aria-pressed={zoom === m} onClick={() => setZoom(m)}>{NOME_MEMBRO[m]}</button>)}
        </div>
      </div>
      <div className="palco">
        <RoboVista faixas={sessao.catalogo?.joints || {}} comandada={comandada} alvo={alvo} estados={estados}
          selecionada={selecionada} aoSelecionar={aoSelecionar} zoom={zoom} vista={vista} />
      </div>
      <div className="legenda">
        <span><i className="amostra" />Posição comandada</span>
        <span><i className="amostra alvo" />Alvo</span>
        <span>{semDado ? "Sem posição comandada: exibindo o neutro salvo, esmaecido." : "Representação. Não é posição medida e não detecta colisão."}</span>
      </div>
      {extra}
    </section>
  );
}

export function Pagina({ titulo, descricao, children, acoes, icone }: {
  titulo: string; descricao?: string; children: React.ReactNode; acoes?: React.ReactNode; icone?: NomeIcone;
}) {
  const grupo = grupoDoIcone(icone);
  return (
    <div className="pagina">
      <header className="cabecalho-pagina">
        <div className="cabecalho-titulo">
          {icone && <span className="cabecalho-icone" aria-hidden="true"><Icone nome={icone} tamanho={22} /></span>}
          <div>
            {grupo && <span className="sobretitulo">{NOME_GRUPO[grupo]} <i aria-hidden="true">/</i> {titulo}</span>}
            <h1>{titulo}</h1>{descricao && <p className="muted">{descricao}</p>}
          </div>
        </div>
        {acoes && <div className="linha">{acoes}</div>}
      </header>
      {children}
    </div>
  );
}

/** Avisos flutuantes (canto inferior). Erros ficam mais tempo e são anunciados como alerta. */
export function Avisos() {
  const { avisos, dispensar } = useDados();
  return (
    <div className="avisos" aria-live="polite">
      {avisos.map((a) => (
        <div key={a.id} className={"toast toast-" + a.tipo} role={a.tipo === "erro" ? "alert" : "status"}>
          <Icone nome={a.tipo === "erro" ? "erro" : a.tipo === "sucesso" ? "check" : "info"} tamanho={18} />
          <span>{a.texto}</span>
          <button className="fantasma-botao icone-botao compacto" aria-label="Dispensar aviso" onClick={() => dispensar(a.id)}><Icone nome="fechar" tamanho={16} /></button>
        </div>
      ))}
    </div>
  );
}

export function graus(v: number | null | undefined) { return Number.isFinite(v) ? `${v}°` : "—"; }

interface PedidoConfirmacao {
  titulo: string; texto: React.ReactNode; confirmar: string; perigo?: "parar" | "desligar";
  /** Exige marcar esta caixa antes de confirmar (ex.: "Estrutura apoiada"). */
  checagem?: string;
}
/** Confirmação no estilo do app, no lugar do window.confirm do navegador. Resolve true/false. */
export function useConfirmacao() {
  const [pedido, setPedido] = useState<(PedidoConfirmacao & { resolver(v: boolean): void }) | null>(null);
  const [marcado, setMarcado] = useState(false);
  const pedir = useCallback((o: PedidoConfirmacao) => new Promise<boolean>((resolver) => { setMarcado(false); setPedido({ ...o, resolver }); }), []);
  const fechar = (v: boolean) => { pedido?.resolver(v); setPedido(null); };
  const dialogo = (
    <Confirmar aberto={!!pedido} titulo={pedido?.titulo || ""} confirmar={pedido?.confirmar || "Confirmar"} perigo={pedido?.perigo}
      podeConfirmar={!pedido?.checagem || marcado} aoCancelar={() => fechar(false)} aoConfirmar={() => fechar(true)}>
      {typeof pedido?.texto === "string" ? <p>{pedido.texto}</p> : pedido?.texto}
      {pedido?.checagem && <label className="check"><input type="checkbox" checked={marcado} onChange={(e) => setMarcado(e.target.checked)} />{pedido.checagem}</label>}
    </Confirmar>
  );
  return [pedir, dialogo] as const;
}

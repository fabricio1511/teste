import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { Expressao, Junta, Observacao, Programa } from "../shared/tipos";
import { leitura } from "../shared/leitura";
import type { Sessao } from "./sessao";
import type { Telemetria } from "./telemetria";
import { api } from "./api";

export interface Aviso { id: number; texto: string; tipo: "info" | "erro" | "sucesso" }
export interface Preferencias { autoRetomar: boolean; monitorContinuo: boolean; trilhoRecolhido: boolean; rampa: boolean; aceleracao: number }
const PREF_PADRAO: Preferencias = { autoRetomar: true, monitorContinuo: true, trilhoRecolhido: false, rampa: true, aceleracao: 30 };
/** Quem controla o robô agora (trava do servidor). */
export interface EstadoControle { dono: "pc" | "celular" | null; nome: string | null; voce: boolean; autorizado: boolean; tomado_pelo_pc: boolean }
const CHAVE_PREF = "robertron.preferencias.v1";

function lerPreferencias(): Preferencias {
  try { return { ...PREF_PADRAO, ...JSON.parse(localStorage.getItem(CHAVE_PREF) || "{}") }; } catch { return PREF_PADRAO; }
}

interface Dados {
  sessao: Sessao;
  telemetria: Telemetria;
  juntas: Junta[];
  porId: Record<string, Junta>;
  revisaoCalibracao: string;
  observacao: Observacao | null;
  servidorOk: boolean;
  expressoes: Expressao[];
  programas: Programa[];
  recarregarExpressoes(): Promise<void>;
  recarregarProgramas(): Promise<void>;
  recarregarCatalogo(): Promise<void>;
  avisar(texto: string, erro?: boolean | "sucesso"): void;
  avisos: Aviso[];
  dispensar(id: number): void;
  /** Compatibilidade: último aviso. */
  aviso: { texto: string; erro: boolean } | null;
  preferencias: Preferencias;
  definirPreferencia<K extends keyof Preferencias>(k: K, v: Preferencias[K]): void;
  controle: EstadoControle | null;
  tomarControle(): Promise<void>;
}

const Contexto = createContext<Dados | null>(null);
const VersaoSessao = createContext(0);
const VersaoTelemetria = createContext(0);

/**
 * Versão que muda no máximo a cada `ms` (primeira mudança imediata, a última nunca se perde).
 * O gerenciador avisa a cada resposta das placas (~22 vezes/s com quatro membros);
 * a tela não precisa redesenhar tudo isso.
 */
function useVersaoLimitada(assinar: (fn: () => void) => () => void, ms: number) {
  const [v, setV] = useState(0);
  useEffect(() => {
    let ultimo = 0, agendado: number | null = null;
    const aplicar = () => { agendado = null; ultimo = performance.now(); setV((x) => x + 1); };
    const cancelar = assinar(() => {
      if (agendado !== null) return;
      const espera = Math.max(0, ms - (performance.now() - ultimo));
      agendado = window.setTimeout(aplicar, espera);
    });
    return () => { cancelar(); if (agendado !== null) clearTimeout(agendado); };
  }, [assinar, ms]);
  return v;
}

const semHorario = (o: Observacao) => JSON.stringify({ ...o, server_time: 0 });

export function ProvedorDados({ sessao, telemetria, juntas, revisao, children }: {
  sessao: Sessao; telemetria: Telemetria; juntas: Junta[]; revisao: string; children: React.ReactNode;
}) {
  const [observacao, setObservacao] = useState<Observacao | null>(null);
  const [servidorOk, setServidorOk] = useState(true);
  const [expressoes, setExpressoes] = useState<Expressao[]>([]);
  const [programas, setProgramas] = useState<Programa[]>([]);
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const [preferencias, setPreferencias] = useState<Preferencias>(lerPreferencias);
  const [controle, setControle] = useState<EstadoControle | null>(null);
  const ultimaObs = useRef("");
  const ultimaLeitura = useRef(Date.now());

  const versaoSessao = useVersaoLimitada(useCallback((fn: () => void) => sessao.assinar(fn), [sessao]), 100);
  const versaoTelemetria = useVersaoLimitada(useCallback((fn: () => void) => telemetria.assinar(fn), [telemetria]), 500);

  // Leitura de acompanhamento (1 s): estado dos membros e latência do servidor.
  useEffect(() => {
    let vivo = true, ocupado = false;
    const ler = async () => {
      if (ocupado) return;
      ocupado = true;
      const inicio = performance.now();
      try {
        const o = await leitura.observar();
        if (!vivo) return;
        telemetria.servidor(performance.now() - inicio);
        ultimaLeitura.current = Date.now();
        const chave = semHorario(o);
        if (chave !== ultimaObs.current) { ultimaObs.current = chave; setObservacao(o); }
      } catch { if (vivo) telemetria.servidor(null); }
      finally { ocupado = false; if (vivo) setServidorOk(Date.now() - ultimaLeitura.current < 4000); }
    };
    ler();
    const a = setInterval(ler, 1000);
    return () => { vivo = false; clearInterval(a); };
  }, [telemetria]);

  // Monitor de dispositivos (2 s). /connections só consulta placas cuja leitura passou de 2 s.
  useEffect(() => {
    if (!preferencias.monitorContinuo) return;
    let vivo = true, ocupado = false;
    const ler = async () => {
      if (ocupado || document.hidden) return;
      ocupado = true;
      try {
        await api("/connections", { prazoMs: 5000 }).catch(() => null);
        const snap = await api("/device-monitor", { prazoMs: 3000 });
        if (vivo) telemetria.monitor(snap);
      } catch { if (vivo) telemetria.monitor(null); }
      finally { ocupado = false; }
    };
    ler();
    const t = setInterval(ler, 2000);
    return () => { vivo = false; clearInterval(t); };
  }, [telemetria, preferencias.monitorContinuo]);

  // Quem controla o robô (1 s): o servidor é quem decide; aqui só mostramos.
  useEffect(() => {
    let vivo = true;
    const ler = () => api<EstadoControle>("/remote/status", { prazoMs: 3000 }).then((c) => { if (vivo) setControle(c); }).catch(() => {});
    ler();
    const t = setInterval(ler, 1000);
    return () => { vivo = false; clearInterval(t); };
  }, []);
  const tomarControle = useCallback(async () => { setControle(await api<EstadoControle>("/remote/lease/take", { method: "POST", body: {} })); }, []);

  useEffect(() => {
    sessao.definirPreferencias({ autoRetomar: preferencias.autoRetomar,
      rampa: preferencias.rampa, aceleracao: preferencias.aceleracao });
    try { localStorage.setItem(CHAVE_PREF, JSON.stringify(preferencias)); } catch { /* sem armazenamento: só nesta janela */ }
  }, [sessao, preferencias]);

  const definirPreferencia = useCallback(<K extends keyof Preferencias>(k: K, v: Preferencias[K]) =>
    setPreferencias((p) => ({ ...p, [k]: v })), []);

  const recarregarExpressoes = useCallback(async () => setExpressoes(await leitura.expressoes()), []);
  const recarregarProgramas = useCallback(async () => setProgramas(await leitura.programas()), []);
  const recarregarCatalogo = useCallback(async () => { await sessao.carregarCatalogo(); }, [sessao]);
  useEffect(() => { recarregarExpressoes().catch(() => {}); recarregarProgramas().catch(() => {}); recarregarCatalogo().catch(() => {}); },
    [recarregarExpressoes, recarregarProgramas, recarregarCatalogo]);

  const contador = useRef(0);
  const dispensar = useCallback((id: number) => setAvisos((l) => l.filter((a) => a.id !== id)), []);
  const avisar = useCallback((texto: string, erro: boolean | "sucesso" = false) => {
    const id = ++contador.current;
    const tipo: Aviso["tipo"] = erro === "sucesso" ? "sucesso" : erro ? "erro" : "info";
    setAvisos((l) => [...l.filter((a) => a.texto !== texto).slice(-3), { id, texto, tipo }]);
    window.setTimeout(() => setAvisos((l) => l.filter((a) => a.id !== id)), tipo === "erro" ? 12000 : 6000);
  }, []);

  const porId = useMemo(() => Object.fromEntries(juntas.map((j) => [j.id, j])), [juntas]);
  const ultimo = avisos.at(-1);
  const valor = useMemo<Dados>(() => ({
    sessao, telemetria, juntas, porId, revisaoCalibracao: revisao, observacao, servidorOk, expressoes, programas,
    recarregarExpressoes, recarregarProgramas, recarregarCatalogo, avisar, avisos, dispensar,
    aviso: ultimo ? { texto: ultimo.texto, erro: ultimo.tipo === "erro" } : null, preferencias, definirPreferencia, controle, tomarControle,
  }), [sessao, telemetria, juntas, porId, revisao, observacao, servidorOk, expressoes, programas, recarregarExpressoes,
    recarregarProgramas, recarregarCatalogo, avisar, avisos, dispensar, ultimo, preferencias, definirPreferencia, controle, tomarControle]);
  return (
    <Contexto.Provider value={valor}>
      <VersaoSessao.Provider value={versaoSessao}>
        <VersaoTelemetria.Provider value={versaoTelemetria}>{children}</VersaoTelemetria.Provider>
      </VersaoSessao.Provider>
    </Contexto.Provider>
  );
}

export function useDados() {
  const d = useContext(Contexto);
  if (!d) throw new Error("Contexto ausente");
  return d;
}

/** Re-renderiza com as mudanças do gerenciador de sessão (no máximo ~10 vezes por segundo). */
export function useSessao() {
  useContext(VersaoSessao);
  return useDados().sessao;
}

/** Re-renderiza com a telemetria (no máximo 2 vezes por segundo). */
export function useTelemetria() {
  useContext(VersaoTelemetria);
  return useDados().telemetria;
}

/** Executa uma ação e mostra o erro, sem repetir nada. */
export function useAcao() {
  const { avisar } = useDados();
  return useCallback(async (fn: () => unknown, ok?: string) => {
    try { await fn(); if (ok) avisar(ok, "sucesso"); return true; }
    catch (e: any) { avisar(e?.message || String(e), true); return false; }
  }, [avisar]);
}

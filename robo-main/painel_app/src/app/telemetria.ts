/**
 * Telemetria por canal de comunicação, só para o operador ver o que acontece.
 * Nada aqui decide movimento: o controle segue no gerenciador de sessão.
 *
 * Fontes:
 *  - cada pedido do app (latência, falhas, sem resposta) — medido em api.ts;
 *  - eventos do gerenciador de sessão (quedas, retomadas, reinícios);
 *  - monitor de dispositivos do servidor (Wi-Fi, tensão, reinícios, PCA) — /device-monitor.
 */
import type { MembroId } from "../shared/tipos";
import { MEMBROS, NOME_MEMBRO } from "../shared/tipos";
import type { Medicao } from "./api";
import type { EventoSessao } from "./sessao";
import { textoReset } from "./sessao";

export type CanalId = MembroId | "servidor";
export const CANAIS: CanalId[] = ["servidor", ...MEMBROS];
export const NOME_CANAL: Record<CanalId, string> = { servidor: "Servidor", ...NOME_MEMBRO };
const DO_MONITOR: Record<string, MembroId> = { cabeca: "cabeca", tronco: "estomago", braco_e: "braco_e", braco_d: "braco_d" };

export type Nivel = "ok" | "atencao" | "critico" | "sem_dado";
/** Limiares de referência para destacar na tela. Não habilitam nem bloqueiam nada. */
export const LIMIARES = {
  latencia: { atencao: 250, critico: 600 },             // o firmware pausa sozinho com ~1 s sem contato
  rssi: { atencao: -67, critico: -75 },                 // dBm
  tensao: { "5v": { atencao: 4750, critico: 4400 }, "3v3": { atencao: 3150, critico: 2950 } } as Record<string, { atencao: number; critico: number }>,
  quedaTensao: 200,                                     // mV, igual ao destaque do servidor
};

export interface Ponto { t: number; v: number }
export interface Estatistica {
  pedidos: number; falhas: number; semResposta: number;
  ultimoOk: number | null; ultimaFalha: { t: number; texto: string } | null;
  latencia: Ponto[]; rssi: Ponto[]; tensao: Ponto[];
  dispositivo: any | null;
}
export interface Evento {
  t: number; canal: CanalId | "geral"; tipo: string; nivel: Nivel; texto: string; origem: "app" | "placa";
}

const LIMITE_PONTOS = 300, LIMITE_EVENTOS = 400;
const empurrar = (lista: Ponto[], p: Ponto) => { lista.push(p); if (lista.length > LIMITE_PONTOS) lista.splice(0, lista.length - LIMITE_PONTOS); };

export function canalDoCaminho(caminho: string): CanalId {
  if (caminho.startsWith("/arms/e")) return "braco_e";
  if (caminho.startsWith("/arms/d")) return "braco_d";
  if (caminho.startsWith("/trunk")) return "estomago";
  if (caminho.startsWith("/hardware") || caminho.startsWith("/presets/")) return "cabeca";
  return "servidor";
}

export function nivelLatencia(ms: number | undefined): Nivel {
  if (!Number.isFinite(ms)) return "sem_dado";
  return ms! >= LIMIARES.latencia.critico ? "critico" : ms! >= LIMIARES.latencia.atencao ? "atencao" : "ok";
}
export function nivelRssi(dbm: number | null | undefined): Nivel {
  if (!Number.isFinite(dbm)) return "sem_dado";
  return dbm! < LIMIARES.rssi.critico ? "critico" : dbm! < LIMIARES.rssi.atencao ? "atencao" : "ok";
}
export function nivelTensao(mv: number | null | undefined, linha?: string): Nivel {
  const l = linha && LIMIARES.tensao[linha];
  if (!Number.isFinite(mv) || !l) return "sem_dado";
  return mv! < l.critico ? "critico" : mv! < l.atencao ? "atencao" : "ok";
}
export const piorNivel = (...n: Nivel[]): Nivel =>
  n.includes("critico") ? "critico" : n.includes("atencao") ? "atencao" : n.includes("ok") ? "ok" : "sem_dado";

export class Telemetria {
  readonly canais = Object.fromEntries(CANAIS.map((c) => [c, {
    pedidos: 0, falhas: 0, semResposta: 0, ultimoOk: null, ultimaFalha: null, latencia: [], rssi: [], tensao: [], dispositivo: null,
  } as Estatistica])) as Record<CanalId, Estatistica>;
  eventos: Evento[] = [];
  monitorOk: boolean | null = null;
  versao = 0;
  private ouvintes = new Set<() => void>();
  private vistos = new Set<string>();
  private ultimoReinicio: Partial<Record<MembroId, number>> = {};

  constructor(private agora: () => number = () => Date.now()) {}

  assinar(fn: () => void) { this.ouvintes.add(fn); return () => { this.ouvintes.delete(fn); }; }
  private mudou() { this.versao++; this.ouvintes.forEach((f) => f()); }

  private evento(e: Omit<Evento, "t"> & { t?: number }) {
    this.eventos.push({ t: e.t ?? this.agora(), ...e } as Evento);
    if (this.eventos.length > LIMITE_EVENTOS) this.eventos.splice(0, this.eventos.length - LIMITE_EVENTOS);
  }

  /** Um pedido do app terminou (ok ou não). */
  pedido(m: Medicao) {
    const canal = canalDoCaminho(m.caminho), c = this.canais[canal], t = this.agora();
    c.pedidos++;
    if (m.ok) { c.ultimoOk = t; empurrar(c.latencia, { t, v: Math.round(m.ms) }); }
    else {
      c.falhas++;
      if (m.status === 0 || m.status === 503) c.semResposta++;
      c.ultimaFalha = { t, texto: (m.status ? `HTTP ${m.status}: ` : "") + (m.erro || "falha") };
      // Consultas de leitura repetidas não inundam a linha do tempo; comandos sempre entram.
      if (m.metodo !== "GET") this.evento({ canal, tipo: m.status === 0 || m.status === 503 ? "sem_resposta" : "recusado",
        nivel: m.status === 0 || m.status === 503 ? "critico" : "atencao", texto: `${m.caminho}: ${c.ultimaFalha.texto}`, origem: "app" });
    }
    this.mudou();
  }

  /** Leitura periódica do servidor (/observe) para medir a latência do próprio servidor. */
  servidor(ms: number | null) {
    const c = this.canais.servidor, t = this.agora();
    if (ms === null) {
      if (c.ultimoOk !== null && (!c.ultimaFalha || c.ultimaFalha.t < c.ultimoOk))
        this.evento({ canal: "servidor", tipo: "sem_resposta", nivel: "critico", texto: "Servidor sem resposta.", origem: "app" });
      c.falhas++; c.semResposta++; c.ultimaFalha = { t, texto: "sem resposta" };
    } else {
      if (c.ultimaFalha && c.ultimoOk !== null && c.ultimaFalha.t > c.ultimoOk)
        this.evento({ canal: "servidor", tipo: "voltou", nivel: "ok", texto: "Servidor voltou a responder.", origem: "app" });
      c.pedidos++; c.ultimoOk = t; empurrar(c.latencia, { t, v: Math.round(ms) });
    }
    this.mudou();
  }

  /** Evento do gerenciador de sessão. */
  sessao(e: EventoSessao) {
    const nivel: Nivel = e.tipo === "retomado" || e.tipo === "liberado" ? "ok"
      : e.tipo === "reinicio" || e.tipo === "retomada_falhou" || e.tipo === "queda" ? "critico" : "atencao";
    this.evento({ canal: e.membro ?? "geral", tipo: e.tipo, nivel, texto: e.texto, origem: "app" });
    this.mudou();
  }

  /** Leitura do monitor de dispositivos do servidor. */
  monitor(snap: { now: number; devices: Record<string, any>; events: any[] } | null) {
    if (!snap) { this.monitorOk = false; this.mudou(); return; }
    this.monitorOk = true;
    const t = this.agora();
    for (const [chave, d] of Object.entries(snap.devices || {})) {
      const id = DO_MONITOR[chave];
      if (!id) continue;
      const c = this.canais[id];
      c.dispositivo = d;
      if (d.state === "connected") {
        if (Number.isFinite(d.rssi)) empurrar(c.rssi, { t, v: d.rssi });
        if (Number.isFinite(d.supply?.current_mv)) empurrar(c.tensao, { t, v: d.supply.current_mv });
      }
    }
    for (const ev of snap.events || []) {
      const chave = `${ev.at}|${ev.member}|${ev.kind}|${ev.value ?? ""}|${ev.new ?? ""}|${ev.millivolts ?? ""}`;
      if (this.vistos.has(chave)) continue;
      this.vistos.add(chave);
      const id = DO_MONITOR[ev.member];
      if (!id) continue;
      const tEv = Math.round(ev.at * 1000) - Math.round(snap.now * 1000) + t;   // relógio do servidor → local
      this.traduzir(id, ev, tEv);
    }
    if (this.vistos.size > 4000) this.vistos = new Set([...this.vistos].slice(-2000));
    this.mudou();
  }

  private traduzir(id: MembroId, ev: any, t: number) {
    const nome = NOME_MEMBRO[id];
    if (ev.kind === "connection") {
      const ok = ev.value === "connected";
      this.evento({ t, canal: id, tipo: ok ? "conectada" : "sem_resposta", nivel: ok ? "ok" : "critico", origem: "placa",
        texto: ok ? `${nome}: placa respondeu.` : `${nome}: ${ev.value === "unavailable" ? "placa sem resposta" : ev.value}.` });
    } else if (ev.kind === "reboot") {
      const motivo = textoReset(ev.reset_reason);
      const antes = ev.previous_supply?.boot_min_mv;
      const tensao = Number.isFinite(antes) ? ` Menor tensão antes do reinício: ${(antes / 1000).toFixed(2)} V (${ev.previous_supply.rail}).` : "";
      const eletrico = ev.reset_reason === 9 || ev.reset_reason === 14;
      this.evento({ t, canal: id, tipo: "reinicio", nivel: "critico", origem: "placa",
        texto: `${nome}: a placa reiniciou${motivo ? " — " + motivo : ""}.${tensao}${eletrico ? " Verifique a fonte e os cabos de alimentação deste membro." : ""}` });
      this.ultimoReinicio[id] = t;
      const juntos = MEMBROS.filter((m) => m !== id && Math.abs((this.ultimoReinicio[m] ?? -1e12) - t) <= 3000);
      if (juntos.length)
        this.evento({ t, canal: "geral", tipo: "reinicio_simultaneo", nivel: "critico", origem: "placa",
          texto: `${[nome, ...juntos.map((m) => NOME_MEMBRO[m])].join(" e ")} reiniciaram juntos: provável queda na alimentação comum (fonte, cabo ou conector compartilhado).` });
    } else if (ev.kind === "supply_drop") {
      this.evento({ t, canal: id, tipo: "queda_tensao", nivel: "critico", origem: "placa",
        texto: `${nome}: queda de ${ev.millivolts} mV na linha ${ev.rail} (mínima ${(ev.boot_min_mv / 1000).toFixed(2)} V, agora ${(ev.current_mv / 1000).toFixed(2)} V).` });
    } else if (ev.kind === "control") {
      const motivo = ev.reason && ev.reason !== "nenhum" ? ` (${ev.reason.replaceAll("_", " ")})` : "";
      const texto = ev.pca_fault ? "falha da PCA registrada" : ev.active ? "controle ativo" : ev.paused ? "pausada" + motivo : "parada" + motivo;
      this.evento({ t, canal: id, tipo: ev.pca_fault ? "falha_pca" : "controle",
        nivel: ev.pca_fault || /perda_/.test(ev.reason || "") ? "critico" : "ok", origem: "placa", texto: `${nome}: ${texto}.` });
    }
  }

  latenciaAtual(c: CanalId) { const l = this.canais[c].latencia; return l.length ? l[l.length - 1].v : undefined; }
  latenciaMedia(c: CanalId, janelaMs = 10000) {
    const desde = this.agora() - janelaMs, l = this.canais[c].latencia.filter((p) => p.t >= desde);
    return l.length ? Math.round(l.reduce((s, p) => s + p.v, 0) / l.length) : undefined;
  }

  /** Nível geral do canal, para o cartão e a barra superior. */
  nivel(c: CanalId): Nivel {
    const e = this.canais[c], d = e.dispositivo, t = this.agora();
    const falhaRecente = e.ultimaFalha && t - e.ultimaFalha.t < 5000 && (!e.ultimoOk || e.ultimaFalha.t > e.ultimoOk);
    if (c === "servidor") return falhaRecente ? "critico" : nivelLatencia(this.latenciaMedia(c, 5000));
    if (d && d.state !== "connected" && d.state !== "not_checked" && d.state !== "not_configured") return "critico";
    if (d?.pca_fault) return "critico";
    return piorNivel(falhaRecente ? "critico" : "sem_dado", nivelLatencia(this.latenciaMedia(c, 5000)),
      d?.state === "connected" ? nivelRssi(d.rssi) : "sem_dado",
      d?.state === "connected" ? nivelTensao(d.supply?.current_mv, d.supply?.rail) : "sem_dado",
      d?.state === "connected" ? nivelTensao(d.supply?.boot_min_mv, d.supply?.rail) === "critico" ? "atencao" : "sem_dado" : "sem_dado");
  }

  exportarJson() {
    return JSON.stringify({ exportado_em: new Date(this.agora()).toISOString(), limiares: LIMIARES,
      canais: this.canais, eventos: this.eventos }, null, 2);
  }
  exportarCsv() {
    const linhas = [["horario", "canal", "tipo", "nivel", "origem", "texto"].join(";")];
    for (const e of this.eventos) linhas.push([new Date(e.t).toISOString(), e.canal, e.tipo, e.nivel, e.origem,
      `"${e.texto.replaceAll('"', '""')}"`].join(";"));
    return "﻿" + linhas.join("\r\n");
  }
}

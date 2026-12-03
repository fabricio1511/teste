import { beforeEach, describe, expect, it } from "vitest";
import { INTERVALO_CONTATO_MS, Sessao, type Relogio, type Transporte } from "../src/app/sessao";
import type { MembroId } from "../src/shared/tipos";

const JUNTAS: Record<MembroId, string[]> = {
  cabeca: ["cabeca.olho_d_h", "cabeca.mandibula"],
  braco_e: ["braco_e.mindinho", "braco_e.punho"],
  braco_d: ["braco_d.mindinho", "braco_d.punho"],
  estomago: ["estomago.lateral_d", "estomago.rotacao", "estomago.frente_d", "estomago.frente_e"],
};
const FAIXA = { min: 10, max: 170, rest: 90, initial: 90 };

class RelogioFalso implements Relogio {
  t = 1000; fila: { quando: number; fn: () => void; id: number }[] = []; n = 0; escondido = false;
  agora() { return this.t; }
  agendar(fn: () => void, ms: number) { const id = ++this.n; this.fila.push({ quando: this.t + ms, fn, id }); return id; }
  cancelar(id: unknown) { this.fila = this.fila.filter((x) => x.id !== id); }
  oculto() { return this.escondido; }
  async avancar(ms: number) {
    const fim = this.t + ms;
    for (;;) {
      this.fila.sort((a, b) => a.quando - b.quando);
      const p = this.fila[0];
      if (!p || p.quando > fim) break;
      this.fila.shift(); this.t = p.quando; p.fn();
      await espera();
    }
    this.t = fim; await espera();
  }
}
const espera = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };

class PlacaFalsa {
  boot = 42; sessao = 0; armado = false; ativa = false; pausada = false; ultimo = 0; motivo = "manutencao"; resetReason = 1;
  /** Anda como o firmware: a cada rodada (~180 ms) avança no máximo speed × 0,18 s. */
  gradual = false;
  pos: Record<string, number> = {}; alvo: Record<string, number> = {};
  constructor(public id: MembroId) {}
  estado() {
    const comum = { state: "connected", boot_id: this.boot, ultimo_comando: this.ultimo, reset_reason: this.resetReason,
      seguranca: { contato: true, wifi: true, prazo: true } };
    if (this.id === "cabeca") {
      const k = (o: Record<string, number>) => Object.fromEntries(Object.entries(o).map(([j, v]) => [j.split(".")[1], v]));
      return { head: { ...comum, firmware: "V5.30-HORIZONTAL9-2026-11-24", sessao_pwm: this.sessao, atuadores_habilitados: this.armado,
        pca_inicializada: this.armado, mandibula_protecao: { motivo: this.motivo },
        unificado: { api: 7, ativo: this.ativa, pausado: this.pausada, posicoes: k(this.pos), alvos: k(this.alvo),
          mapa: { pescoco_v: { canal_pca: 10, calibrado: true, habilitado: true } } } },
        can_enable_all: true, can_disable_all_pwm: true };
    }
    const eixos = JUNTAS[this.id].map((j) => ({ atual_comandado: this.pos[j] ?? -1, destino: this.alvo[j] ?? -1, limite_min: 10, limite_max: 170 }));
    const chave = this.id === "estomago" ? "trunk" : "arm";
    return { [chave]: { ...comum, firmware: "V-teste", sessao: this.sessao, armado: this.armado, ativa: this.ativa, pausada: this.pausada,
      motivo: this.motivo, pca_online: this.armado, eixos },
      axes: JUNTAS[this.id].map((joint, id) => ({ id, joint })), can_control: true, standard_mode: true, speed_min: 0 };
  }
  /** O firmware pausa sozinho quando fica sem contato (Wi-Fi caiu). */
  perderContato() { if (this.armado) { this.ativa = false; this.pausada = true; this.motivo = "perda_contato"; this.alvo = { ...this.pos }; } }
  reiniciar() { this.boot++; this.sessao = 0; this.armado = this.ativa = this.pausada = false; this.motivo = "manutencao"; this.resetReason = 9; }
  comando(c: any) {
    if (c.boot !== this.boot || c.session !== this.sessao) throw Object.assign(new Error("Boot/sessao mudou"), { status: 409 });
    if (c.action === "habilitar" || c.action === "retomar") {
      if (!c.confirmed) throw Object.assign(new Error("Conferencia"), { status: 409 });
      if (c.resume_command !== undefined && (c.resume_command !== this.ultimo || !this.pausada))
        throw Object.assign(new Error("A pausa do membro mudou; libere manualmente."), { status: 409 });
      this.armado = this.ativa = true; this.pausada = false; this.sessao++; this.motivo = "nenhum";
      for (const j of JUNTAS[this.id]) { this.pos[j] ??= 90; this.alvo[j] = this.pos[j]; }
    } else if (c.action === "alvos" || (c.action === "contato" && this.gradual && this.ativa)) {
      for (const [k, v] of Object.entries((c.targets || {}) as Record<string, number>)) {
        const j = this.id === "cabeca" ? "cabeca." + k : JUNTAS[this.id][Number(k)];
        this.alvo[j] = v; if (!this.gradual) this.pos[j] = v;
      }
      if (this.gradual) for (const j of Object.keys(this.alvo)) {
        const d = this.alvo[j] - this.pos[j], passo = c.speed * 0.18;
        this.pos[j] = Math.abs(d) <= passo ? this.alvo[j] : Math.round(this.pos[j] + Math.sign(d) * passo);
      }
    } else if (c.action === "contato" && !this.ativa) {
      throw Object.assign(new Error(this.motivo), { status: 409 });
    } else if (c.action === "parar") { this.ativa = false; this.pausada = true; this.motivo = "parada_manual"; this.alvo = { ...this.pos }; }
    else if (c.action === "desabilitar_pwm") { this.armado = this.ativa = this.pausada = false; this.pos = {}; this.alvo = {}; }
    this.ultimo++;
    return this.estado();
  }
}

class Backend implements Transporte {
  placas = Object.fromEntries((["cabeca", "braco_e", "braco_d", "estomago"] as MembroId[]).map((m) => [m, new PlacaFalsa(m)])) as Record<MembroId, PlacaFalsa>;
  enviados: { caminho: string; corpo: any; cab?: Record<string, string> }[] = [];
  emVoo = new Map<string, number>(); maxEmVoo = 0;
  falhar: string | null = null;
  /** Sem Wi-Fi: consulta volta "unavailable" e comandos dão 503, como o servidor real. */
  semRede = new Set<MembroId>();
  revisao = 7;
  segurar: ((ok: () => void) => void) | null = null;
  /** Liberação/retomada lenta só neste membro (ex.: a cabeça inicializando a PCA). */
  lento: { membro: MembroId; ms: number } | null = null;
  async get(caminho: string) {
    expect(caminho).toBe("/control/catalog");
    return { revision: this.revisao, joints: Object.fromEntries(Object.values(JUNTAS).flat().map((j) => [j, FAIXA])) };
  }
  cair(m: MembroId) { this.semRede.add(m); this.placas[m].perderContato(); }
  async post(caminho: string, corpo: any = {}, cab?: Record<string, string>) {
    this.enviados.push({ caminho, corpo: structuredClone(corpo), cab });
    const membro: MembroId = caminho.includes("/arms/e") ? "braco_e" : caminho.includes("/arms/d") ? "braco_d"
      : caminho.includes("/trunk") ? "estomago" : "cabeca";
    const chave = membro === "cabeca" ? "head" : membro === "estomago" ? "trunk" : "arm";
    if (caminho.endsWith("/connect")) return this.semRede.has(membro) ? { [chave]: { state: "unavailable" } } : this.placas[membro].estado();
    if (this.semRede.has(membro)) throw Object.assign(new Error("Placa sem resposta"), { status: 503 });
    const n = (this.emVoo.get(membro) || 0) + 1; this.emVoo.set(membro, n); this.maxEmVoo = Math.max(this.maxEmVoo, n);
    try {
      if (this.segurar) await new Promise<void>((ok) => this.segurar!(ok));
      if (this.lento?.membro === membro && (corpo.action === "habilitar" || corpo.action === "retomar"))
        await new Promise<void>((ok) => rel.agendar(ok, this.lento!.ms));
      if (this.falhar === membro) throw Object.assign(new Error("Comando sem confirmacao"), { status: 503 });
      if (caminho.startsWith("/presets/")) return this.placas.cabeca.comando({ ...corpo, targets: { olho_d_h: 100 } });
      return this.placas[membro].comando(corpo);
    } finally { this.emVoo.set(membro, (this.emVoo.get(membro) || 1) - 1); }
  }
  controles(acao?: string) { return this.enviados.filter((e) => !e.caminho.endsWith("/connect") && (!acao || e.corpo.action === acao)); }
}

let rel: RelogioFalso, be: Backend, s: Sessao;
const todos: MembroId[] = ["cabeca", "braco_e", "braco_d", "estomago"];
beforeEach(() => { rel = new RelogioFalso(); be = new Backend(); s = new Sessao(be, rel); });

describe("conectar e liberar", () => {
  it("conectar só consulta", async () => {
    await s.conectar();
    expect(be.controles()).toEqual([]);
    expect(todos.map((m) => s.estado(m))).toEqual(["consultado", "consultado", "consultado", "consultado"]);
  });

  it("liberar exige confirmação e envia o mesmo corpo do painel atual", async () => {
    await expect(s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: false })).rejects.toThrow(/Confirme/);
    expect(be.enviados).toEqual([]);
    await s.liberar(todos, { duracao: 30, velocidade: 0, confirmado: true });
    const h = be.controles("habilitar");
    expect(h.length).toBe(4);
    expect(h.find((e) => e.caminho === "/trunk/control")!.corpo)
      .toEqual({ action: "habilitar", boot: 42, session: 0, speed: 0, duration: 30, confirmed: true });
    expect(todos.map((m) => s.estado(m)).every((e) => e === "liberado")).toBe(true);
  });

  it("tempo de liberação fora da lista é recusado", async () => {
    await expect(s.liberar(todos, { duracao: 45, velocidade: 10, confirmado: true })).rejects.toThrow(/inválido/);
  });
});

describe("liberação sem cascata", () => {
  it("os quatro membros liberam juntos (nenhum espera o outro) e cada um já fica em contato", async () => {
    const p = s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    for (let i = 0; i < 20; i++) await espera();
    const habilitar = be.controles().filter((e) => ["habilitar", "retomar"].includes(e.corpo.action)).map((e) => e.caminho).sort();
    expect(habilitar).toEqual(["/arms/d/control", "/arms/e/control", "/hardware/head/unified", "/trunk/control"]);
    await p;
    expect(s.ativos.size).toBe(4);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(new Set(be.controles("contato").map((e) => e.caminho)).size).toBe(4);
  });

  it("falhou um membro: o grupo pausa", async () => {
    be.falhar = "braco_d";
    await expect(s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true })).resolves.toBe(false);
    expect(s.ativos.size).toBe(0);
    expect(be.controles("parar").map((e) => e.caminho)).toContain("/trunk/control");
  });

  it("prévia: membro pausado retoma onde está; recém-ligado vai às posições iniciais", async () => {
    await s.consultar();
    expect(s.previaLiberacao(["cabeca", "estomago"]).map((x) => [x.id, x.retoma])).toEqual([["cabeca", false], ["estomago", false]]);
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await s.parar();
    await s.consultar();
    expect(s.previaLiberacao(["estomago"])[0].retoma).toBe(true);
  });
});

describe("contato", () => {
  it("cada membro tem uma fila: nunca dois comandos ao mesmo tempo, a cada 180 ms", async () => {
    s.definirPreferencias({ rampa: false });
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.enviados = [];
    await rel.avancar(INTERVALO_CONTATO_MS * 5 + 1);
    const contatos = be.controles("contato").filter((e) => e.caminho === "/trunk/control");
    expect(contatos.length).toBe(6);
    expect(contatos[0].corpo).toEqual({ action: "contato", boot: 42, session: 1, speed: 10, duration: 60, targets: {} });
    expect(be.maxEmVoo).toBe(1);
  });

  it("membro lento não atrasa o contato dos outros", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.enviados = [];
    const presos: (() => void)[] = [];
    be.segurar = (ok) => { if (be.enviados.at(-1)!.caminho === "/arms/e/control") presos.push(ok); else ok(); };
    await rel.avancar(INTERVALO_CONTATO_MS * 4 + 1);
    expect(be.controles().filter((e) => e.caminho === "/arms/e/control").length).toBe(1);
    expect(be.controles().filter((e) => e.caminho === "/trunk/control").length).toBeGreaterThanOrEqual(4);
    be.segurar = null; presos.forEach((f) => f());
  });

  it("alvo vai no próximo contato; fora do limite é recusado sem enviar", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    expect(() => s.pedir("braco_e.punho", 171)).toThrow(/fora do limite/);
    s.pedir("braco_e.punho", 120);
    be.enviados = [];
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(be.controles("alvos")[0].corpo.targets).toEqual({ 1: 120 });
  });
});

describe("falhas", () => {
  it("comando sem confirmação não é repetido, fica incerto e pausa os outros", async () => {
    s.definirPreferencias({ autoRetomar: false });
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.falhar = "braco_d"; be.enviados = [];
    await rel.avancar(INTERVALO_CONTATO_MS * 6);
    const doBraco = be.controles().filter((e) => e.caminho === "/arms/d/control");
    expect(doBraco.filter((e) => e.corpo.action === "contato").length).toBe(1);
    expect(s.estado("braco_d")).toBe("incerto");
    expect(be.controles("parar").map((e) => e.caminho).sort()).toEqual(["/arms/d/control", "/arms/e/control", "/hardware/head/unified", "/trunk/control"]);
    expect(s.ativos.size).toBe(0);
    expect(s.mensagem).toMatch(/sem confirmação em 1/);
  });

  it("reinício da placa pausa o grupo", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.placas.estomago.boot = 99;
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.ativos.size).toBe(0);
  });

  it("janela oculta pausa e nada retoma sozinho", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    const doc = new EventTarget() as any; doc.hidden = false;
    s.observarJanela(new EventTarget() as any, doc);
    doc.hidden = true; doc.dispatchEvent(new Event("visibilitychange"));
    await espera();
    expect(be.controles("parar").length).toBe(4);
    be.enviados = [];
    await rel.avancar(5000);
    expect(be.controles()).toEqual([]);
  });
});

describe("pausar e desligar são diferentes", () => {
  it("pausar envia parar; desligar exige confirmação e envia desabilitar_pwm", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    await s.parar();
    expect(be.controles("parar").length).toBe(4);
    expect(be.controles("desabilitar_pwm").length).toBe(0);
    expect(s.estado("estomago")).toBe("pausado");
    await expect(s.desligar(todos, false)).rejects.toThrow(/Confirme/);
    await s.desligar(todos, true);
    expect(be.controles("desabilitar_pwm").map((e) => e.corpo.confirmed)).toEqual([true, true, true, true]);
    expect(s.estado("estomago")).toBe("consultado");
  });
});

describe("expressões, poses e câmera", () => {
  it("expressão segue pela fila da cabeça", async () => {
    s.definirPreferencias({ rampa: false });
    await s.liberar(["cabeca"], { duracao: 60, velocidade: 10, confirmado: true });
    s.executarExpressao("piscar");
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    const e = be.enviados.find((x) => x.caminho === "/presets/piscar/execute")!;
    expect(e.corpo).toEqual({ action: "alvos", targets: {}, boot: 42, session: 1, speed: 10, duration: 60 });
  });

  it("sequência só avança quando a posição comandada confere", async () => {
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    const p1 = { id: "a", kind: "pose" as const, name: "A", targets: { "estomago.rotacao": 50 } };
    const p2 = { id: "b", kind: "pose" as const, name: "B", targets: { "estomago.rotacao": 60 } };
    s.executarPrograma({ id: "s", kind: "sequence", name: "S", steps: ["a", "b"], settle_ms: 500 }, [p1, p2]);
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.execucao?.indice).toBe(0);
    await rel.avancar(800);
    expect(s.mensagem).toMatch(/2\/2|confirmadas/);
    await rel.avancar(800);
    expect(s.execucao).toBeNull();
    expect(be.placas.estomago.alvo["estomago.rotacao"]).toBe(60);
  });

  it("sem cascata: todas as articulações da pose saem juntas, inclusive a elevação frontal", async () => {
    s.definirPreferencias({ rampa: false });
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.placas.estomago.gradual = true;                      // o tronco anda aos poucos, como o firmware
    const pose = { id: "p", kind: "pose" as const, name: "Duble",
      targets: { "estomago.frente_d": 60, "estomago.rotacao": 120, "braco_e.mindinho": 150, "braco_d.mindinho": 110, "cabeca.olho_d_h": 100 } };
    s.executarPrograma(pose, [pose]);
    expect(s.mensagem).toMatch(/Executando 1\/1 · Duble$/);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    // Na primeira rodada todas as placas já receberam os alvos; a elevação frontal ainda está a caminho.
    expect(be.placas.estomago.alvo["estomago.frente_d"]).toBe(60);
    expect(be.placas.estomago.pos["estomago.frente_d"]).toBeGreaterThan(60);
    expect(be.placas.estomago.alvo["estomago.rotacao"]).toBe(120);
    expect(be.placas.braco_e.alvo["braco_e.mindinho"]).toBe(150);
    expect(be.placas.braco_d.alvo["braco_d.mindinho"]).toBe(110);
    expect(be.placas.cabeca.alvo["cabeca.olho_d_h"]).toBe(100);
    await rel.avancar(6000);
    expect(s.execucao).toBeNull();
    expect(s.mensagem).toMatch(/confirmadas/);
  });

  it("câmera envia o cabeçalho da revisão e pausa após 400 ms sem rastreamento", async () => {
    s.definirPreferencias({ rampa: false });
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    s.iniciarCamera({ "estomago.rotacao": { min: 10, max: 170 } }, 7, 5);
    s.quadroCamera({ "estomago.rotacao": 1 });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    const a = be.controles("alvos")[0];
    expect(a.cab).toEqual({ "X-Robertao-Camera-Revision": "7" });
    expect(a.corpo.speed).toBe(5);
    await rel.avancar(500);
    expect(s.ativos.size).toBe(0);
    expect(s.mensagem).toMatch(/perda de rastreamento/);
  });

  it("captura só a posição comandada confirmada", async () => {
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    s.pedir("estomago.rotacao", 70);
    expect(() => s.capturarPose()).toThrow(/Aguarde/);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(s.capturarPose()).toEqual({ "estomago.lateral_d": 90, "estomago.rotacao": 70, "estomago.frente_d": 90, "estomago.frente_e": 90 });
  });
});

describe("salvar a posição atual com contato em andamento", () => {
  it("rodada de contato em voo não bloqueia salvar; alvo ainda sem resposta bloqueia", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS * 2 + 1);
    const presos: (() => void)[] = [];
    be.segurar = (ok) => presos.push(ok);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(presos.length).toBeGreaterThan(0);
    expect(Object.keys(s.capturarPose())).toHaveLength(Object.values(JUNTAS).flat().length);
    be.segurar = null; presos.splice(0).forEach((f) => f());
    for (let i = 0; i < 20; i++) await espera();
    s.pedir("estomago.rotacao", 70);
    be.segurar = (ok) => presos.push(ok);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(() => s.capturarPose()).toThrow(/Aguarde/);
    be.segurar = null; presos.splice(0).forEach((f) => f());
    for (let i = 0; i < 20; i++) await espera();
    expect(s.capturarPose()["estomago.rotacao"]).toBe(70);
  });
});

describe("prévia antes de executar", () => {
  it("lista só o que se move, maiores deslocamentos primeiro, sem enviar nada", async () => {
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.enviados = [];
    expect(s.previaMovimento({ "estomago.rotacao": 70, "estomago.lateral_d": 90, "estomago.frente_d": 150 })).toEqual([
      { junta: "estomago.frente_d", de: 90, para: 150, delta: 60 },
      { junta: "estomago.rotacao", de: 90, para: 70, delta: -20 },
    ]);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    expect(be.controles().every((e) => !Object.keys(e.corpo.targets || {}).length)).toBe(true);
  });
});

describe("fechar a janela", () => {
  it("pausa sem esperar o contato em voo e marca o pedido para ser entregue mesmo fechando", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    const manter: boolean[] = [];
    const original = be.post.bind(be);
    be.post = async (c: string, corpo?: any, cab?: Record<string, string>, k?: boolean) => { if (corpo?.action === "parar") manter.push(!!k); return original(c, corpo, cab); };
    be.segurar = () => {};  // contato em voo que nunca responde
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.segurar = null;
    const janela = new EventTarget() as any;
    s.observarJanela(janela, new EventTarget() as any);
    janela.dispatchEvent(new Event("pagehide"));
    await espera();
    expect(manter).toEqual([true, true, true, true]);
  });
});

describe("retomada automática após queda de conexão", () => {
  const retomadas = () => be.controles().filter((e) => e.corpo.resume_command !== undefined);

  it("queda no meio de uma pose: depois de retomar, a pose continua do mesmo passo (não fica travada)", async () => {
    s.definirPreferencias({ rampa: false });
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.placas.braco_e.gradual = true;
    const pose = { id: "p", kind: "pose" as const, name: "Longa", targets: { "braco_e.mindinho": 150, "cabeca.olho_d_h": 100 } };
    s.executarPrograma(pose, [pose]);
    await rel.avancar(INTERVALO_CONTATO_MS * 3);
    expect(be.placas.braco_e.pos["braco_e.mindinho"]).toBeLessThan(150);
    be.cair("braco_e");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.execucao).toBeNull();
    expect(s.retomada?.execucao?.poses[0].name).toBe("Longa");
    be.semRede.delete("braco_e");
    await rel.avancar(1100);
    expect(s.retomada).toBeNull();
    expect(s.mensagem).toMatch(/Continuando "Longa"/);
    await rel.avancar(10000);
    expect(be.placas.braco_e.pos["braco_e.mindinho"]).toBe(150);
    expect(be.placas.cabeca.alvo["cabeca.olho_d_h"]).toBe(100);
    expect(s.execucao).toBeNull();
    expect(s.mensagem).toMatch(/confirmadas/);
  });

  it("sem retomada automática, a pausa avisa que a pose foi interrompida", async () => {
    s.definirPreferencias({ autoRetomar: false, rampa: false });
    await s.liberar(["braco_e"], { duracao: 60, velocidade: 10, confirmado: true });
    be.placas.braco_e.gradual = true;
    const pose = { id: "p", kind: "pose" as const, name: "Aceno", targets: { "braco_e.mindinho": 150 } };
    s.executarPrograma(pose, [pose]);
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    be.cair("braco_e");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.mensagem).toMatch(/"Aceno" foi interrompida/);
  });

  it("Wi-Fi cai num braço: pausa o grupo, espera voltar e retoma a mesma sessão na posição atual", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    s.pedir("braco_d.punho", 120);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.cair("braco_d");
    const ultimoNaQueda = be.placas.braco_d.ultimo;
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.ativos.size).toBe(0);
    expect(s.retomada).not.toBeNull();
    expect(s.estado("braco_d")).toBe("incerto");
    await rel.avancar(1100);                     // ainda sem rede: só consulta, nada é enviado
    expect(retomadas()).toEqual([]);
    expect(s.mensagem).toMatch(/Aguardando Braço direito/);
    be.semRede.delete("braco_d");
    await rel.avancar(1100);
    const r = retomadas();
    expect(r.map((e) => e.caminho).sort()).toEqual(["/arms/d/control", "/arms/e/control", "/hardware/head/unified", "/trunk/control"]);
    for (const e of r) {
      expect(e.cab).toEqual({ "X-Robertao-Camera-Revision": "7" });
      expect(e.corpo.confirmed).toBe(true);
      expect(e.corpo.targets).toBeUndefined();
      expect(e.corpo.action).toBe(e.caminho === "/hardware/head/unified" ? "retomar" : "habilitar");
    }
    expect(r.find((e) => e.caminho === "/arms/d/control")!.corpo.resume_command).toBe(ultimoNaQueda);
    // O contato que falhou durante a queda não é reenviado como alvo: só a retomada, depois contato novo.
    expect(be.controles("alvos").filter((e) => e.caminho === "/arms/d/control").length).toBe(1);
    expect(s.ativos.size).toBe(4);
    expect(s.retomada).toBeNull();
    expect(be.placas.braco_d.pos["braco_d.punho"]).toBe(120);   // não voltou aos iniciais
    expect(s.mensagem).toMatch(/Conexão restabelecida/);
    be.enviados = [];
    await rel.avancar(INTERVALO_CONTATO_MS * 2 + 1);
    expect(be.controles("contato").length).toBeGreaterThan(0);
  });

  it("membro lento para liberar não deixa os outros sem contato (vigia de 1 s da placa)", async () => {
    be.lento = { membro: "cabeca", ms: 1500 };
    const liberando = s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    for (let i = 0; i < 20; i++) await espera();       // consulta, catálogo e liberação dos rápidos
    await rel.avancar(400);
    // A cabeça ainda está liberando; tronco e braços já receberam contato.
    expect(s.ativos.has("cabeca")).toBe(false);
    for (const caminho of ["/trunk/control", "/arms/e/control", "/arms/d/control"])
      expect(be.controles("contato").some((e) => e.caminho === caminho)).toBe(true);
    await rel.avancar(1500);
    expect(await liberando).toBe(true);
    expect(s.ativos.size).toBe(4);
    be.enviados = [];
    await rel.avancar(INTERVALO_CONTATO_MS * 2 + 1);
    expect(be.controles("contato").some((e) => e.caminho === "/hardware/head/unified")).toBe(true);
    expect(be.maxEmVoo).toBe(1);                       // continua um comando por vez por membro
  });

  it("queda durante a liberação: pausa o grupo uma vez só, depois que todos responderam", async () => {
    be.lento = { membro: "cabeca", ms: 1500 };
    const liberando = s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    for (let i = 0; i < 20; i++) await espera();
    await rel.avancar(100);
    be.cair("estomago");
    await rel.avancar(500);
    expect(s.encerrando).toBe(false);                  // ainda esperando a cabeça; nada de pausa paralela
    await rel.avancar(1500);
    expect(await liberando).toBe(false);
    expect(s.ativos.size).toBe(0);
    // Uma pausa por membro (o tronco sem rede também recebe a tentativa), nunca duas.
    expect(be.controles("parar").map((e) => e.caminho).sort()).toEqual(["/arms/d/control", "/arms/e/control", "/hardware/head/unified", "/trunk/control"]);
  });

  it("três retomadas seguidas em 1 min: a quarta queda não retoma sozinha e avisa", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    for (let i = 0; i < 3; i++) {
      be.cair("braco_d");
      await rel.avancar(INTERVALO_CONTATO_MS * 2);
      expect(s.retomada).not.toBeNull();
      be.semRede.delete("braco_d");
      await rel.avancar(1100);
      expect(s.ativos.size).toBe(4);
    }
    be.cair("braco_d");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.ativos.size).toBe(0);
    expect(s.retomada).toBeNull();
    expect(s.mensagem).toMatch(/Conexão instável.*suspensa/);
  });

  it("placa que reiniciou (ex.: queda de tensão) nunca é retomada sozinha", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.cair("braco_e");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    be.placas.braco_e.reiniciar(); be.semRede.delete("braco_e");
    await rel.avancar(1100);
    expect(retomadas()).toEqual([]);
    expect(s.retomada).toBeNull();
    expect(s.ativos.size).toBe(0);
    expect(s.mensagem).toMatch(/reiniciou \(queda de tensão \(brownout\)\)/);
  });

  it("encerra após 8 s sem resposta, sem enviar nada", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.cair("estomago");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    await rel.avancar(9000);
    expect(retomadas()).toEqual([]);
    expect(s.retomada).toBeNull();
    expect(s.mensagem).toMatch(/Retomada automática encerrada/);
    be.semRede.clear();
    await rel.avancar(3000);
    expect(retomadas()).toEqual([]);
  });

  it("janela oculta cancela a retomada", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    const doc = new EventTarget() as any; doc.hidden = false;
    s.observarJanela(new EventTarget() as any, doc);
    be.cair("braco_d");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.retomada).not.toBeNull();
    doc.hidden = true; doc.dispatchEvent(new Event("visibilitychange"));
    be.semRede.clear();
    await rel.avancar(3000);
    expect(retomadas()).toEqual([]);
    expect(s.retomada).toBeNull();
  });

  it("operador cancela; ou desliga a opção e volta ao comportamento antigo", async () => {
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.cair("braco_d");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    s.cancelarRetomada();
    be.semRede.clear();
    await rel.avancar(3000);
    expect(retomadas()).toEqual([]);

    rel = new RelogioFalso(); be = new Backend(); s = new Sessao(be, rel);
    s.definirPreferencias({ autoRetomar: false });
    await s.liberar(todos, { duracao: 60, velocidade: 10, confirmado: true });
    be.cair("braco_d");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.retomada).toBeNull();
    be.semRede.clear();
    await rel.avancar(3000);
    expect(retomadas()).toEqual([]);
  });

  it("falha que não é de comunicação (sessão já pausada pelo operador em outro lugar) não retoma", async () => {
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    be.placas.estomago.ativa = false; be.placas.estomago.pausada = true; be.placas.estomago.motivo = "parada_manual";
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(s.ativos.size).toBe(0);
    expect(s.retomada).toBeNull();
  });

  it("calibração alterada durante a queda impede a retomada", async () => {
    await s.liberar(["braco_e"], { duracao: 60, velocidade: 10, confirmado: true });
    be.cair("braco_e");
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    be.revisao = 8; be.semRede.clear();
    await rel.avancar(1100);
    expect(retomadas()).toEqual([]);
    expect(s.mensagem).toMatch(/calibração mudou/);
  });
});

describe("sem partida escalonada", () => {
  it("num braço, vários eixos com deslocamento grande saem no mesmo envio", async () => {
    await s.liberar(["braco_e", "estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.enviados = [];
    s.pedir("braco_e.mindinho", 150); s.pedir("braco_e.punho", 30);
    s.pedir("estomago.lateral_d", 150); s.pedir("estomago.rotacao", 30);
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    const braco = be.controles("alvos").filter((e) => e.caminho === "/arms/e/control").map((e) => e.corpo.targets);
    const tronco = be.controles("alvos").filter((e) => e.caminho === "/trunk/control").map((e) => e.corpo.targets);
    expect(braco).toEqual([{ 0: 150, 1: 30 }]);
    expect(tronco).toEqual([{ 0: 150, 1: 30 }]);
    expect(s.semPendencias()).toBe(true);
  });
});

describe("câmera: limite de variação, histerese e transição", () => {
  const preparar = async () => {
    await s.liberar(["estomago"], { duracao: 60, velocidade: 10, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    s.iniciarCamera({ "estomago.rotacao": { min: 10, max: 170 } }, 7, 20);
  };

  it("alvo converge e não salta quando a pose muda", async () => {
    await preparar();
    for (let i = 0; i < 30; i++) { s.quadroCamera({ "estomago.rotacao": 0.5 }); await rel.avancar(40); }
    expect(s.pedidos["estomago.rotacao"]).toBe(130);            // 90 + 0,5 × (170 − 90)
    s.quadroCamera({ "estomago.rotacao": -0.5 });
    expect(s.pedidos["estomago.rotacao"]).toBeGreaterThanOrEqual(128);
    expect(s.pedidos["estomago.rotacao"]).toBeLessThan(130);
    for (let i = 0; i < 60; i++) { await rel.avancar(40); s.quadroCamera({ "estomago.rotacao": -0.5 }); }
    expect(s.pedidos["estomago.rotacao"]).toBe(50);
  });

  it("tremor menor que 0,75° não gera alvo novo", async () => {
    await preparar();
    for (let i = 0; i < 30; i++) { s.quadroCamera({ "estomago.rotacao": 0.5 }); await rel.avancar(40); }
    const antes = s.pedidos["estomago.rotacao"];
    s.quadroCamera({ "estomago.rotacao": 0.5 + 0.4 / 80 });     // +0,4°
    expect(s.pedidos["estomago.rotacao"]).toBe(antes);
    s.quadroCamera({ "estomago.rotacao": 0.5 + 1.2 / 80 });     // +1,2°
    expect(s.pedidos["estomago.rotacao"]).toBe(antes + 1);
  });

  it("ao voltar de 'segurando' não salta para o novo alvo", async () => {
    await preparar();
    s.quadroCamera({});                                          // eixo sem leitura: segura
    s.quadroCamera({ "estomago.rotacao": 1 });
    const primeiro = s.pedidos["estomago.rotacao"];
    expect(primeiro).toBeGreaterThan(90);
    expect(primeiro).toBeLessThanOrEqual(91);                          // só parte do caminho até 170
  });
});

describe("rampa de aceleração", () => {
  const velocidades = () => be.controles().filter((e) => e.caminho === "/arms/e/control" && e.corpo.action !== "parar").map((e) => e.corpo.speed);

  it("parte devagar, acelera até a velocidade escolhida e desacelera antes de chegar", async () => {
    await s.liberar(["braco_e"], { duracao: 60, velocidade: 30, confirmado: true });
    expect(be.controles("habilitar")[0].corpo.speed).toBe(1);          // liberação parte do piso
    await rel.avancar(INTERVALO_CONTATO_MS + 1);
    be.placas.braco_e.gradual = true; be.enviados = [];
    s.pedir("braco_e.punho", 160);                                      // 90 → 160 (70°)
    await rel.avancar(INTERVALO_CONTATO_MS * 40);
    const v = velocidades();
    const pico = Math.max(...v), iPico = v.indexOf(pico);
    expect(v[0]).toBeLessThanOrEqual(7);                                // começa devagar
    expect(pico).toBe(30);                                              // nunca passa da escolhida
    for (let i = 1; i <= iPico; i++) expect(v[i] - v[i - 1]).toBeLessThanOrEqual(Math.ceil(30 * 0.18) + 1);   // sobe aos poucos
    const depois = v.slice(iPico);
    expect(depois.at(-1)).toBeLessThan(10);                             // chega devagar
    expect(be.placas.braco_e.pos["braco_e.punho"]).toBe(160);
  });

  it("velocidade 0 (direta) fica sem rampa; e a rampa pode ser desligada", async () => {
    await s.liberar(["braco_e"], { duracao: 60, velocidade: 0, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(velocidades().every((x) => x === 0)).toBe(true);
    rel = new RelogioFalso(); be = new Backend(); s = new Sessao(be, rel);
    s.definirPreferencias({ rampa: false });
    await s.liberar(["braco_e"], { duracao: 60, velocidade: 25, confirmado: true });
    await rel.avancar(INTERVALO_CONTATO_MS * 2);
    expect(velocidades().every((x) => x === 25)).toBe(true);
  });
});

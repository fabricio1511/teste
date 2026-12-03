/**
 * Motor de visão fora da linha principal (Web Worker).
 *
 * Medido no navegador (pose + mãos + rosto, mesma imagem):
 *   IA na linha principal → ping máximo 293 ms, temporizador de 180 ms atrasando até 277 ms;
 *   IA no Worker          → ping máximo 8 ms, temporizador atrasando no máximo 15 ms.
 * O contato com as placas (180 ms, vigia de 1 s) e o desenho dos rastros ficam livres: nada de pico de
 * ping nem de quedas por falta de contato enquanto a câmera roda. A primeira inferência na GPU (compilar
 * shaders, ~200 ms) também acontece no Worker, sem travar a tela.
 *
 * O Worker é clássico (criado de um Blob) porque o pacote do MediaPipe carrega o motor WASM com
 * importScripts; o próprio pacote (ESM) entra por import() dinâmico, aceito em Worker clássico.
 * Cada quadro vai como ImageBitmap transferido (sem cópia) e só um quadro fica em análise por vez:
 * se a IA estiver ocupada, o quadro novo espera o próximo; o resultado é sempre o mais recente.
 */
import { origemServidor } from "./api";

export type ClasseTarefa = "pose" | "maos" | "rosto" | "objetos";
export interface Analise { res: Record<string, any>; erros: Record<string, string>; ms: number }

/** Código do Worker em JS puro (não passa pelo empacotador: nada de helpers externos). */
const CODIGO = String.raw`
"use strict";
let base = "", mod = null, arquivos = null;
const tarefas = new Map();
async function carregar(b) {
  if (mod && arquivos && base === b) return;
  base = b;
  mod = await import(b + "vision_bundle.mjs");
  arquivos = await mod.FilesetResolver.forVisionTasks(b.slice(0, -1));
}
function criarClasse(classe) {
  return classe === "pose" ? mod.PoseLandmarker : classe === "maos" ? mod.HandLandmarker
    : classe === "rosto" ? mod.FaceLandmarker : mod.ObjectDetector;
}
function resumo(classe, r) {
  if (!r) return null;
  if (classe === "pose") return { landmarks: r.landmarks || [], worldLandmarks: r.worldLandmarks || [] };
  if (classe === "maos") return { landmarks: r.landmarks || [], worldLandmarks: r.worldLandmarks || [], handedness: r.handedness || r.handednesses || [] };
  if (classe === "rosto") return { faceLandmarks: r.faceLandmarks || [], faceBlendshapes: r.faceBlendshapes || [],
    facialTransformationMatrixes: (r.facialTransformationMatrixes || []).map((m) => ({ rows: m.rows, columns: m.columns, data: Array.from(m.data || []) })) };
  return { detections: (r.detections || []).map((d) => ({ categories: (d.categories || []).map((c) => ({ categoryName: c.categoryName, score: c.score })),
    boundingBox: d.boundingBox ? { originX: d.boundingBox.originX, originY: d.boundingBox.originY, width: d.boundingBox.width, height: d.boundingBox.height } : null })) };
}
let fila = Promise.resolve();
self.onmessage = (e) => { fila = fila.then(() => tratar(e)); };
async function tratar(e) {
  const m = e.data;
  try {
    if (m.tipo === "criar") {
      await carregar(m.base);
      const velha = tarefas.get(m.nome);
      if (velha) { try { velha.t.close(); } catch (x) {} tarefas.delete(m.nome); }
      const op = Object.assign({ baseOptions: { modelAssetPath: m.base + m.arquivo, delegate: m.delegado }, runningMode: "VIDEO" }, m.opcoes || {});
      const t = await criarClasse(m.classe).createFromOptions(arquivos, op);
      tarefas.set(m.nome, { t, classe: m.classe, ultimoTs: -1 });
      postMessage({ id: m.id, ok: true, delegado: m.delegado });
    } else if (m.tipo === "fechar") {
      const t = tarefas.get(m.nome);
      if (t) { try { t.t.close(); } catch (x) {} tarefas.delete(m.nome); }
      postMessage({ id: m.id, ok: true });
    } else if (m.tipo === "analisar") {
      const t0 = performance.now(), res = {}, erros = {};
      for (const nome of m.nomes) {
        const t = tarefas.get(nome);
        if (!t) continue;
        const ts = Math.max(m.ts, t.ultimoTs + 1);
        t.ultimoTs = ts;
        try { res[nome] = resumo(t.classe, t.t.detectForVideo(m.bmp, ts)); }
        catch (x) { erros[nome] = String((x && x.message) || x).slice(0, 300); }
      }
      try { m.bmp.close(); } catch (x) {}
      postMessage({ id: m.id, ok: true, res, erros, ms: performance.now() - t0 });
    }
  } catch (x) {
    try { if (m.bmp) m.bmp.close(); } catch (y) {}
    postMessage({ id: m.id, ok: false, erro: String((x && x.message) || x).slice(0, 300) });
  }
}
`;

/** Pasta dos modelos no servidor do robô (no celular, endereço completo). */
const pasta = () => origemServidor() + "/painel/vision/";
const absoluta = (u: string) => new URL(u, location.href).href;

export class MotorVisao {
  private w: Worker;
  private n = 0;
  private pendentes = new Map<number, { ok(v: any): void; erro(e: Error): void }>();
  private vivo = true;
  get ativo() { return this.vivo; }

  constructor() {
    const url = URL.createObjectURL(new Blob([CODIGO], { type: "text/javascript" }));
    try { this.w = new Worker(url); } finally { URL.revokeObjectURL(url); }
    this.w.onmessage = (e) => {
      const p = this.pendentes.get(e.data.id);
      if (!p) return;
      this.pendentes.delete(e.data.id);
      e.data.ok ? p.ok(e.data) : p.erro(new Error(e.data.erro || "falha no motor de visão"));
    };
    this.w.onerror = (e) => { this.falharTudo(new Error("Motor de visão parou: " + (e.message || "erro no Worker"))); this.encerrar(); };
    this.w.onmessageerror = () => this.encerrar();
  }

  private falharTudo(e: Error) {
    for (const p of this.pendentes.values()) p.erro(e);
    this.pendentes.clear();
  }

  private pedir(msg: Record<string, unknown>, transferir: Transferable[] = []): Promise<any> {
    if (!this.vivo) { for (const t of transferir) if (t instanceof ImageBitmap) t.close(); return Promise.reject(new Error("Motor de visão encerrado.")); }
    const id = ++this.n;
    return new Promise((ok, erro) => {
      const timer = setTimeout(() => {
        this.falharTudo(new Error("Tempo esgotado no motor de visão")); this.encerrar();
      }, msg.tipo === "analisar" ? 2500 : 45000);
      this.pendentes.set(id, { ok: (v) => { clearTimeout(timer); ok(v); }, erro: (e) => { clearTimeout(timer); erro(e); } });
      try { this.w.postMessage({ ...msg, id }, transferir); }
      catch (e) { clearTimeout(timer); this.pendentes.delete(id); for (const t of transferir) if (t instanceof ImageBitmap) t.close(); erro(e); }
    });
  }

  /** Cria (ou recria) uma tarefa no Worker. GPU quando houver; senão CPU. Devolve o delegado usado. */
  async criar(nome: string, classe: ClasseTarefa, arquivo: string, opcoes: Record<string, unknown>, soCpu = false): Promise<"GPU" | "CPU"> {
    const base = absoluta(pasta());
    if (!soCpu) {
      try { await this.pedir({ tipo: "criar", nome, classe, arquivo, opcoes, base, delegado: "GPU" }); return "GPU"; } catch { /* sem GPU no Worker */ }
    }
    await this.pedir({ tipo: "criar", nome, classe, arquivo, opcoes, base, delegado: "CPU" });
    return "CPU";
  }

  fechar(nome: string) { return this.pedir({ tipo: "fechar", nome }).catch(() => undefined); }

  /** Analisa um quadro (transferido, sem cópia) com as tarefas pedidas, na ordem dada. */
  analisar(bmp: ImageBitmap, ts: number, nomes: string[]): Promise<Analise> {
    return this.pedir({ tipo: "analisar", bmp, ts, nomes }, [bmp]);
  }

  encerrar() {
    if (!this.vivo) return;
    this.vivo = false;
    this.falharTudo(new Error("Motor de visão encerrado."));
    this.w.terminate();
  }
}

/** Arquivos e opções dos modelos (os mesmos de antes, agora criados no Worker). */
export const MODELOS = {
  pose: "pose_landmarker_lite.task",
  maos: "hand_landmarker.task",
  rosto: "face_landmarker.task",
  objetos: "efficientdet_lite0.tflite",
} as const;

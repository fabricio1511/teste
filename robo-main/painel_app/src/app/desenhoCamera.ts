/**
 * Rastros do controle por câmera (webcam externa e olhos do robô).
 *
 *  - Suavização por ponto (One Euro) só para o desenho: tira o tremor do MediaPipe sem atrasar o gesto.
 *  - Interpolação entre os dois últimos resultados: a IA roda a 10–30 qps, o desenho a 60 qps, então o
 *    traço desliza em vez de pular de quadro em quadro.
 *  - Canvas na resolução real da tela (devicePixelRatio): linhas finas e nítidas, com brilho por lado.
 *  - Espelhado como um espelho na webcam (o operador se vê como se move), nas coordenadas e não no CSS,
 *    para os textos não saírem invertidos.
 */
import { UmEuro } from "./filtros";
import type { Zona } from "./operador";

type P = { x: number; y: number; visibility?: number };

/** Ligações do corpo (tronco e braços) no modelo de pose do MediaPipe. */
export const CORPO: [number, number][] = [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24]];
/** Ligações da mão (21 pontos). */
export const MAO: [number, number][] = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];

export const COR_EIXO = { e: "#5EB8FF", d: "#FF9F5A", cabeca: "#C9A8FF", tronco: "#3EF0B4" };
export function corDoEixo(id: string) {
  if (id.startsWith("cabeca.")) return COR_EIXO.cabeca;
  if (id.startsWith("braco_e.") || /_e$/.test(id)) return COR_EIXO.e;
  if (id.startsWith("braco_d.") || /_d$/.test(id)) return COR_EIXO.d;
  return COR_EIXO.tronco;
}

export interface Cena {
  pose?: P[];
  maos?: P[][];
  marks: Record<string, P[]>;
  ativos: Set<string>;
  destaque: string;
  rotulo?: string;
  ambiguo: boolean;
  semOperador: boolean;
  /** Controle ativo com o operador travado (calibrado). */
  travado?: boolean;
  zonas?: Zona[];
  /** Zona sendo desenhada agora pelo operador. */
  rascunho?: Zona | null;
}

/** Quanto tempo a cauda de movimento fica visível. */
const DURACAO_CAUDA_MS = 520;

// ------------------------------------------------------------------ suavização e interpolação
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
export function lerpPontos(a: P[] | undefined, b: P[] | undefined, t: number): P[] | undefined {
  if (!b) return undefined;
  if (!a || a.length !== b.length) return b;
  return b.map((q, i) => ({ x: lerp(a[i].x, q.x, t), y: lerp(a[i].y, q.y, t), visibility: q.visibility }));
}
/** Casa as mãos do quadro novo com as do anterior pelo punho mais próximo (a ordem do MediaPipe muda). */
export function casarMaos(antes: P[][] = [], agora: P[][] = []) {
  const livres = [...antes];
  return agora.map((m) => {
    let k = -1, d = Infinity;
    livres.forEach((a, i) => { const dd = Math.hypot(a[0].x - m[0].x, a[0].y - m[0].y); if (dd < d) { d = dd; k = i; } });
    return k >= 0 && d < 0.15 ? livres.splice(k, 1)[0] : undefined;
  });
}

/** One Euro por coordenada, por conjunto de pontos (chave estável: "pose", "mao:0", "eixo:<id>"). */
export class SuavizadorPontos {
  private f = new Map<string, UmEuro[]>();
  constructor(private corte = 1.4, private beta = 7) {}
  suavizar(chave: string, pts: P[] | undefined, t: number): P[] | undefined {
    if (!pts?.length) { this.f.delete(chave); return pts; }
    let fs = this.f.get(chave);
    if (!fs || fs.length !== pts.length * 2) { fs = Array.from({ length: pts.length * 2 }, () => new UmEuro(this.corte, this.beta)); this.f.set(chave, fs); }
    return pts.map((p, i) => ({ ...p, x: fs![2 * i].filtrar(p.x, t), y: fs![2 * i + 1].filtrar(p.y, t) }));
  }
  manterSo(chaves: Set<string>) { for (const k of [...this.f.keys()]) if (!chaves.has(k)) this.f.delete(k); }
  limpar() { this.f.clear(); }
}

/**
 * Recebe uma cena a cada resultado da IA e devolve, a cada quadro de tela, a cena interpolada entre o
 * resultado anterior e o atual: o traço desliza na cadência da tela.
 */
export class AnimadorCena {
  private antes: Cena | null = null;
  private atual: Cena | null = null;
  private t = 0;
  private intervalo = 50;
  private suave = new SuavizadorPontos();
  /** Rastro (cauda) da ponta de cada eixo acompanhado: mostra a trajetória recente. */
  private caudas = new Map<string, { x: number; y: number; t: number }[]>();

  empurrar(c: Cena, agora: number) {
    const chaves = new Set<string>();
    const s = (k: string, pts: P[] | undefined) => { if (pts?.length) chaves.add(k); return this.suave.suavizar(k, pts, agora); };
    const marks: Record<string, P[]> = {};
    for (const [id, pts] of Object.entries(c.marks)) { const v = s("eixo:" + id, pts); if (v) marks[id] = v; }
    const anteriores = this.atual?.maos || [];
    const pares = casarMaos(anteriores, c.maos);
    const maos = (c.maos || []).map((m, i) => s("mao:" + (pares[i] ? anteriores.indexOf(pares[i]!) : 10 + i), m)!);
    const nova: Cena = { ...c, pose: s("pose", c.pose), maos, marks };
    this.suave.manterSo(chaves);
    if (this.atual) this.intervalo = Math.max(16, Math.min(250, this.intervalo * 0.7 + (agora - this.t) * 0.3));
    this.antes = this.atual; this.atual = nova; this.t = agora;
    for (const [id, pts] of Object.entries(marks)) {
      if (id !== c.destaque && !c.ativos.has(id)) continue;
      const ponta = pts.at(-1);
      if (!ponta) continue;
      const lista = this.caudas.get(id) ?? [];
      lista.push({ x: ponta.x, y: ponta.y, t: agora });
      this.caudas.set(id, lista);
    }
  }

  amostrar(agora: number): Cena | null {
    const b = this.atual;
    if (!b) return null;
    const a = this.antes;
    for (const [id, lista] of this.caudas) {
      while (lista.length && agora - lista[0].t > DURACAO_CAUDA_MS) lista.shift();
      if (!lista.length) this.caudas.delete(id);
    }
    if (!a || a.ambiguo !== b.ambiguo) return b;
    const k = Math.max(0, Math.min(1, (agora - this.t) / this.intervalo));
    const marks: Record<string, P[]> = {};
    for (const [id, pts] of Object.entries(b.marks)) marks[id] = lerpPontos(a.marks[id], pts, k)!;
    const pares = casarMaos(a.maos, b.maos);
    return { ...b, pose: lerpPontos(a.pose, b.pose, k), maos: (b.maos || []).map((m, i) => lerpPontos(pares[i], m, k)!), marks };
  }

  caudaAtual() { return this.caudas; }
  limpar() { this.antes = this.atual = null; this.caudas.clear(); this.suave.limpar(); }
}

// ------------------------------------------------------------------ desenho
export function ajustarCanvas(c: HTMLCanvasElement) {
  const dpr = Math.min(1.5, window.devicePixelRatio || 1);
  const L = Math.round(c.clientWidth * dpr), A = Math.round(c.clientHeight * dpr);
  if (L && A && (c.width !== L || c.height !== A)) { c.width = L; c.height = A; }
  return { dpr, L, A };
}

/** Cantoneiras de mira (HUD) em volta de uma caixa. */
export function cantoneiras(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, cor: string, dpr: number, tam = 18) {
  const t = Math.max(4 * dpr, Math.min(tam * dpr, w / 3, h / 3));
  g.save(); g.strokeStyle = cor; g.lineWidth = 2.2 * dpr; g.lineCap = "round"; g.shadowColor = cor; g.shadowBlur = 10 * dpr;
  g.beginPath();
  for (const [cx, cy, sx, sy] of [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]]) {
    g.moveTo(cx, cy + sy * t); g.lineTo(cx, cy); g.lineTo(cx + sx * t, cy);
  }
  g.stroke(); g.restore();
}

/** Etiqueta escura com borda colorida e texto mono em caixa alta. */
export function etiqueta(g: CanvasRenderingContext2D, texto: string, x: number, y: number, cor: string, dpr: number, L: number, A: number, tamanho = 11) {
  g.save();
  g.font = `700 ${tamanho * dpr}px "Cascadia Mono", "Consolas", ui-monospace, monospace`;
  const w = g.measureText(texto).width + 16 * dpr, h = (tamanho + 11) * dpr;
  x = Math.max(4 * dpr, Math.min(L - w - 4 * dpr, x)); y = Math.max(4 * dpr, Math.min(A - h - 4 * dpr, y));
  g.fillStyle = "rgba(4,8,16,.84)"; g.strokeStyle = cor; g.lineWidth = 1.2 * dpr;
  g.beginPath(); g.roundRect(x, y, w, h, 5 * dpr); g.fill(); g.stroke();
  g.fillStyle = cor; g.textBaseline = "middle"; g.fillText(texto, x + 8 * dpr, y + h / 2 + .5 * dpr);
  g.restore();
}

/** Zona do robô (ignorada pelo controle): hachura discreta, borda tracejada e rótulo. */
export function desenharZona(g: CanvasRenderingContext2D, x0: number, y0: number, w: number, h: number, dpr: number, L: number, A: number, rotulo = true) {
  g.save();
  g.beginPath(); g.rect(x0, y0, w, h); g.clip();
  g.fillStyle = "rgba(255,90,110,.10)"; g.fillRect(x0, y0, w, h);
  g.strokeStyle = "rgba(255,90,110,.26)"; g.lineWidth = 1.4 * dpr;
  for (let k = -h; k < w; k += 14 * dpr) { g.beginPath(); g.moveTo(x0 + k, y0 + h); g.lineTo(x0 + k + h, y0); g.stroke(); }
  g.restore();
  g.save(); g.setLineDash([6 * dpr, 5 * dpr]); g.strokeStyle = "rgba(255,110,130,.9)"; g.lineWidth = 1.6 * dpr; g.strokeRect(x0, y0, w, h); g.restore();
  if (rotulo) etiqueta(g, "ROBÔ · IGNORADO", x0 + 6 * dpr, y0 + 6 * dpr, "#FF8095", dpr, L, A, 10);
}

/** Traço com núcleo claro e halo colorido: nítido sobre qualquer fundo. */
export function traco(g: CanvasRenderingContext2D, pts: { x: number; y: number }[], cor: string, largura: number, dpr: number, forte: boolean) {
  if (pts.length < 2) return;
  const caminho = () => { g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); };
  g.save(); g.lineCap = "round"; g.lineJoin = "round";
  g.strokeStyle = cor; g.globalAlpha = forte ? .32 : .2; g.lineWidth = (largura + (forte ? 9 : 6)) * dpr; g.shadowColor = cor; g.shadowBlur = (forte ? 8 : 4) * dpr;
  caminho(); g.stroke();
  g.shadowBlur = 0; g.globalAlpha = 1; g.lineWidth = largura * dpr; g.strokeStyle = cor; caminho(); g.stroke();
  if (forte) { g.lineWidth = Math.max(1, largura * .38) * dpr; g.strokeStyle = "rgba(255,255,255,.95)"; caminho(); g.stroke(); }
  g.restore();
}

export interface OpcoesDesenho { espelhar: boolean; cauda?: Map<string, { x: number; y: number; t: number }[]>; agora?: number }

/**
 * Arco do ângulo na articulação do meio (ex.: cotovelo no bíceps, ombro na elevação): mostra ao operador
 * o que o robô está lendo. No eixo destacado, o valor em graus aparece junto do arco.
 */
function arcoAngulo(g: CanvasRenderingContext2D, a: { x: number; y: number }, b: { x: number; y: number }, c: { x: number; y: number },
  cor: string, dpr: number, destaque: boolean, L: number, A: number) {
  const a1 = Math.atan2(a.y - b.y, a.x - b.x), a2 = Math.atan2(c.y - b.y, c.x - b.x);
  let d = a2 - a1;
  while (d > Math.PI) d -= 2 * Math.PI;
  while (d < -Math.PI) d += 2 * Math.PI;
  const r = Math.min((destaque ? 26 : 18) * dpr, Math.hypot(a.x - b.x, a.y - b.y) * .45, Math.hypot(c.x - b.x, c.y - b.y) * .45);
  if (r < 6 * dpr) return;
  g.save();
  g.beginPath(); g.moveTo(b.x, b.y); g.arc(b.x, b.y, r, a1, a1 + d, d < 0); g.closePath();
  g.fillStyle = cor; g.globalAlpha = destaque ? .2 : .12; g.fill();
  g.globalAlpha = destaque ? .95 : .6; g.lineWidth = (destaque ? 2 : 1.4) * dpr; g.strokeStyle = cor;
  g.beginPath(); g.arc(b.x, b.y, r, a1, a1 + d, d < 0); g.stroke();
  g.restore();
  if (destaque) {
    const meio = a1 + d / 2, graus = Math.round(Math.abs(d) * 180 / Math.PI);
    etiqueta(g, graus + "°", b.x + Math.cos(meio) * (r + 14 * dpr) - 16 * dpr, b.y + Math.sin(meio) * (r + 14 * dpr) - 11 * dpr, cor, dpr, L, A, 10);
  }
}

export function desenharCamera(c: HTMLCanvasElement, cena: Cena | null, op: OpcoesDesenho = { espelhar: true }) {
  const { dpr, L, A } = ajustarCanvas(c);
  if (!L || !A) return;
  const g = c.getContext("2d")!;
  g.clearRect(0, 0, L, A);
  const X = (p: { x: number }) => (op.espelhar ? 1 - p.x : p.x) * L, Y = (p: { y: number }) => p.y * A;
  const tela = (pts: P[]) => pts.map((p) => ({ x: X(p), y: Y(p) }));

  // Zonas do robô (ignoradas): hachura discreta, com rótulo.
  const rascunho = cena?.rascunho;
  for (const z of [...(cena?.zonas || []), ...(rascunho ? [rascunho] : [])]) {
    const xa = X({ x: z.x }), xb = X({ x: z.x + z.w });
    desenharZona(g, Math.min(xa, xb), Y({ y: z.y }), Math.abs(xb - xa), z.h * A, dpr, L, A, z !== rascunho);
  }
  if (!cena) return;

  if (cena.ambiguo || cena.semOperador) {
    const cor = cena.ambiguo ? "#FF5A6E" : "#FFC24B";
    g.save(); g.strokeStyle = cor; g.lineWidth = 3 * dpr; g.shadowColor = cor; g.shadowBlur = 16 * dpr;
    g.strokeRect(1.5 * dpr, 1.5 * dpr, L - 3 * dpr, A - 3 * dpr); g.restore();
    etiqueta(g, cena.ambiguo ? "VÁRIAS PESSOAS · CONTROLE SEGURA" : "PROCURANDO OPERADOR", 12 * dpr, A - 36 * dpr, cor, dpr, L, A);
    if (cena.ambiguo) return;
  }

  // Esqueleto de fundo (corpo e mãos): fino, translúcido.
  const pose = cena.pose;
  const vis = (p?: P) => !!p && (p.visibility ?? 1) > .5;
  g.save(); g.lineCap = "round"; g.strokeStyle = "rgba(220,232,255,.42)"; g.lineWidth = 1.6 * dpr; g.beginPath();
  if (pose) for (const [a, b] of CORPO) if (vis(pose[a]) && vis(pose[b])) { g.moveTo(X(pose[a]), Y(pose[a])); g.lineTo(X(pose[b]), Y(pose[b])); }
  for (const m of cena.maos || []) for (const [a, b] of MAO) if (m[a] && m[b]) { g.moveTo(X(m[a]), Y(m[a])); g.lineTo(X(m[b]), Y(m[b])); }
  g.stroke();
  g.fillStyle = "rgba(220,232,255,.75)";
  if (pose) for (const i of [11, 12, 13, 14, 15, 16, 23, 24]) if (vis(pose[i])) { g.beginPath(); g.arc(X(pose[i]), Y(pose[i]), 2.2 * dpr, 0, Math.PI * 2); g.fill(); }
  g.restore();

  // Caixa do operador (cantoneiras) a partir dos pontos visíveis.
  if (pose) {
    const pts = pose.filter(vis);
    if (pts.length > 4) {
      const xs = pts.map(X), ys = pts.map(Y), m = 14 * dpr;
      const x0 = Math.max(2 * dpr, Math.min(...xs) - m), x1 = Math.min(L - 2 * dpr, Math.max(...xs) + m);
      const y0 = Math.max(2 * dpr, Math.min(...ys) - m), y1 = Math.min(A - 2 * dpr, Math.max(...ys) + m);
      const cor = cena.travado ? "#3EF0B4" : "rgba(170,205,255,.9)";
      cantoneiras(g, x0, y0, x1 - x0, y1 - y0, cor, dpr, 22);
      etiqueta(g, cena.travado ? "OPERADOR · TRAVADO" : "OPERADOR", x0, y0 - 28 * dpr, cor, dpr, L, A, 10);
    }
  }

  // Eixos acompanhados: cor por lado; o destacado por último, com núcleo branco e cauda.
  const ordem = Object.keys(cena.marks).sort((a, b) => Number(a === cena.destaque) - Number(b === cena.destaque));
  for (const id of ordem) {
    const pts = cena.marks[id];
    if (!pts?.length) continue;
    const destaque = id === cena.destaque, ativo = cena.ativos.has(id);
    if (!destaque && !ativo && cena.ativos.size) continue;
    const cor = corDoEixo(id), t = tela(pts);
    traco(g, t, cor, destaque ? 4 : 2.6, dpr, destaque);
    if (t.length === 3 && !id.startsWith("cabeca.")) arcoAngulo(g, t[0], t[1], t[2], cor, dpr, destaque, L, A);
    g.save();
    for (const p of t) {
      const raio = (destaque ? 4.4 : 3) * dpr;
      g.beginPath(); g.arc(p.x, p.y, raio + 3.5 * dpr, 0, Math.PI * 2); g.fillStyle = cor; g.globalAlpha = destaque ? .22 : .14; g.fill();
      g.globalAlpha = 1; g.beginPath(); g.arc(p.x, p.y, raio, 0, Math.PI * 2);
      g.fillStyle = destaque ? "#FFFFFF" : "#07101F"; g.fill();
      g.lineWidth = 1.6 * dpr; g.strokeStyle = cor; g.stroke();
    }
    g.restore();
  }

  // Caudas: trajetória recente da ponta de cada eixo acompanhado, afinando e apagando.
  const agora = op.agora ?? performance.now();
  for (const [id, cauda] of op.cauda || []) {
    if (cauda.length < 2) continue;
    const cor = corDoEixo(id), forte = id === cena.destaque;
    g.save(); g.lineCap = "round"; g.strokeStyle = cor; g.shadowColor = cor; g.shadowBlur = (forte ? 8 : 4) * dpr;
    for (let i = 1; i < cauda.length; i++) {
      const vida = 1 - (agora - cauda[i].t) / DURACAO_CAUDA_MS;
      if (vida <= 0) continue;
      g.globalAlpha = vida * (forte ? .75 : .45); g.lineWidth = (forte ? 3.4 : 2) * dpr * vida;
      g.beginPath(); g.moveTo(X(cauda[i - 1]), Y(cauda[i - 1])); g.lineTo(X(cauda[i]), Y(cauda[i])); g.stroke();
    }
    g.restore();
  }

  // Rótulo do eixo destacado (nome e ângulo), perto da ponta do traço.
  const pts = cena.marks[cena.destaque];
  if (cena.rotulo && pts?.length) {
    const ponta = pts[pts.length - 1];
    etiqueta(g, cena.rotulo.toUpperCase(), X(ponta) + 14 * dpr, Y(ponta) - 34 * dpr, corDoEixo(cena.destaque), dpr, L, A);
  }
}

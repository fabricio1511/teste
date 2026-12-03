/**
 * Réplica de movimentos pela visão do robô: o robô olha uma pessoa e copia a pose dela.
 * Funções puras (testadas): escolher a pessoa, espelhar e transformar a pose em alvos absolutos.
 * A geometria dos eixos é a mesma da webcam (geometriaCamera.js).
 */
import { cameraGeometry } from "./geometriaCamera.js";
import { dentroDe, type Zona } from "./operador";
import { UmEuro, ZonaMorta } from "./filtros";
import { sinaisDaCabeca } from "./cabecaGeometria";

type P = { x: number; y: number; z?: number; visibility?: number };
export interface Centro { x: number; y: number }

/** Eixos que movem a própria câmera do robô (pescoço e olhos): fora da réplica por padrão. */
export const MOVE_CAMERA = /^cabeca\.(pescoco_[hv]|olho_[ed]_[hv])$/;
/**
 * Eixos que nunca entram na réplica (webcam e olhos do robô): rotação do ombro (pedido do responsável)
 * e o tronco (rotação e inclinação). Elevação frontal e lateral dos braços continuam.
 */
export const FORA_DA_REPLICA = /^((braco_[ed]|estomago)\.rotacao|estomago\.tronco)$/;
/** Eixos de dois sentidos (centro = neutro); os demais partem do repouso para um lado só. */
const BIPOLAR = /(?:punho|tronco|pescoco_[hv]|olho_[ed]_[hv]|sobrancelha_[ed])$/;
/** No espelho, o que é horizontal troca de sinal (e o lado troca). */
const HORIZONTAL = /(?:punho|tronco|pescoco_h|olho_[ed]_h)$/;

const largura = (lm: P[], aspecto: number) => (lm[11] && lm[12] ? Math.hypot((lm[11].x - lm[12].x) * aspecto, lm[11].y - lm[12].y) : 0);
const centroDe = (lm: P[]): Centro | null => (lm[11] && lm[12] ? { x: (lm[11].x + lm[12].x) / 2, y: (lm[11].y + lm[12].y) / 2 } : null);

/**
 * Qual pessoa seguir: a mesma do quadro anterior (se ainda estiver perto), senão a mais próxima
 * da câmera (ombros mais largos na imagem). Devolve -1 se ninguém tiver ombros visíveis.
 */
/**
 * Pessoa de verdade: rosto (nariz) visível acima dos ombros. O próprio robô vê os braços e as mãos dele
 * entrando pela borda da imagem; sem rosto acima dos ombros, isso nunca vira "a pessoa" da réplica.
 */
export function temRosto(lm: P[]) {
  const n = lm[0], a = lm[11], b = lm[12];
  return !!n && !!a && !!b && (n.visibility ?? 1) >= 0.5 && n.y < Math.min(a.y, b.y) && n.y > 0.01;
}

export function escolherPessoa(poses: P[][], anterior: Centro | null, aspecto: number) {
  let melhor = -1, nota = -Infinity;
  poses.forEach((lm, i) => {
    const c = centroDe(lm), w = largura(lm, aspecto);
    if (!c || w <= 0.02 || !temRosto(lm)) return;
    const perto = anterior ? Math.hypot((c.x - anterior.x) * aspecto, c.y - anterior.y) : Infinity;
    // Continuidade pesa mais que tamanho: evita trocar de pessoa a cada quadro.
    if (anterior && perto >= 0.18) return;
    const n = w * 5 - (anterior ? perto : 0);
    if (n > nota) { nota = n; melhor = i; }
  });
  return melhor;
}

/** Deixa só a pessoa escolhida nos resultados de pose e rosto (a geometria espera uma pessoa). */
export function isolarPessoa(rPose: any, rRosto: any, indice: number) {
  const pose = { landmarks: [rPose.landmarks[indice]], worldLandmarks: [rPose.worldLandmarks?.[indice]] };
  const nariz: P | undefined = rPose.landmarks[indice]?.[0];
  let rosto: any = { faceLandmarks: [] };
  const faces: P[][] = rRosto?.faceLandmarks || [];
  if (faces.length && nariz) {
    let j = -1, d = Infinity;
    faces.forEach((f, k) => { const dd = f[1] ? Math.hypot(f[1].x - nariz.x, f[1].y - nariz.y) : Infinity; if (dd < d) { d = dd; j = k; } });
    if (j >= 0 && d < 0.15) rosto = { faceLandmarks: [faces[j]], faceBlendshapes: rRosto.faceBlendshapes ? [rRosto.faceBlendshapes[j]] : undefined,
      facialTransformationMatrixes: rRosto.facialTransformationMatrixes ? [rRosto.facialTransformationMatrixes[j]] : undefined };
  }
  return { pose, rosto, centro: centroDe(rPose.landmarks[indice]) };
}

/**
 * Câmera do robô costuma enquadrar da cintura para cima: sem quadris visíveis a geometria descarta
 * o corpo inteiro (ela usa ombro→quadril como "para cima"). Aqui os quadris são estimados abaixo dos
 * ombros (pessoa em pé). Devolve `estimado`: nesse caso a inclinação do tronco não vale.
 */
export function completarQuadris(pose: { landmarks: P[][]; worldLandmarks: P[][] }, limiar = 0.65) {
  const img = pose.landmarks[0], mundo = pose.worldLandmarks?.[0];
  if (!img || !mundo || !img[11] || !img[12] || !mundo[11] || !mundo[12]) return { pose, estimado: false };
  const visivel = (q?: P) => !!q && (q.visibility ?? 1) >= limiar;
  if (visivel(img[23]) && visivel(img[24]) && visivel(mundo[23]) && visivel(mundo[24])) return { pose, estimado: false };
  const larg = Math.hypot(img[11].x - img[12].x, img[11].y - img[12].y);
  const novoImg = [...img], novoMundo = [...mundo];
  // Imagem: ~1,4 larguras de ombro abaixo. Mundo (metros, y para baixo): ~0,5 m abaixo.
  novoImg[23] = { x: img[11].x, y: img[11].y + larg * 1.4, z: img[11].z, visibility: 1 };
  novoImg[24] = { x: img[12].x, y: img[12].y + larg * 1.4, z: img[12].z, visibility: 1 };
  novoMundo[23] = { x: mundo[11].x, y: mundo[11].y + 0.5, z: mundo[11].z, visibility: 1 };
  novoMundo[24] = { x: mundo[12].x, y: mundo[12].y + 0.5, z: mundo[12].z, visibility: 1 };
  return { pose: { landmarks: [novoImg], worldLandmarks: [novoMundo] }, estimado: true };
}

/** Eixo correspondente no espelho (esquerdo ↔ direito). */
export function espelharEixo(id: string) {
  return id.replace(/braco_([ed])\./, (_, l) => `braco_${l === "e" ? "d" : "e"}.`)
    .replace(/_([ed])(_[hv])?$/, (_, l, r = "") => `_${l === "e" ? "d" : "e"}${r}`);
}

/**
 * Sinais da geometria (−1..1, por eixo da pessoa) → deltas da sessão com âncora no neutro:
 * a pose fica absoluta (braço da pessoa abaixado = braço do robô no repouso).
 */
export function deltasDaPose(valores: Record<string, number>, eixos: Set<string>, espelhar: boolean) {
  const deltas: Record<string, number> = {};
  for (const [origem, v] of Object.entries(valores)) {
    if (!Number.isFinite(v)) continue;
    const alvo = espelhar ? espelharEixo(origem) : origem;
    if (!eixos.has(alvo) || FORA_DA_REPLICA.test(alvo)) continue;
    let s = Math.max(-1, Math.min(1, v));
    if (espelhar && HORIZONTAL.test(alvo)) s = -s;
    deltas[alvo] = BIPOLAR.test(alvo) ? s : cameraGeometry.testDirection(alvo, false) * Math.max(0, s);
  }
  return deltas;
}

type Limite = { min: number; max: number; rest: number };

/**
 * Âncora de cada eixo na réplica (onde o robô fica com a pessoa em repouso). Eixos de dois sentidos
 * partem do neutro (centro). Os de um sentido só partem da posição inicial configurada: é o repouso
 * real do robô (para onde ele vai ao liberar). O "neutro" desses eixos pode estar no meio do curso
 * (ex.: elevação frontal com neutro 90° e repouso 177°) e faria o robô levantar o braço ao iniciar.
 */
export function ancorasReplica<T extends Limite>(limites: Record<string, T>, catalogo: Record<string, { initial?: number }>) {
  return Object.fromEntries(Object.entries(limites).map(([id, l]) => {
    const ini = catalogo[id]?.initial;
    return [id, { ...l, rest: !BIPOLAR.test(id) && Number.isInteger(ini) ? ini! : l.rest }];
  })) as Record<string, T>;
}

/** Eixos que saltariam ao iniciar a réplica (âncora longe da posição comandada), maiores primeiro. */
export function saltosReplica(limites: Record<string, Limite>, comandado: (id: string) => number | undefined, minimo = 20) {
  const r: { junta: string; de: number; para: number }[] = [];
  for (const [id, l] of Object.entries(limites)) {
    const c = comandado(id);
    if (!Number.isInteger(c)) continue;
    const a = Math.max(l.min, Math.min(l.max, l.rest));
    if (Math.abs(a - c!) >= minimo) r.push({ junta: id, de: c!, para: a });
  }
  return r.sort((x, y) => Math.abs(y.para - y.de) - Math.abs(x.para - x.de));
}

// ------------------------------------------------------------------ membros do próprio robô
type Resultado = { landmarks: P[][]; worldLandmarks?: P[][] };
/** Pontos de cada braço na pose do MediaPipe: cotovelo, punho e os três pontos da mão. */
const BRACO = { e: { ombro: 11, cotovelo: 13, punho: 15, mao: [17, 19, 21] }, d: { ombro: 12, cotovelo: 14, punho: 16, mao: [18, 20, 22] } } as const;
/** Segmento do braço maior que isto × largura dos ombros: está colado na câmera, é membro do robô. */
export const LIMITE_SEGMENTO = 1.7;
/** Mão (diagonal da caixa dos 21 pontos) maior que isto × largura dos ombros: mão do robô. */
export const LIMITE_MAO = 1.0;

/**
 * O robô vê os próprios braços e mãos na câmera dos olhos, muito mais perto que a pessoa. O MediaPipe
 * pode grudar o cotovelo ou o punho da pessoa no braço do robô (ou ler a mão dele como mão da pessoa),
 * e a réplica passaria a copiar o próprio braço. Aqui, por articulação:
 *  - segmento do braço (ombro→cotovelo ou cotovelo→punho) desproporcional à largura dos ombros da pessoa,
 *    ou cotovelo/punho numa zona do robô marcada pelo operador → aquele braço é ignorado (visibilidade 0):
 *    os eixos dele seguram a posição em vez de copiar;
 *  - mão grande demais (colada na câmera) ou com o punho numa zona do robô → descartada.
 * Devolve o que foi ignorado para o HUD avisar.
 */
export function ignorarMembrosDoRobo<M extends { landmarks?: P[][] }>(pose: Resultado, maos: M, aspecto: number, zonas: Zona[] = []) {
  const img = pose.landmarks[0], mundo = pose.worldLandmarks?.[0];
  const ignorados: ("e" | "d")[] = [];
  if (!img?.[11] || !img?.[12]) return { pose, maos, ignorados, maosIgnoradas: 0 };
  const dist = (a?: P, b?: P) => (a && b ? Math.hypot((a.x - b.x) * aspecto, a.y - b.y) : 0);
  const largura = dist(img[11], img[12]);
  const novoImg = img.map((p) => (p ? { ...p } : p)), novoMundo = mundo?.map((p) => (p ? { ...p } : p));
  const apagar = (i: number) => { if (novoImg[i]) novoImg[i].visibility = 0; if (novoMundo?.[i]) novoMundo[i].visibility = 0; };
  const naZona = (p?: P) => !!p && zonas.some((z) => dentroDe(p, z));
  for (const lado of ["e", "d"] as const) {
    const b = BRACO[lado];
    const desproporcional = largura > 0.02 && (dist(img[b.ombro], img[b.cotovelo]) > LIMITE_SEGMENTO * largura || dist(img[b.cotovelo], img[b.punho]) > LIMITE_SEGMENTO * largura);
    if (desproporcional || naZona(img[b.cotovelo]) || naZona(img[b.punho])) {
      [b.cotovelo, b.punho, ...b.mao].forEach(apagar);
      ignorados.push(lado);
    }
  }
  const lista = maos.landmarks || [];
  const manter = lista.map((m) => {
    if (!m?.length) return false;
    const xs = m.map((q) => q.x * aspecto), ys = m.map((q) => q.y);
    const diagonal = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
    return !(largura > 0.02 && diagonal > LIMITE_MAO * largura) && !naZona(m[0]);
  });
  const filtra = (v: any) => (Array.isArray(v) && v.length === lista.length ? v.filter((_: unknown, i: number) => manter[i]) : v);
  const m2: any = { ...maos };
  for (const k of ["landmarks", "worldLandmarks", "handedness", "handednesses"]) if (k in m2) m2[k] = filtra(m2[k]);
  return {
    pose: { ...pose, landmarks: [novoImg, ...pose.landmarks.slice(1)], worldLandmarks: novoMundo ? [novoMundo, ...(pose.worldLandmarks || []).slice(1)] : pose.worldLandmarks },
    maos: m2 as M, ignorados, maosIgnoradas: manter.filter((x) => !x).length,
  };
}

// ------------------------------------------------------------------ pipeline único (webcam e olhos)
export interface LeituraPessoa {
  valores: Record<string, number>;
  marks: Record<string, { x: number; y: number }[]>;
  centro: Centro | null;
  pose: P[];
  maos: P[][];
  ignorados: string;
  pessoas: number;
}

/**
 * Lê a pessoa a controlar, igual na webcam e na câmera dos olhos do robô:
 * pessoa mais próxima (e a mesma do quadro anterior) com rosto acima dos ombros → quadris estimados se
 * fora do quadro → membros do robô e zonas marcadas ignorados → corpo e mãos pela geometria da webcam →
 * cabeça pelo método da referência (sinaisDaCabeca). Devolve null sem pessoa.
 */
export function lerPessoa(rPose: any, rMaos: any, rRosto: any, aspecto: number, anterior: Centro | null,
  op: { zonas?: Zona[]; pesoPosicao?: number } = {}): LeituraPessoa | null {
  const poses: P[][] = rPose?.landmarks || [];
  const i = escolherPessoa(poses, anterior, aspecto);
  if (i < 0) return null;
  const isolado = isolarPessoa(rPose, rRosto, i);
  const { pose: completa, estimado } = completarQuadris(isolado.pose);
  const filtro = ignorarMembrosDoRobo(completa, rMaos || { landmarks: [] }, aspecto, op.zonas || []);
  const d = cameraGeometry.features(filtro.pose, filtro.maos, { faceLandmarks: [] }, aspecto);
  const valores = d.values as Record<string, number>, marks = d.marks as Record<string, { x: number; y: number }[]>;
  if (estimado) { delete valores["estomago.tronco"]; delete marks["estomago.tronco"]; }
  const cab = sinaisDaCabeca(isolado.rosto.faceLandmarks?.[0], aspecto, { pesoPosicao: op.pesoPosicao });
  Object.assign(valores, cab.valores); Object.assign(marks, cab.marks);
  const p0 = filtro.pose.landmarks[0];
  const maos = ((filtro.maos as any).landmarks || []).filter((m: P[]) => [p0[15], p0[16]]
    .some((q) => q && (q.visibility ?? 1) > .5 && Math.hypot(q.x - m[0].x, q.y - m[0].y) < 0.12));
  const ignorados = [...filtro.ignorados.map((x) => (x === "e" ? "braço E da pessoa" : "braço D da pessoa")), ...(filtro.maosIgnoradas ? ["mão do robô"] : [])].join(" + ");
  return { valores, marks, centro: isolado.centro, pose: p0, maos, ignorados, pessoas: poses.length };
}

/** Filtro One Euro por tipo de eixo: dedos tremem mais; o rosto precisa reagir rápido (referência). */
function filtroPara(id: string) {
  if (/\.(polegar|indicador|medio|anelar|mindinho)$/.test(id)) return new UmEuro(0.9, 0.5);
  if (/palpebra/.test(id)) return new UmEuro(2.5, 0.8);
  if (id.startsWith("cabeca.")) return new UmEuro(1.2, 0.6);
  return new UmEuro(1.0, 0.6);
}

/** Sinais filtrados → deltas da sessão (âncora no repouso), com espelho e inversão por eixo. */
export class SinaisReplica {
  private filtros: Record<string, UmEuro> = {};
  private zonas: Record<string, ZonaMorta> = {};
  filtrar(valores: Record<string, number>, t: number) {
    const out: Record<string, number> = {};
    for (const [id, x] of Object.entries(valores)) if (Number.isFinite(x)) out[id] = (this.filtros[id] ??= filtroPara(id)).filtrar(x, t);
    for (const id of Object.keys(this.filtros)) if (!Number.isFinite(valores[id])) this.filtros[id].reiniciar();
    return out;
  }
  deltas(filtrados: Record<string, number>, eixos: Set<string>, espelhar: boolean, invertidos: Set<string> = new Set()) {
    const out: Record<string, number> = {};
    for (const [id, x] of Object.entries(deltasDaPose(filtrados, eixos, espelhar))) {
      const v = (this.zonas[id] ??= new ZonaMorta(0.04, 0.07)).aplicar(x);
      out[id] = invertidos.has(id) ? -v : v;
    }
    return out;
  }
  limpar() { this.filtros = {}; this.zonas = {}; }
}

/** Ângulo que o robô receberia para um sinal (mesma conta da sessão), para mostrar na tela. */
export function anguloPrevisto(delta: number | undefined, l: { min: number; max: number; rest: number } | undefined) {
  if (!l || !Number.isFinite(delta)) return null;
  const a = Math.max(l.min, Math.min(l.max, l.rest)), s = Math.max(-1, Math.min(1, delta!));
  return Math.round(Math.max(l.min, Math.min(l.max, a + s * (s >= 0 ? l.max - a : a - l.min))));
}

// ------------------------------------------------------------------ seguir com o olhar
/** Eixos do olhar: olhos e pescoço (os mesmos que movem a câmera do robô). */
export const EIXOS_OLHAR = ["cabeca.olho_d_h", "cabeca.olho_e_h", "cabeca.olho_d_v", "cabeca.olho_e_v", "cabeca.pescoco_h", "cabeca.pescoco_v"];

/**
 * O robô segue com o olhar a pessoa marcada na tela: o erro é a distância do rosto dela até o centro
 * da imagem do olho. Os olhos corrigem rápido; o pescoço vai assumindo o desvio dos olhos aos poucos
 * (como uma pessoa: olha primeiro, depois vira a cabeça). Imagem do robô sem espelho: direita da imagem =
 * direita do robô. Sem alvo, segura. Ganhos pequenos porque o olho manda ~4 quadros por segundo.
 */
export class SeguidorOlhar {
  olhoH = 0; olhoV = 0; pescH = 0; pescV = 0;
  constructor(public ganhoOlho = 0.3, public ganhoPescoco = 0.12, public zonaMorta = 0.06) {}
  passo(alvo: { x: number; y: number } | null, op: { pescoco: boolean; inverterH?: boolean; inverterV?: boolean }) {
    if (!alvo) return null;
    const lim = (v: number) => Math.max(-1, Math.min(1, v));
    let ex = (alvo.x - 0.5) * 2, ey = -(alvo.y - 0.5) * 2;                 // + = direita / cima
    if (Math.abs(ex) < this.zonaMorta) ex = 0;
    if (Math.abs(ey) < this.zonaMorta) ey = 0;
    if (op.inverterH) ex = -ex;
    if (op.inverterV) ey = -ey;
    this.olhoH = lim(this.olhoH + this.ganhoOlho * ex);
    this.olhoV = lim(this.olhoV + this.ganhoOlho * ey);
    if (op.pescoco) {
      // O pescoço absorve o desvio dos olhos; os olhos voltam ao centro na mesma medida.
      const th = this.ganhoPescoco * this.olhoH, tv = this.ganhoPescoco * this.olhoV;
      this.pescH = lim(this.pescH + th); this.pescV = lim(this.pescV + tv);
      this.olhoH = lim(this.olhoH - th); this.olhoV = lim(this.olhoV - tv);
    }
    const d: Record<string, number> = {
      "cabeca.olho_d_h": this.olhoH, "cabeca.olho_e_h": this.olhoH, "cabeca.olho_d_v": this.olhoV, "cabeca.olho_e_v": this.olhoV,
    };
    if (op.pescoco) { d["cabeca.pescoco_h"] = this.pescH; d["cabeca.pescoco_v"] = this.pescV; }
    return d;
  }
  zerar() { this.olhoH = this.olhoV = this.pescH = this.pescV = 0; }
}

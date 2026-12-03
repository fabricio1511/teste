/**
 * Réplica da cabeça pelo rosto (pontos do Face Landmarker, 478 com íris), no método do projeto de
 * referência "cabeça" (cabeca_fluido.py, InMoov i2):
 *  - pescoço: posição do nariz no quadro + giro 3D (nariz entre as orelhas, nariz entre testa e queixo);
 *  - olhos: posição da íris entre os cantos do olho, somada à cabeça (sinergia 55% olho / 45% cabeça);
 *  - pálpebras: abertura de cada olho (EAR), independente (piscar um olho só);
 *  - mandíbula: abertura dos lábios; sobrancelhas/testa: altura da sobrancelha; bochechas/lábio: sorriso.
 * Diferença da referência: as distâncias são divididas pela altura do rosto (testa→queixo), então vale
 * igual com a pessoa perto da webcam ou longe da câmera do robô.
 *
 * Sinais no mesmo padrão da geometria do corpo: -1..1 (dois sentidos) ou 0..1 (um sentido), lado pelo
 * corpo da pessoa (olho esquerdo dela → eixo "_e"). Horizontal +: para a direita da pessoa. Vertical +: para cima.
 */
type P = { x: number; y: number; z?: number };

const NARIZ = 1, QUEIXO = 152, TESTA = 10, ORELHA_D = 234, ORELHA_E = 454;
const LABIO_SUP = 13, LABIO_INF = 14, BOCA_D = 61, BOCA_E = 291;
/** Olho direito da pessoa (lado esquerdo da imagem) e olho esquerdo (lado direito da imagem). */
const OLHO = {
  d: { ext: 33, int: 133, sup: 159, inf: 145, iris: 468, sobrancelha: 105 },
  e: { ext: 263, int: 362, sup: 386, inf: 374, iris: 473, sobrancelha: 334 },
} as const;

const limitar = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const mapear = (v: number, a: number, b: number, c: number, d: number) => (Math.abs(b - a) < 1e-9 ? c : c + (v - a) * (d - c) / (b - a));

export interface OpcoesCabeca {
  /** Ganho da cabeça (referência: 2,2). */
  sensibilidade?: number;
  /**
   * Peso da posição do nariz no quadro (referência: 0,55). Na câmera do próprio robô use 0: o robô
   * girando a cabeça muda onde a pessoa aparece, e isso viraria realimentação.
   */
  pesoPosicao?: number;
}

/** Sinais da cabeça a partir dos pontos do rosto; vazio se o rosto não tiver os 478 pontos. */
export function sinaisDaCabeca(pts: P[] | undefined, aspecto: number, op: OpcoesCabeca = {}) {
  const v: Record<string, number> = {};
  const marks: Record<string, { x: number; y: number }[]> = {};
  if (!pts || pts.length < 478) return { valores: v, marks };
  const sens = op.sensibilidade ?? 2.2, pesoPos = limitar(op.pesoPosicao ?? 0.55, 0, 1), pesoGiro = 1 - pesoPos;
  const dist = (a: P, b: P) => Math.hypot((a.x - b.x) * aspecto, a.y - b.y);
  const altura = dist(pts[TESTA], pts[QUEIXO]);
  if (altura < 0.02) return { valores: v, marks };
  const nariz = pts[NARIZ];

  // Pescoço. Imagem sem espelho: a direita da pessoa fica à esquerda da imagem.
  const dD = Math.abs(nariz.x - pts[ORELHA_D].x), dE = Math.abs(nariz.x - pts[ORELHA_E].x), total = dD + dE;
  const giroX = total > 0.001 ? (dD - dE) / total * 2 : 0;            // + = nariz para a direita da imagem
  const centroY = (pts[TESTA].y + pts[QUEIXO].y) / 2, altY = Math.abs(pts[QUEIXO].y - pts[TESTA].y);
  const giroY = altY > 0.001 ? (nariz.y - centroY) / (altY * 0.4) : 0; // + = para baixo
  const posX = (nariz.x - 0.5) * 2.5, posY = (nariz.y - 0.5) * 2.5;
  const pan = limitar(-(posX * pesoPos + giroX * pesoGiro) * sens, -1, 1);
  const tilt = limitar(-(posY * pesoPos + giroY * pesoGiro) * sens, -1, 1);
  v["cabeca.pescoco_h"] = pan;
  v["cabeca.pescoco_v"] = tilt;

  // Olhos: fração da íris entre os cantos (ao longo da imagem) e entre as pálpebras.
  let fx = 0, fy = 0;
  for (const o of [OLHO.d, OLHO.e]) {
    const x0 = Math.min(pts[o.ext].x, pts[o.int].x), x1 = Math.max(pts[o.ext].x, pts[o.int].x);
    fx += x1 - x0 > 1e-4 ? (pts[o.iris].x - x0) / (x1 - x0) : 0.5;
    const y0 = pts[o.sup].y, y1 = pts[o.inf].y;
    fy += Math.abs(y1 - y0) > 1e-4 ? (pts[o.iris].y - y0) / (y1 - y0) : 0.5;
  }
  const olharX = -limitar(mapear(fx / 2, 0.32, 0.68, -1, 1), -1, 1);  // + = para a direita da pessoa
  const olharY = -limitar(mapear(fy / 2, 0.32, 0.68, -1, 1), -1, 1);  // + = para cima
  const olhoH = limitar(olharX * 0.55 + pan * 0.45, -1, 1), olhoV = limitar(olharY * 0.55 + tilt * 0.45, -1, 1);

  for (const lado of ["e", "d"] as const) {
    const o = OLHO[lado];
    v[`cabeca.olho_${lado}_h`] = olhoH;
    v[`cabeca.olho_${lado}_v`] = olhoV;
    // Pálpebras: EAR (abertura/largura) 0,13 fechado → 0,28 aberto; sinal 1 = fechado.
    const ear = dist(pts[o.sup], pts[o.inf]) / Math.max(1e-4, dist(pts[o.ext], pts[o.int]));
    const fechado = 1 - limitar(mapear(ear, 0.13, 0.28, 0, 1), 0, 1);
    v[`cabeca.palpebra_sup_${lado}`] = fechado;
    v[`cabeca.palpebra_inf_${lado}`] = fechado;
    // Sobrancelha: distância sobrancelha→pálpebra superior / altura do rosto.
    const sob = limitar(mapear(Math.abs(pts[o.sobrancelha].y - pts[o.sup].y) / altura, 0.07, 0.19, -1, 1), -1, 1);
    v[`cabeca.sobrancelha_${lado}`] = sob;
    v[`cabeca.testa_${lado}`] = Math.max(0, sob);
  }

  // Boca: abertura dos lábios e sorriso (cantos acima do centro do lábio), pela altura do rosto.
  const abertura = dist(pts[LABIO_SUP], pts[LABIO_INF]) / altura;
  v["cabeca.mandibula"] = limitar(mapear(abertura, 0.03, 0.2, 0, 1), 0, 1);
  const sorriso = limitar(mapear((pts[LABIO_SUP].y - (pts[BOCA_D].y + pts[BOCA_E].y) / 2) / altura, -0.014, 0.1, 0, 1), 0, 1);
  v["cabeca.bochecha_e"] = sorriso;
  v["cabeca.bochecha_d"] = sorriso;
  v["cabeca.labio"] = sorriso;

  // Traços para a tela (mesmos contornos usados antes).
  const caminhos: Record<string, number[]> = {
    bochecha_e: [454, 425, 291], bochecha_d: [234, 205, 61],
    sobrancelha_e: [276, 283, 282, 295, 285], sobrancelha_d: [46, 53, 52, 65, 55],
    testa_e: [10, 338, 297, 332], testa_d: [10, 109, 67, 103],
    palpebra_sup_e: [362, 385, 386, 387, 263], palpebra_inf_e: [362, 380, 374, 373, 263],
    palpebra_sup_d: [33, 160, 159, 158, 133], palpebra_inf_d: [33, 144, 145, 153, 133],
    olho_e_h: [362, 473, 263], olho_e_v: [386, 473, 374], olho_d_h: [33, 468, 133], olho_d_v: [159, 468, 145],
    labio: [61, 39, 0, 269, 291], mandibula: [61, 17, 291, 152, 61], pescoco_h: [234, 1, 454], pescoco_v: [10, 1, 152],
  };
  for (const [id, idx] of Object.entries(caminhos)) marks["cabeca." + id] = idx.map((i) => ({ x: pts[i].x, y: pts[i].y }));
  return { valores: v, marks };
}

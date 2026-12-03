/**
 * Quem pode controlar o robô pela câmera.
 *
 * O robô nunca pode ser o próprio meio de controle: numa câmera externa ele aparece como um humanoide
 * (rosto, ombros, mãos) e o MediaPipe o reconhece como pessoa; na câmera do próprio robô os braços dele
 * entram pela borda da imagem. Aqui tudo o que cai numa "zona do robô" marcada pelo operador sai dos
 * resultados antes da geometria: não conta como operador nem como segunda pessoa (que pausaria o controle).
 * Coordenadas normalizadas da imagem original (0..1), sem espelhamento.
 */
type P = { x: number; y: number; z?: number; visibility?: number };
export interface Zona { x: number; y: number; w: number; h: number }

export const dentroDe = (p: P | undefined, z: Zona) => !!p && p.x >= z.x && p.x <= z.x + z.w && p.y >= z.y && p.y <= z.y + z.h;
const naZona = (p: P | undefined, zonas: Zona[]) => zonas.some((z) => dentroDe(p, z));

/** Centro do tronco (ombros e quadris visíveis), ou dos ombros, ou o nariz. */
export function centroDaPose(lm: P[]): P | undefined {
  const vis = (i: number) => lm[i] && (lm[i].visibility ?? 1) >= 0.5;
  const pts = [11, 12, 23, 24].filter(vis).map((i) => lm[i]);
  if (pts.length >= 2) return { x: pts.reduce((n, p) => n + p.x, 0) / pts.length, y: pts.reduce((n, p) => n + p.y, 0) / pts.length };
  return vis(0) ? lm[0] : lm[11] ?? lm[0];
}

/** Mantém só os itens cujo índice passa no teste, em todos os campos paralelos do resultado. */
function filtrarPorIndice<T extends Record<string, any>>(r: T, campos: string[], manter: (i: number) => boolean): T {
  const n = r?.[campos[0]]?.length ?? 0;
  const idx = Array.from({ length: n }, (_, i) => i).filter(manter);
  if (idx.length === n) return r;
  const out: Record<string, any> = { ...r };
  for (const c of campos) if (Array.isArray(r[c])) out[c] = idx.map((i) => r[c][i]);
  return out as T;
}

/**
 * Tira pessoas, mãos e rostos dentro das zonas excluídas. Pessoa: pelo centro do tronco. Mão: pelo
 * punho. Rosto: pela ponta do nariz. Sem zonas, devolve os mesmos objetos.
 */
export function excluirZonas<A, B, C>(rPose: A, rMaos: B, rRosto: C, zonas: Zona[]): { rPose: A; rMaos: B; rRosto: C } {
  if (!zonas.length) return { rPose, rMaos, rRosto };
  const pose = rPose as any, maos = rMaos as any, rosto = rRosto as any;
  return {
    rPose: filtrarPorIndice(pose, ["landmarks", "worldLandmarks"], (i) => !naZona(centroDaPose(pose.landmarks[i] || []), zonas)) as A,
    rMaos: filtrarPorIndice(maos, ["landmarks", "worldLandmarks", "handedness", "handednesses"], (i) => !naZona(maos.landmarks[i]?.[0], zonas)) as B,
    rRosto: filtrarPorIndice(rosto, ["faceLandmarks", "faceBlendshapes", "facialTransformationMatrixes"], (i) => !naZona(rosto.faceLandmarks[i]?.[1], zonas)) as C,
  };
}

/** Retângulo normalizado a partir de dois cantos (em qualquer ordem), limitado à imagem. */
export function zonaEntre(a: P, b: P): Zona {
  const x0 = Math.max(0, Math.min(a.x, b.x)), y0 = Math.max(0, Math.min(a.y, b.y));
  const x1 = Math.min(1, Math.max(a.x, b.x)), y1 = Math.min(1, Math.max(a.y, b.y));
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}

const CHAVE = "robertron.zonasRobo";
/** Zonas salvas neste aparelho (só conveniência local; nada vai ao robô). */
export function lerZonas(onde: string): Zona[] {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE + "." + onde) || "[]");
    return Array.isArray(v) ? v.filter((z) => [z?.x, z?.y, z?.w, z?.h].every((n) => Number.isFinite(n)) && z.w > 0.02 && z.h > 0.02) : [];
  } catch { return []; }
}
export function salvarZonas(onde: string, zonas: Zona[]) {
  try { localStorage.setItem(CHAVE + "." + onde, JSON.stringify(zonas)); } catch { /* armazenamento indisponível */ }
}

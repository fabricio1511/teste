import { describe, expect, it } from "vitest";
import { sinaisDaCabeca } from "../src/app/cabecaGeometria";

/** Rosto sintético de frente, olhos abertos, boca fechada, íris no centro (478 pontos). */
function rosto(op: { nariz?: number; irisX?: number; olhoEFechado?: boolean; boca?: number; sobrancelha?: number } = {}) {
  const p = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5, z: 0 }));
  const set = (i: number, x: number, y: number) => { p[i] = { x, y, z: 0 }; };
  set(10, 0.5, 0.2); set(152, 0.5, 0.8);                 // testa, queixo (altura 0,6)
  set(234, 0.35, 0.45); set(454, 0.65, 0.45);           // orelhas
  set(1, 0.5 + (op.nariz ?? 0), 0.5);                   // nariz
  // olho direito da pessoa (esquerda da imagem) e esquerdo (direita da imagem)
  set(33, 0.38, 0.4); set(133, 0.46, 0.4); set(159, 0.42, 0.385); set(145, 0.42, 0.415);
  set(263, 0.62, 0.4); set(362, 0.54, 0.4); set(386, 0.58, op.olhoEFechado ? 0.398 : 0.385); set(374, 0.58, op.olhoEFechado ? 0.402 : 0.415);
  const ix = op.irisX ?? 0;
  set(468, 0.42 + ix, 0.4); set(473, 0.58 + ix, 0.4);
  set(105, 0.42, 0.385 - (op.sobrancelha ?? 0.078)); set(334, 0.58, 0.385 - (op.sobrancelha ?? 0.078));
  set(13, 0.5, 0.66); set(14, 0.5, 0.66 + (op.boca ?? 0.005)); set(61, 0.45, 0.665); set(291, 0.55, 0.665);
  return p;
}

describe("cabeça pelo rosto (método da referência)", () => {
  it("de frente e parado: tudo perto do neutro", () => {
    const { valores: v } = sinaisDaCabeca(rosto(), 1, { pesoPosicao: 0 });
    expect(Math.abs(v["cabeca.pescoco_h"])).toBeLessThan(0.05);
    expect(Math.abs(v["cabeca.olho_e_h"])).toBeLessThan(0.05);
    expect(v["cabeca.palpebra_sup_e"]).toBeLessThan(0.2);
    expect(v["cabeca.mandibula"]).toBe(0);
  });
  it("virar para a própria direita (nariz para a esquerda da imagem) dá horizontal positivo", () => {
    expect(sinaisDaCabeca(rosto({ nariz: -0.06 }), 1, { pesoPosicao: 0 }).valores["cabeca.pescoco_h"]).toBeGreaterThan(0.3);
    expect(sinaisDaCabeca(rosto({ nariz: 0.06 }), 1, { pesoPosicao: 0 }).valores["cabeca.pescoco_h"]).toBeLessThan(-0.3);
  });
  it("íris para a esquerda da imagem = olhar para a direita da pessoa (olhos somam com a cabeça)", () => {
    expect(sinaisDaCabeca(rosto({ irisX: -0.025 }), 1, { pesoPosicao: 0 }).valores["cabeca.olho_d_h"]).toBeGreaterThan(0.3);
  });
  it("piscar um olho só: só a pálpebra daquele lado fecha", () => {
    const { valores: v } = sinaisDaCabeca(rosto({ olhoEFechado: true }), 1);
    expect(v["cabeca.palpebra_sup_e"]).toBeGreaterThan(0.8);
    expect(v["cabeca.palpebra_sup_d"]).toBeLessThan(0.2);
  });
  it("boca aberta e sobrancelha erguida", () => {
    const { valores: v } = sinaisDaCabeca(rosto({ boca: 0.1, sobrancelha: 0.12 }), 1);
    expect(v["cabeca.mandibula"]).toBeGreaterThan(0.5);
    expect(v["cabeca.sobrancelha_e"]).toBeGreaterThan(0.5);
    expect(v["cabeca.testa_e"]).toBeGreaterThan(0.5);
  });
  it("sem os 478 pontos não inventa nada", () => {
    expect(sinaisDaCabeca(Array.from({ length: 468 }, () => ({ x: .5, y: .5 })), 1).valores).toEqual({});
  });
});

import { describe, expect, it } from "vitest";
import { centroDaPose, excluirZonas, zonaEntre } from "../src/app/operador";
import { AnimadorCena, casarMaos, lerpPontos } from "../src/app/desenhoCamera";

const corpo = (cx: number, cy: number) => {
  const lm = Array.from({ length: 33 }, () => ({ x: cx, y: cy, z: 0, visibility: 1 }));
  lm[11] = { x: cx - .05, y: cy - .1, z: 0, visibility: 1 }; lm[12] = { x: cx + .05, y: cy - .1, z: 0, visibility: 1 };
  lm[23] = { x: cx - .04, y: cy + .1, z: 0, visibility: 1 }; lm[24] = { x: cx + .04, y: cy + .1, z: 0, visibility: 1 };
  return lm;
};
const mao = (x: number, y: number) => Array.from({ length: 21 }, () => ({ x, y, z: 0 }));

describe("zona do robô: o próprio robô nunca vira operador", () => {
  const robo = zonaEntre({ x: 0.6, y: 0.1 }, { x: 0.95, y: 0.95 });

  it("pessoa, mão e rosto dentro da zona saem; o operador fica (e deixa de ser 'várias pessoas')", () => {
    const rPose = { landmarks: [corpo(0.3, 0.5), corpo(0.78, 0.5)], worldLandmarks: [["op"], ["robo"]] };
    const rMaos = { landmarks: [mao(0.3, 0.6), mao(0.8, 0.6)], worldLandmarks: [["m1"], ["m2"]], handedness: [["e"], ["d"]] };
    const rosto = Array.from({ length: 478 }, () => ({ x: 0.8, y: 0.3 }));
    const rRosto = { faceLandmarks: [rosto], faceBlendshapes: [{ categories: [] }] };
    const r = excluirZonas(rPose, rMaos, rRosto, [robo]);
    expect(r.rPose.landmarks).toHaveLength(1);
    expect(r.rPose.worldLandmarks).toEqual([["op"]]);
    expect(r.rMaos.landmarks).toHaveLength(1);
    expect(r.rMaos.handedness).toEqual([["e"]]);
    expect(r.rRosto.faceLandmarks).toHaveLength(0);
    expect(r.rRosto.faceBlendshapes).toHaveLength(0);
  });

  it("sem zonas, nada muda (mesmos objetos)", () => {
    const rPose = { landmarks: [corpo(0.5, 0.5)], worldLandmarks: [[]] };
    const r = excluirZonas(rPose, { landmarks: [] }, { faceLandmarks: [] }, []);
    expect(r.rPose).toBe(rPose);
  });

  it("centro do tronco e retângulo em qualquer sentido", () => {
    expect(centroDaPose(corpo(0.4, 0.5))).toMatchObject({ x: 0.4, y: 0.5 });
    expect(zonaEntre({ x: 0.9, y: 0.8 }, { x: 0.2, y: -0.1 })).toEqual({ x: 0.2, y: 0, w: 0.7, h: 0.8 });
  });
});

describe("rastros fluidos", () => {
  it("interpola entre dois resultados da IA e casa as mãos pelo punho", () => {
    expect(lerpPontos([{ x: 0, y: 0 }], [{ x: 1, y: 2 }], 0.5)).toEqual([{ x: 0.5, y: 1, visibility: undefined }]);
    const a = [mao(0.2, 0.5), mao(0.8, 0.5)], b = [mao(0.81, 0.5), mao(0.21, 0.5)];
    expect(casarMaos(a, b)).toEqual([a[1], a[0]]);
  });

  it("o desenho anda entre os resultados (não pula) e chega no último", () => {
    const an = new AnimadorCena();
    const cena = (x: number) => ({ marks: { "braco_e.biceps": [{ x, y: 0.5 }, { x: x + .1, y: 0.5 }] }, ativos: new Set<string>(), destaque: "braco_e.biceps", ambiguo: false, semOperador: false });
    an.empurrar(cena(0.2), 0);
    an.empurrar(cena(0.2), 50);
    an.empurrar(cena(0.6), 100);
    const meio = an.amostrar(125)!.marks["braco_e.biceps"][0].x;
    const fim = an.amostrar(400)!.marks["braco_e.biceps"][0].x;
    expect(meio).toBeGreaterThan(0.2);
    expect(meio).toBeLessThan(fim);
    expect(an.caudaAtual().get("braco_e.biceps")?.length).toBeGreaterThan(0);
  });
});

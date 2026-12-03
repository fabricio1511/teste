import { describe, expect, it } from "vitest";
import { ancorasReplica, anguloPrevisto, completarQuadris, ignorarMembrosDoRobo, SeguidorOlhar, deltasDaPose, escolherPessoa, espelharEixo, FORA_DA_REPLICA, isolarPessoa, MOVE_CAMERA, saltosReplica } from "../src/app/replica";

/** Pessoa com ombros centrados em (cx, 0.4) e largura w. */
const pessoa = (cx: number, w: number) => {
  const lm = Array.from({ length: 33 }, () => ({ x: cx, y: 0.5, z: 0, visibility: 1 }));
  lm[11] = { x: cx + w / 2, y: 0.4, z: 0, visibility: 1 }; lm[12] = { x: cx - w / 2, y: 0.4, z: 0, visibility: 1 };
  lm[0] = { x: cx, y: 0.25, z: 0, visibility: 1 };
  return lm;
};

describe("o robô nunca vira o próprio controle", () => {
  it("braço do robô entrando pela borda (sem rosto acima dos ombros) não é escolhido", () => {
    const braco = pessoa(0.5, 0.3); braco[0] = { x: 0.5, y: 0.95, z: 0, visibility: 0.2 };
    expect(escolherPessoa([braco], null, 4 / 3)).toBe(-1);
    expect(escolherPessoa([braco, pessoa(0.3, 0.2)], null, 4 / 3)).toBe(1);
  });
});

describe("escolher a pessoa", () => {
  it("sem histórico, segue a mais próxima (ombros mais largos)", () => {
    expect(escolherPessoa([pessoa(0.2, 0.1), pessoa(0.7, 0.25)], null, 4 / 3)).toBe(1);
  });
  it("mantém a mesma pessoa mesmo que outra chegue mais perto", () => {
    expect(escolherPessoa([pessoa(0.21, 0.12), pessoa(0.7, 0.3)], { x: 0.2, y: 0.4 }, 4 / 3)).toBe(0);
  });
  it("não troca para uma pessoa distante quando o operador some", () => {
    expect(escolherPessoa([pessoa(0.7, 0.25)], { x: 0.2, y: 0.4 }, 4 / 3)).toBe(-1);
  });
  it("ninguém com ombros visíveis: -1", () => {
    expect(escolherPessoa([], null, 1)).toBe(-1);
  });
  it("isola a pessoa e o rosto mais perto do nariz dela", () => {
    const rosto = (x: number) => Array.from({ length: 478 }, () => ({ x, y: 0.25, z: 0 }));
    const r = isolarPessoa({ landmarks: [pessoa(0.2, 0.1), pessoa(0.7, 0.25)], worldLandmarks: [[], []] },
      { faceLandmarks: [rosto(0.2), rosto(0.7)], faceBlendshapes: ["a", "b"] }, 1);
    expect(r.pose.landmarks.length).toBe(1);
    expect(r.rosto.faceBlendshapes).toEqual(["b"]);
  });
});

describe("espelho e alvos", () => {
  it("troca esquerdo e direito em todos os eixos", () => {
    expect(espelharEixo("braco_e.biceps")).toBe("braco_d.biceps");
    expect(espelharEixo("estomago.lateral_d")).toBe("estomago.lateral_e");
    expect(espelharEixo("cabeca.olho_e_h")).toBe("cabeca.olho_d_h");
    expect(espelharEixo("cabeca.sobrancelha_d")).toBe("cabeca.sobrancelha_e");
    expect(espelharEixo("cabeca.mandibula")).toBe("cabeca.mandibula");
    expect(espelharEixo("estomago.tronco")).toBe("estomago.tronco");
  });

  it("pose absoluta: dobrar o bíceps vai para o lado certo; sem espelho, mesmo lado", () => {
    const eixos = new Set(["braco_e.biceps", "braco_d.biceps"]);
    expect(deltasDaPose({ "braco_e.biceps": 0.6 }, eixos, false)).toEqual({ "braco_e.biceps": -0.6 });
    expect(deltasDaPose({ "braco_e.biceps": 0.6 }, eixos, true)).toEqual({ "braco_d.biceps": -0.6 });
  });

  it("no espelho, horizontal troca de sinal; eixos fora da lista ficam de fora", () => {
    const eixos = new Set(["braco_e.punho", "cabeca.mandibula"]);
    expect(deltasDaPose({ "braco_d.punho": 0.4, "cabeca.mandibula": 0.5, "cabeca.pescoco_h": 0.3 }, eixos, true))
      .toEqual({ "braco_e.punho": -0.4, "cabeca.mandibula": 0.5 });
  });

  it("o tronco (inclinação e rotação) fica fora da réplica, na webcam e nos olhos", () => {
    const eixos = new Set(["estomago.tronco", "estomago.rotacao", "estomago.frente_e"]);
    expect(deltasDaPose({ "estomago.tronco": 0.4, "estomago.rotacao": 0.4, "estomago.frente_e": 0.5 }, eixos, false))
      .toEqual({ "estomago.frente_e": -0.5 });
    expect(FORA_DA_REPLICA.test("estomago.tronco")).toBe(true);
    expect(FORA_DA_REPLICA.test("estomago.lateral_d")).toBe(false);
  });

  it("rotação do ombro e do tronco nunca entram, mesmo se vierem na lista", () => {
    const eixos = new Set(["braco_e.rotacao", "braco_d.rotacao", "estomago.rotacao", "braco_d.biceps"]);
    expect(deltasDaPose({ "braco_e.rotacao": 0.7, "braco_d.rotacao": 0.7, "estomago.rotacao": 0.5, "braco_e.biceps": 0.6 }, eixos, true))
      .toEqual({ "braco_d.biceps": -0.6 });
    expect(FORA_DA_REPLICA.test("braco_e.rotacao")).toBe(true);
    expect(FORA_DA_REPLICA.test("braco_e.biceps")).toBe(false);
  });

  it("pescoço e olhos são os eixos que movem a câmera", () => {
    expect(MOVE_CAMERA.test("cabeca.pescoco_h")).toBe(true);
    expect(MOVE_CAMERA.test("cabeca.olho_d_v")).toBe(true);
    expect(MOVE_CAMERA.test("cabeca.mandibula")).toBe(false);
  });
});

describe("quadris fora do quadro", () => {
  it("estima os quadris abaixo dos ombros e avisa", () => {
    const img = pessoa(0.5, 0.2); img[23] = { ...img[23], visibility: 0.1 }; img[24] = { ...img[24], visibility: 0.1 };
    const mundo = pessoa(0, 0.35);
    const r = completarQuadris({ landmarks: [img], worldLandmarks: [mundo] });
    expect(r.estimado).toBe(true);
    expect(r.pose.landmarks[0][23].y).toBeGreaterThan(img[11].y);
    expect(r.pose.worldLandmarks[0][24].y).toBeCloseTo(mundo[12].y + 0.5);
    expect(r.pose.landmarks[0][23].visibility).toBe(1);
  });
  it("com quadris visíveis, não mexe", () => {
    const img = pessoa(0.5, 0.2);
    const r = completarQuadris({ landmarks: [img], worldLandmarks: [pessoa(0, 0.35)] });
    expect(r.estimado).toBe(false);
    expect(r.pose.landmarks[0]).toBe(img);
  });
});

describe("âncora da réplica e saltos ao iniciar", () => {
  // Valores da calibração em uso (revisão 51).
  const limites = {
    "estomago.frente_d": { min: 30, max: 180, rest: 90 },
    "braco_e.biceps": { min: 80, max: 150, rest: 130 },
    "braco_e.punho": { min: 0, max: 180, rest: 180 },
    "cabeca.mandibula": { min: 115, max: 160, rest: 125 },
  };
  const catalogo = { "estomago.frente_d": { initial: 177 }, "braco_e.biceps": { initial: 150 }, "braco_e.punho": { initial: 155 }, "cabeca.mandibula": { initial: 115 } };

  it("eixos de um sentido ancoram na posição inicial (repouso real); os de dois sentidos no neutro", () => {
    const a = ancorasReplica(limites, catalogo);
    expect(a["estomago.frente_d"].rest).toBe(177);
    expect(a["braco_e.biceps"].rest).toBe(150);
    expect(a["cabeca.mandibula"].rest).toBe(115);
    expect(a["braco_e.punho"].rest).toBe(180);
    expect(a["estomago.frente_d"].min).toBe(30);
  });

  it("com a âncora corrigida, o braço abaixado não salta; âncora longe da posição atual é listada", () => {
    const comandado: Record<string, number> = { "estomago.frente_d": 177, "braco_e.biceps": 150, "braco_e.punho": 155, "cabeca.mandibula": 115 };
    expect(saltosReplica(ancorasReplica(limites, catalogo), (j) => comandado[j])).toEqual([{ junta: "braco_e.punho", de: 155, para: 180 }]);
    // Antes (âncora = neutro 90): a elevação frontal subiria 87° ao iniciar.
    expect(saltosReplica(limites, (j) => comandado[j])[0]).toEqual({ junta: "estomago.frente_d", de: 177, para: 90 });
    expect(saltosReplica(limites, () => undefined)).toEqual([]);
  });
});

describe("membros do próprio robô na câmera dos olhos", () => {
  // Pessoa a uns metros: ombros de 0,2 de largura; braço esquerdo normal, direito "grudado" no braço do robô.
  const pessoa = () => {
    const lm = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility: 1 }));
    lm[11] = { x: 0.6, y: 0.4, z: 0, visibility: 1 }; lm[12] = { x: 0.4, y: 0.4, z: 0, visibility: 1 };
    lm[13] = { x: 0.65, y: 0.55, z: 0, visibility: 1 }; lm[15] = { x: 0.66, y: 0.68, z: 0, visibility: 1 };
    lm[14] = { x: 0.35, y: 0.55, z: 0, visibility: 1 }; lm[16] = { x: 0.1, y: 1.3, z: 0, visibility: 1 };   // antebraço enorme, saindo da imagem
    return { landmarks: [lm], worldLandmarks: [lm.map((p) => ({ ...p }))] };
  };
  const mao = (x: number, y: number, tam: number) => ({ landmarks: [Array.from({ length: 21 }, (_, i) => ({ x: x + (i % 5) * tam / 4, y: y + Math.floor(i / 5) * tam / 4 }))] });

  it("segmento desproporcional (colado na câmera) apaga aquele braço; o outro continua", () => {
    const r = ignorarMembrosDoRobo(pessoa(), { landmarks: [] }, 1);
    expect(r.ignorados).toEqual(["d"]);
    expect(r.pose.landmarks[0][16].visibility).toBe(0);
    expect(r.pose.landmarks[0][14].visibility).toBe(0);
    expect(r.pose.worldLandmarks![0][16].visibility).toBe(0);
    expect(r.pose.landmarks[0][15].visibility).toBe(1);
  });

  it("mão gigante (do robô, perto da câmera) sai; mão da pessoa fica", () => {
    const maos = { landmarks: [...mao(0.6, 0.66, 0.06).landmarks, ...mao(0.1, 0.5, 0.4).landmarks], handedness: [["e"], ["d"]] };
    const r = ignorarMembrosDoRobo(pessoa(), maos, 1);
    expect(r.maos.landmarks).toHaveLength(1);
    expect(r.maos.handedness).toEqual([["e"]]);
    expect(r.maosIgnoradas).toBe(1);
  });

  it("cotovelo ou punho numa zona do robô marcada: braço ignorado", () => {
    const p = pessoa(); p.landmarks[0][16] = { x: 0.3, y: 0.68, z: 0, visibility: 1 };
    const r = ignorarMembrosDoRobo(p, { landmarks: [] }, 1, [{ x: 0.6, y: 0.6, w: 0.2, h: 0.2 }]);
    expect(r.ignorados).toEqual(["e"]);
    expect(ignorarMembrosDoRobo(p, { landmarks: [] }, 1).ignorados).toEqual([]);
  });
});

describe("seguir com o olhar a pessoa marcada", () => {
  it("pessoa à direita da imagem: olhos vão para a direita, o pescoço assume aos poucos", () => {
    const s = new SeguidorOlhar();
    let d = s.passo({ x: 0.9, y: 0.5 }, { pescoco: true })!;
    expect(d["cabeca.olho_d_h"]).toBeGreaterThan(0);
    expect(d["cabeca.pescoco_h"]).toBeGreaterThan(0);
    for (let i = 0; i < 10; i++) d = s.passo({ x: 0.9, y: 0.5 }, { pescoco: true })!;
    expect(d["cabeca.pescoco_h"]).toBeGreaterThan(0.2);
    expect(d["cabeca.olho_e_v"]).toBe(0);
  });
  it("centro (zona morta) não mexe; sem alvo segura; inverter troca o sentido; sem pescoço só os olhos", () => {
    const s = new SeguidorOlhar();
    expect(s.passo({ x: 0.52, y: 0.48 }, { pescoco: true })!["cabeca.olho_d_h"]).toBe(0);
    expect(s.passo(null, { pescoco: true })).toBeNull();
    const d = s.passo({ x: 0.9, y: 0.2 }, { pescoco: false, inverterH: true })!;
    expect(d["cabeca.olho_d_h"]).toBeLessThan(0);
    expect(d["cabeca.olho_d_v"]).toBeGreaterThan(0);
    expect("cabeca.pescoco_h" in d).toBe(false);
  });
});

describe("ângulo previsto (mesma conta da sessão)", () => {
  it("dois sentidos a partir da âncora, limitado à faixa", () => {
    const l = { min: 40, max: 150, rest: 100 };
    expect(anguloPrevisto(0, l)).toBe(100);
    expect(anguloPrevisto(1, l)).toBe(150);
    expect(anguloPrevisto(-0.5, l)).toBe(70);
    expect(anguloPrevisto(undefined, l)).toBeNull();
  });
});

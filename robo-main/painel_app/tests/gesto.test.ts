import { describe, expect, it } from "vitest";
import { filtrarSalto, TECLAS_DE_SALTO, type Gesto } from "../src/app/gesto";

/** Simula um toque: primeiro valor, depois o arraste. Devolve os valores que chegariam ao robô. */
function toque(atual: number, valores: number[], max = 8) {
  let g: Gesto = "inicio"; const enviados: number[] = [];
  for (const v of valores) { const r = filtrarSalto(g, v, atual, max); g = r.gesto; if (r.aceitar) { enviados.push(v); atual = v; } }
  return enviados;
}

describe("deslizantes que movem o robô", () => {
  it("toque na trilha longe do marcador é ignorado por inteiro", () => {
    expect(toque(177, [90])).toEqual([]);
    expect(toque(177, [90, 92, 95, 100])).toEqual([]);
  });
  it("arrastar a partir do marcador segue livre, inclusive passos grandes depois do início", () => {
    expect(toque(177, [176, 170, 150, 120])).toEqual([176, 170, 150, 120]);
  });
  it("teclado (fora de toque) passa; teclas de salto ficam bloqueadas", () => {
    expect(filtrarSalto("livre", 178, 177, 8).aceitar).toBe(true);
    expect([...TECLAS_DE_SALTO].sort()).toEqual(["End", "Home", "PageDown", "PageUp"]);
  });
});

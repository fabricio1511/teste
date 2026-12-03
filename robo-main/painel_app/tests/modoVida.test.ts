import { expect, it, vi } from "vitest";
import { ModoVida } from "../src/app/modoVida";

it("acompanha a pessoa, cumpre uma vez e volta a cumprimentar após a ausência", () => {
  const vida = new ModoVida();
  const pessoa = { x: 0.25, y: 0.45 };
  const primeiro = vida.passo(pessoa, 100);
  expect(primeiro.valores["cabeca.olho_d_h"]).toBeGreaterThan(0);
  expect(primeiro.cumprimentar).toBe(false);
  expect(vida.passo(pessoa, 751).cumprimentar).toBe(true);
  expect(vida.passo(pessoa, 1100).valores["cabeca.pescoco_v"]).toBeLessThan(0);
  expect(vida.passo(pessoa, 1200).cumprimentar).toBe(false);
  expect(vida.passo(null, 14000).valores["cabeca.pescoco_h"]).toBeUndefined();
  expect(vida.passo(pessoa, 14100).cumprimentar).toBe(false);
  expect(vida.passo(pessoa, 14800).cumprimentar).toBe(true);
});

it("abre as pálpebras depois de piscar mesmo sem pessoa na imagem", () => {
  const aleatorio = vi.spyOn(Math, "random").mockReturnValue(0);
  try {
    const vida = new ModoVida();
    const palpebra = "cabeca.palpebra_sup_e";
    expect(vida.passo(null, 1).valores[palpebra]).toBe(0);
    vida.passo(null, 3201);
    expect(vida.passo(null, 3526).valores[palpebra]).toBeCloseTo(0.65);
    expect(vida.passo(null, 3851).valores[palpebra]).toBe(0);
  } finally {
    aleatorio.mockRestore();
  }
});

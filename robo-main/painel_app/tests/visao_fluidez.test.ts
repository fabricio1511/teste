import { describe, expect, it } from "vitest";
import { assinatura, interpolarPontos } from "../src/app/visao";

describe("quadro novo ou repetido", () => {
  it("mesmos bytes = mesma assinatura (servidor repetindo o último quadro)", () => {
    const a = new Uint8Array([0xff, 0xd8, 1, 2, 3, 0xff, 0xd9]);
    expect(assinatura(a)).toBe(assinatura(a.slice()));
  });
  it("um byte diferente ou tamanho diferente = quadro novo", () => {
    const a = new Uint8Array([0xff, 0xd8, 1, 2, 3, 0xff, 0xd9]);
    const b = a.slice(); b[3] = 9;
    expect(assinatura(a)).not.toBe(assinatura(b));
    expect(assinatura(a)).not.toBe(assinatura(a.slice(0, 6)));
  });
});

describe("esqueleto suave entre quadros", () => {
  const a = [{ x: 0, y: 0, visibility: 1 }, { x: 1, y: 1, visibility: 1 }];
  const b = [{ x: 1, y: 0.5, visibility: 0.9 }, { x: 0, y: 1, visibility: 0.9 }];
  it("no meio da transição fica no meio do caminho e mantém a visibilidade nova", () => {
    expect(interpolarPontos(a, b, 0.5)).toEqual([{ x: 0.5, y: 0.25, visibility: 0.9 }, { x: 0.5, y: 1, visibility: 0.9 }]);
  });
  it("fim da transição, sem anterior ou com contagem diferente: usa o quadro novo", () => {
    expect(interpolarPontos(a, b, 1)).toBe(b);
    expect(interpolarPontos(null, b, 0.3)).toBe(b);
    expect(interpolarPontos([a[0]], b, 0.3)).toBe(b);
  });
});

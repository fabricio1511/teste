import { describe, expect, it } from "vitest";
import { UmEuro, ZonaMorta } from "../src/app/filtros";

describe("One Euro", () => {
  it("parado com tremor: reduz bem a variação", () => {
    const f = new UmEuro();
    let max = -Infinity, min = Infinity;
    for (let i = 0; i < 120; i++) {
      const y = f.filtrar(0.5 + (i % 2 ? 0.03 : -0.03), i * 66);
      if (i > 30) { max = Math.max(max, y); min = Math.min(min, y); }
    }
    expect(max - min).toBeLessThan(0.02);      // tremor de 0,06 vira menos de 0,02
  });

  it("movimento rápido: acompanha com pouco atraso", () => {
    const f = new UmEuro();
    for (let i = 0; i < 20; i++) f.filtrar(0, i * 66);
    let y = 0;
    for (let i = 20; i < 26; i++) y = f.filtrar(1, i * 66);   // degrau, 6 quadros (~0,4 s)
    expect(y).toBeGreaterThan(0.85);
  });

  it("primeiro valor passa direto; tempo que volta reinicia", () => {
    const f = new UmEuro();
    expect(f.filtrar(0.3, 100)).toBe(0.3);
    expect(f.filtrar(0.9, 50)).toBe(0.9);
  });
});

describe("zona morta com histerese", () => {
  it("perto de zero vira 0 e só sai com folga, sem degrau", () => {
    const z = new ZonaMorta(0.04, 0.07);
    expect(z.aplicar(0.05)).toBe(0);
    expect(z.aplicar(0.08)).toBeGreaterThan(0);
    expect(z.aplicar(0.08)).toBeLessThan(0.05);
    expect(z.aplicar(0.05)).toBeGreaterThan(0);   // já fora: continua até cair abaixo da entrada
    expect(z.aplicar(0.03)).toBe(0);
    expect(z.aplicar(-1)).toBe(-1);
  });
});

import { EIXOS_OLHAR, type Centro } from "./replica";

const PALPEBRAS = ["cabeca.palpebra_sup_e", "cabeca.palpebra_inf_e", "cabeca.palpebra_sup_d", "cabeca.palpebra_inf_d"];
export const EIXOS_VIDA = new Set([...EIXOS_OLHAR, ...PALPEBRAS]);

export class ModoVida {
  private proximoPiscar = 0;
  private piscouEm = -Infinity;
  private chegouEm = -Infinity;
  private viuEm = -Infinity;
  private cumprimentouEm = -Infinity;

  passo(alvo: Centro | null, agora: number) {
    if (agora >= this.proximoPiscar) {
      if (this.proximoPiscar) this.piscouEm = agora;
      this.proximoPiscar = agora + 3200 + Math.random() * 2400;
    }
    const valores: Record<string, number> = {};
    const fasePiscar = (agora - this.piscouEm) / 650;
    for (const eixo of PALPEBRAS)
      valores[eixo] = fasePiscar < 1 ? 0.65 * Math.sin(Math.PI * fasePiscar) : 0;

    if (!alvo) return { valores, cumprimentar: false };
    if (agora - this.viuEm > 2500) this.chegouEm = agora;
    this.viuEm = agora;
    const cumprimentar = agora - this.chegouEm >= 650 && this.cumprimentouEm < this.chegouEm
      && agora - this.cumprimentouEm >= 12000;
    if (cumprimentar) this.cumprimentouEm = agora;

    const limitar = (v: number) => Math.max(-1, Math.min(1, v));
    const h = limitar((0.5 - alvo.x) * 2);
    const v = limitar((0.45 - alvo.y) * 2);
    const faseAceno = (agora - this.cumprimentouEm) / 1300;
    const aceno = faseAceno < 1 ? Math.sin(Math.PI * faseAceno) * 0.15 : 0;
    for (const lado of ["e", "d"]) {
      valores[`cabeca.olho_${lado}_h`] = h * 0.5;
      valores[`cabeca.olho_${lado}_v`] = v * 0.45;
    }
    valores["cabeca.pescoco_h"] = h * 0.35;
    valores["cabeca.pescoco_v"] = v * 0.25 - aceno;
    return { valores, cumprimentar };
  }
}

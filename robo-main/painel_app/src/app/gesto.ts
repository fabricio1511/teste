/**
 * Proteção contra saltos nos deslizantes que movem o robô.
 * Tocar na trilha longe do marcador faz o navegador pular o valor direto para lá (um salto grande
 * enviado sem querer). Aqui o primeiro valor de cada toque só vale se estiver perto do atual; se não,
 * o toque inteiro é ignorado. Arrastar a partir do marcador continua livre.
 */
export type Gesto = "livre" | "inicio" | "arrastando" | "ignorar";

/** Teclas que pulam para o fim, o começo ou em passos grandes: bloqueadas nos eixos do robô. */
export const TECLAS_DE_SALTO = new Set(["Home", "End", "PageUp", "PageDown"]);

export function filtrarSalto(gesto: Gesto, novo: number, atual: number, saltoMaximo: number): { aceitar: boolean; gesto: Gesto } {
  if (gesto === "ignorar") return { aceitar: false, gesto };
  if (gesto === "inicio") {
    if (Math.abs(novo - atual) > saltoMaximo) return { aceitar: false, gesto: "ignorar" };
    return { aceitar: true, gesto: "arrastando" };
  }
  return { aceitar: true, gesto };
}

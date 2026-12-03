/**
 * Filtros do rastreamento por câmera.
 *
 * One Euro (Casiez, Roussel, Vogel — CHI 2012): passa-baixa cujo corte sobe com a velocidade.
 * Parado, corta o tremor; em movimento, quase não atrasa. Substitui a média exponencial fixa,
 * que ou tremia ou atrasava.
 */
export class UmEuro {
  private x: number | null = null;
  private dx = 0;
  private t: number | null = null;
  constructor(public corteMin = 1.2, public beta = 0.6, public corteDerivada = 1.0) {}

  private static alfa(corte: number, dt: number) {
    const tau = 1 / (2 * Math.PI * corte);
    return 1 / (1 + tau / dt);
  }

  /** `tMs` em milissegundos (performance.now()). */
  filtrar(valor: number, tMs: number) {
    if (this.x === null || this.t === null || tMs <= this.t) { this.x = valor; this.t = tMs; this.dx = 0; return valor; }
    const dt = Math.min(0.5, (tMs - this.t) / 1000);
    this.t = tMs;
    const derivada = (valor - this.x) / dt;
    this.dx += UmEuro.alfa(this.corteDerivada, dt) * (derivada - this.dx);
    const corte = this.corteMin + this.beta * Math.abs(this.dx);
    this.x += UmEuro.alfa(corte, dt) * (valor - this.x);
    return this.x;
  }

  reiniciar() { this.x = null; this.t = null; this.dx = 0; }
}

/** Zona morta com histerese: perto da referência vira 0; só sai da zona com folga, sem pular. */
export class ZonaMorta {
  private dentro = true;
  constructor(public entrada = 0.04, public saida = 0.07) {}
  aplicar(v: number) {
    const a = Math.abs(v);
    if (this.dentro) { if (a < this.saida) return 0; this.dentro = false; }
    else if (a < this.entrada) { this.dentro = true; return 0; }
    // Continua a partir da borda da zona, sem degrau.
    return Math.sign(v) * (a - this.entrada) / (1 - this.entrada);
  }
  reiniciar() { this.dentro = true; }
}


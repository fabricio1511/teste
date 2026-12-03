export type MembroId = "cabeca" | "braco_e" | "braco_d" | "estomago";
export const MEMBROS: MembroId[] = ["cabeca", "braco_e", "braco_d", "estomago"];
export const NOME_MEMBRO: Record<MembroId, string> = {
  cabeca: "Cabeça", braco_e: "Braço esquerdo", braco_d: "Braço direito", estomago: "Tronco",
};

/** Estados mostrados ao operador. Nenhum deles indica posição medida. */
export type EstadoMembro = "desconectado" | "consultado" | "liberado" | "pausado" | "incerto" | "falha";
export const ROTULO_ESTADO: Record<EstadoMembro, string> = {
  desconectado: "Desconectado", consultado: "Consultado", liberado: "Liberado",
  pausado: "Pausado", incerto: "Incerto", falha: "Falha",
};
export const ICONE_ESTADO: Record<EstadoMembro, string> = {
  desconectado: "○", consultado: "◐", liberado: "●", pausado: "‖", incerto: "?", falha: "✕",
};

export interface Junta {
  id: string;
  name: string;
  device: MembroId;
  channel: string | null;
  physical_channel?: string;
  simulation_enabled: boolean;
  note?: string;
}

export interface Faixa { min: number; max: number; rest: number; initial: number }
export interface Catalogo { revision: number; joints: Record<string, Faixa> }

export interface Keyframe { time_ms: number; targets: Record<string, number> }
export interface Movimento {
  name: string; description: string; profile: "linear" | "smooth";
  calibration_revision: string; keyframes: Keyframe[];
}
export interface RegistroMovimento {
  id: string; revision: number; created_at: string; checksum: string; movement: Movimento;
}
export interface Expressao {
  id: string; name: string; targets: Record<string, number>; checksum: string;
  limited: Record<string, { original: number; effective: number }>;
}
export interface Programa {
  id: string; kind: "pose" | "sequence"; name: string;
  targets?: Record<string, number>; steps?: string[]; settle_ms?: number;
}

export interface JuntaObservada {
  min: number | null; max: number | null; rest: number | null;
  commanded: number | null; target: number | null;
}
export interface MembroObservado {
  id: MembroId; name: string; state: EstadoMembro; age_s: number | null; stale: boolean;
  observed_at: number | null; firmware: string | null; reason: string | null;
  joints: Record<string, JuntaObservada>;
}
export interface Observacao {
  server_time: number; commanded_only: boolean; notice: string; calibration_revision: number;
  timing: { connection_timeout: boolean; pwm_timeout: boolean; suspended: boolean };
  members: MembroObservado[];
  cameras: Record<string, { connected: boolean; age_s: number | null }>;
}

/** O catálogo do servidor guarda nomes sem acento; aqui só a exibição é corrigida. */
const ACENTOS: [RegExp, string][] = [[/Rotacao/g, "Rotação"], [/Inclinacao/g, "Inclinação"], [/Elevacao/g, "Elevação"],
  [/Mandibula/g, "Mandíbula"], [/Palpebra/g, "Pálpebra"], [/Labio/g, "Lábio"], [/Pescoco/g, "Pescoço"], [/Cabeca/g, "Cabeça"],
  [/cabeca/g, "cabeça"], [/Medio/g, "Médio"], [/Biceps/g, "Bíceps"], [/Seria/g, "Séria"], [/Bochechas/g, "Bochechas"],
  [/Braco/g, "Braço"], [/nao /g, "não "]];
export function acentuar(nome: string) { return ACENTOS.reduce((s, [a, b]) => s.replace(a, b), nome); }
export function comNomes<T extends { name: string }>(lista: T[]): T[] { return lista.map((x) => ({ ...x, name: acentuar(x.name) })); }

/** Interpolação idêntica a dominio.pose_at (perfil suave = smoothstep). */
export function poseNoTempo(m: Movimento, t: number): Record<string, number> {
  const q = m.keyframes;
  if (t <= 0) return { ...q[0].targets };
  for (let i = 0; i + 1 < q.length; i++) {
    const a = q[i], b = q[i + 1];
    if (t <= b.time_ms) {
      let u = (t - a.time_ms) / (b.time_ms - a.time_ms);
      if (m.profile === "smooth") u = u * u * (3 - 2 * u);
      const r: Record<string, number> = {};
      for (const [k, v] of Object.entries(a.targets)) r[k] = Math.round((v + (b.targets[k] - v) * u) * 1000) / 1000;
      return r;
    }
  }
  return { ...q[q.length - 1].targets };
}

/** Valor fora da faixa salva: mostra o original e o efetivo (sem alterar o dado). */
export function foraDoLimite(valor: number, f?: Faixa) {
  if (!f) return null;
  if (valor < f.min || valor > f.max) return { original: valor, efetivo: Math.max(f.min, Math.min(f.max, valor)) };
  return null;
}

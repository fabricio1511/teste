/**
 * Cliente SOMENTE de leitura. Não envia cabeçalho de sessão, não aceita método e
 * não tem nenhuma função de escrita: é o único cliente incluído no acompanhamento.
 */
import { comNomes } from "./tipos";
import type { Catalogo, Expressao, Junta, Observacao, Programa, RegistroMovimento } from "./tipos";

let BASE = "/painel/api/v1";
/** App de controle do celular: as leituras vão ao endereço do servidor (continuam só GET). */
export function definirServidorLeitura(origem: string) { BASE = origem.replace(/\/$/, "") + "/painel/api/v1"; }

async function ler<T>(caminho: string): Promise<T> {
  const r = await fetch(BASE + caminho, { method: "GET", cache: "no-store", credentials: "same-origin" });
  if (!r.ok) throw new Error("Leitura indisponível (HTTP " + r.status + ").");
  return r.json() as Promise<T>;
}

export const leitura = {
  observar: () => ler<Observacao>("/observe"),
  juntas: async () => { const r = await ler<{ calibration_revision: string; joints: Junta[] }>("/joints"); return { ...r, joints: comNomes(r.joints) }; },
  catalogo: () => ler<Catalogo>("/control/catalog"),
  expressoes: async () => comNomes(await ler<Expressao[]>("/presets")),
  movimentos: () => ler<RegistroMovimento[]>("/movements"),
  programas: () => ler<Programa[]>("/robot-programs"),
};

/**
 * Cliente completo do app. No PC: mesma origem, mesmo cookie e mesmo CSRF do painel atual.
 * No celular: endereço do servidor + token do aparelho pareado (sem cookie e sem CSRF).
 */
let BASE = "/painel/api/v1";
let SERVIDOR = "";
let TOKEN: string | null = null;
let csrf = "";

/** Celular: aponta para o servidor do robô e usa o token do pareamento. */
export function configurarApi(o: { servidor: string; token: string | null }) {
  SERVIDOR = o.servidor.replace(/\/$/, "");
  BASE = SERVIDOR + "/painel/api/v1";
  TOKEN = o.token;
}
/** Origem do servidor ("" no PC, que usa a mesma origem). */
export const origemServidor = () => SERVIDOR;
export const modoCelular = () => !!SERVIDOR;

/**
 * Prazo de cada pedido. O servidor espera no máximo 0,8 s por placa e até 2 s pela trava de
 * comando; 6 s cobre o pior caso legítimo. Estourado o prazo, o comando PODE ter chegado:
 * o membro fica "incerto" e nada é repetido (mesma regra do 503).
 */
export const PRAZO_PEDIDO_MS = 6000;

export class ErroApi extends Error {
  constructor(public status: number, mensagem: string) { super(mensagem); }
  /** 503 dos adaptadores ou sem resposta = comando pode ter chegado; nunca repetir. */
  get incerto() { return this.status === 503 || this.status === 0; }
}

export interface Medicao { metodo: string; caminho: string; ms: number; status: number; ok: boolean; erro?: string }
let medidor: ((m: Medicao) => void) | null = null;
/** O monitoramento registra a latência e o resultado de cada pedido (sem alterar o pedido). */
export function medirPedidos(fn: (m: Medicao) => void) { medidor = fn; }
function medir(m: Medicao) { try { medidor?.(m); } catch { /* monitoramento nunca interrompe o controle */ } }

function texto(detalhe: unknown): string {
  if (Array.isArray(detalhe)) return detalhe.map((x: any) => `${(x.loc || []).slice(1).join(".")}: ${x.msg}`).join("; ");
  return String(detalhe || "Falha na solicitação");
}

export async function abrirSessao(): Promise<void> {
  if (TOKEN) { const r = await fetch(BASE + "/remote/status", { cache: "no-store", headers: { "X-Robertron-Token": TOKEN } }); if (!r.ok) throw new ErroApi(r.status, "Servidor indisponível."); return; }
  const r = await fetch(BASE + "/session", { cache: "no-store", credentials: "same-origin" });
  if (!r.ok) throw new ErroApi(r.status, "Servidor indisponível.");
  csrf = (await r.json()).csrf;
}

export async function api<T = any>(caminho: string, opcoes: { method?: string; body?: unknown; headers?: Record<string, string>; keepalive?: boolean; prazoMs?: number } = {}): Promise<T> {
  const metodo = opcoes.method || "GET", inicio = performance.now();
  const controle = new AbortController();
  const prazo = opcoes.prazoMs ?? PRAZO_PEDIDO_MS;
  const relogio = setTimeout(() => controle.abort(), prazo);
  let r: Response;
  try {
    r = await fetch(BASE + caminho, {
      method: metodo, cache: "no-store", credentials: TOKEN ? "omit" : "same-origin",
      headers: { "Content-Type": "application/json", ...(TOKEN ? { "X-Robertron-Token": TOKEN } : { "X-Painel-CSRF": csrf }), ...opcoes.headers },
      body: opcoes.body === undefined ? undefined : JSON.stringify(opcoes.body),
      // Ao fechar a janela, o pedido de pausa continua sendo entregue.
      keepalive: opcoes.keepalive,
      signal: controle.signal,
    });
  } catch (e: any) {
    const estourou = e?.name === "AbortError";
    const mensagem = estourou
      ? `Sem resposta do servidor em ${prazo / 1000} s. O comando pode ter chegado; nada será repetido.`
      : "Sem conexão com o servidor. O comando pode ter chegado; nada será repetido.";
    medir({ metodo, caminho, ms: performance.now() - inicio, status: 0, ok: false, erro: estourou ? "sem resposta" : "sem conexão" });
    throw new ErroApi(0, mensagem);
  } finally { clearTimeout(relogio); }
  let dados: any;
  try { dados = await r.json(); }
  catch {
    medir({ metodo, caminho, ms: performance.now() - inicio, status: r.status, ok: false, erro: "resposta inválida" });
    throw new ErroApi(r.status, `Resposta inválida do servidor (HTTP ${r.status}). Nenhum comando será repetido; consulte a conexão.`);
  }
  const ms = performance.now() - inicio;
  if (!r.ok) { medir({ metodo, caminho, ms, status: r.status, ok: false, erro: texto(dados.detail) }); throw new ErroApi(r.status, texto(dados.detail)); }
  medir({ metodo, caminho, ms, status: r.status, ok: true });
  return dados as T;
}

export const post = <T = any>(caminho: string, body: unknown = {}, headers?: Record<string, string>, keepalive = false) =>
  api<T>(caminho, { method: "POST", body, headers, keepalive });

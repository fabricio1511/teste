/**
 * Gerenciador único de sessão para os quatro membros.
 *
 * Regras herdadas do painel atual (robot_control.js / unificado.js):
 *  - Conectar só consulta. Liberar exige confirmação explícita e pode mover aos iniciais.
 *  - Contato a cada 180 ms; uma fila por membro, nunca dois comandos ao mesmo tempo.
 *  - Comando sem confirmação NÃO é repetido: o membro fica "incerto" até nova consulta.
 *  - Falha em qualquer membro liberado pausa o grupo ("parar" mantém o sinal).
 *  - Página oculta ou fechada pausa o grupo; nada retoma sozinho.
 *  - Pausar ("parar") e Desligar sinais ("desabilitar_pwm") são ações diferentes.
 *
 * Retomada automática (mesmas condições do painel atual após queda de conexão):
 *  - Só depois de queda de comunicação (sem resposta, 503, ou a placa pausou por perda de contato/Wi-Fi).
 *  - Só se a MESMA sessão da MESMA placa estiver pausada: boot, sessão e último comando conferidos.
 *    Placa que reiniciou (boot novo, ex.: queda de tensão) nunca é retomada automaticamente.
 *  - Retoma na posição comandada atual (sem voltar aos iniciais), dentro de uma janela de 8 s,
 *    com a janela visível. O servidor reconfere tudo de novo (resume_command + revisão da calibração).
 *  - Execuções de poses/sequências não continuam sozinhas; o controle por câmera volta segurando.
 */
import type { Catalogo, EstadoMembro, Faixa, MembroId, Programa } from "../shared/tipos";
import { MEMBROS, NOME_MEMBRO } from "../shared/tipos";

export interface Transporte {
  post(caminho: string, corpo?: unknown, cabecalhos?: Record<string, string>, manterAoFechar?: boolean): Promise<any>;
  get(caminho: string): Promise<any>;
}
export interface Relogio {
  agora(): number;
  agendar(fn: () => void, ms: number): unknown;
  cancelar(id: unknown): void;
  oculto(): boolean;
}

const ROTAS: Record<MembroId, { conectar: string; controle: string; chave: "head" | "arm" | "trunk" }> = {
  cabeca: { conectar: "/hardware/connect", controle: "/hardware/head/unified", chave: "head" },
  braco_e: { conectar: "/arms/e/connect", controle: "/arms/e/control", chave: "arm" },
  braco_d: { conectar: "/arms/d/connect", controle: "/arms/d/control", chave: "arm" },
  estomago: { conectar: "/trunk/connect", controle: "/trunk/control", chave: "trunk" },
};
export const INTERVALO_CONTATO_MS = 180;
/** Folga mínima entre a resposta de um contato e o próximo envio (o ritmo conta do início do anterior). */
export const FOLGA_CONTATO_MS = 40;
export const PERDA_CAMERA_MS = 400;
export const PRAZO_POSE_MS = 185000;
/** Janela total da retomada automática e intervalo entre tentativas (iguais ao painel atual). */
export const JANELA_RETOMADA_MS = 8000;
export const INTERVALO_RETOMADA_MS = 1000;
/** Retomadas automáticas seguidas permitidas dentro de JANELA_INSTAVEL_MS; passou disso, para e avisa. */
export const LIMITE_RETOMADAS = 3;
export const JANELA_INSTAVEL_MS = 60000;
/** Rampa: aceleração padrão (°/s²). O firmware anda em velocidade constante; a sessão a modula a cada rodada. */
export const ACELERACAO_PADRAO = 30;
const API_CABECA: Record<string, number> = {
  "V5.23-MANUTENCAO25-2026-11-18": 3, "V5.24-SEGURANCA-TEMP-2026-11-18": 4, "V5.25-FLUXO-SIMPLES-2026-11-18": 5,
  "V5.26-TEMPOS-GLOBAIS-2026-11-19": 6, "V5.27-VERTICAL10-2026-11-23": 7, "V5.28-INMP441-2026-11-23": 7,
  "V5.29-MIC131427-2026-11-23": 7, "V5.30-HORIZONTAL9-2026-11-24": 7,
};

/** Motivo do último reinício informado pelo firmware (esp_reset_reason do ESP32). */
export const MOTIVO_RESET: Record<number, string> = {
  1: "ligada na energia", 2: "pino de reset", 3: "reinício por software", 4: "erro de execução (panic)",
  5: "watchdog de interrupção", 6: "watchdog de tarefa", 7: "watchdog", 9: "queda de tensão (brownout)",
  14: "falha na alimentação (glitch)",
};
export function textoReset(codigo: unknown) {
  return Number.isInteger(codigo) ? MOTIVO_RESET[codigo as number] || `código ${codigo}` : null;
}

export type Causa = "conexao" | "perda_contato" | "reinicio" | "sessao" | "outra";
export interface EventoSessao {
  tipo: "liberado" | "pausa" | "queda" | "retomando" | "retomado" | "retomada_falhou" | "reinicio";
  texto: string;
  membro?: MembroId;
  causa?: Causa;
}

/** Erro de um membro com a causa provável. A mensagem é a mesma mostrada ao operador. */
export class FalhaMembro extends Error {
  constructor(mensagem: string, public causa: Causa, public status?: number) { super(mensagem); }
}

/** Queda de comunicação: sem resposta, 503 (pode ter chegado) ou a placa pausou por perda de contato/Wi-Fi. */
export function causaDe(e: any): Causa {
  if (e instanceof FalhaMembro) return e.causa;
  const texto = String(e?.message || "");
  if (e?.status === 503 || e?.status === 0 || e instanceof TypeError || e?.name === "AbortError") return "conexao";
  if (/perda_(contato|wifi)/.test(texto)) return "perda_contato";
  if (/reinici|boot/i.test(texto)) return "reinicio";
  return "outra";
}
const recuperavel = (c: Causa) => c === "conexao" || c === "perda_contato";

interface Membro {
  resultado: any | null;
  erro: string | null;
  incerto: boolean;
  identidade: [number, number] | null;
  pendentes: Record<string, number>;
  expressao: string | null;
  timer: unknown;
  voo: Promise<void> | null;
  liberadoEm: number | null;
  duracao: number;
  /** Velocidade da rampa nesta rodada (°/s) e quando foi calculada. */
  vRampa: number;
  tRampa: number;
}

interface Execucao {
  indice: number;
  poses: { name: string; targets: Record<string, number> }[];
  espera: number;
  chegou: number | null;
  prazo: number;
}

export interface Camera {
  revisao: number; velocidade: number; minimo: number; ultimoQuadro: number;
  /** Sem quadro por mais que isto, pausa (webcam 400 ms; câmera do robô manda menos quadros). */
  perdaMs: number;
  eixos: Record<string, { membro: MembroId; min: number; max: number; ancora: number; filtrado: number; segurando: boolean; recuperando?: boolean }>;
}
/** Diferença mínima (graus) para mandar um alvo novo da câmera: corta o vai-e-vem de arredondamento. */
export const HISTERESE_CAMERA_GRAUS = 0.75;

export interface Retomada {
  sessoes: Map<MembroId, [number, number]>;
  pausados: Map<MembroId, number>;
  camera: Camera | null;
  revisao: number | undefined;
  velocidade: number;
  inicio: number;
  expira: number;
  timer: unknown;
  causa: string;
  tentativas: number;
  ultimoQuadro: number;
  /** Pose/sequência que a queda interrompeu: continua do passo em que estava quando a conexão volta. */
  execucao: Execucao | null;
}

export class Sessao {
  private m: Record<MembroId, Membro>;
  private ouvintes = new Set<() => void>();
  readonly ativos = new Map<MembroId, [number, number]>();
  gerenciando = false;
  encerrando = false;
  velocidade = 10;
  duracao = 60;
  catalogo: Catalogo | null = null;
  pedidos: Record<string, number> = {};
  ultimoEnvio: Record<string, number> = {};
  execucao: Execucao | null = null;
  camera: Camera | null = null;
  retomada: Retomada | null = null;
  /**
   * Falha de contato que aconteceu enquanto a liberação/retomada ainda esperava outros membros:
   * quem está liberando pausa o grupo inteiro de uma vez ao terminar (sem duas pausas em paralelo).
   */
  private falhaDuranteLiberacao: { texto: string; causa: Causa } | null = null;
  /** Retomadas automáticas que deram certo (horários): muitas seguidas = conexão instável, para. */
  private retomadasRecentes: number[] = [];
  /** Preferências do operador (o app guarda no navegador). */
  autoRetomar = true;
  /** Rampa de aceleração e desaceleração (evita partida brusca e servo travando no caminho). */
  rampa = true;
  aceleracao = ACELERACAO_PADRAO;
  /** Recebe eventos para o monitoramento. */
  aoEvento: ((e: EventoSessao) => void) | null = null;
  mensagem = "Conecte para consultar os membros. Conectar não movimenta.";
  /** Muda a cada atualização: a tela redesenha posições comandadas e alvos. */
  versao = 0;

  constructor(private tx: Transporte, private relogio: Relogio) {
    const vazio = (): Membro => ({ resultado: null, erro: null, incerto: false, identidade: null, pendentes: {},
      expressao: null, timer: null, voo: null, liberadoEm: null, duracao: 60, vRampa: 0, tRampa: 0 });
    this.m = { cabeca: vazio(), braco_e: vazio(), braco_d: vazio(), estomago: vazio() };
  }

  // ---------------------------------------------------------------- leitura
  assinar(fn: () => void) { this.ouvintes.add(fn); return () => { this.ouvintes.delete(fn); }; }
  private avisar(mensagem?: string) {
    if (mensagem !== undefined) this.mensagem = mensagem;
    this.versao++;
    this.ouvintes.forEach((f) => f());
  }
  private evento(e: EventoSessao) { try { this.aoEvento?.(e); } catch { /* monitoramento nunca interrompe o controle */ } }
  resultado(id: MembroId) { return this.m[id].resultado; }
  placa(id: MembroId): any { return this.m[id].resultado?.[ROTAS[id].chave]; }
  get emGrupo() { return this.ativos.size > 0 && !this.encerrando; }
  get ocupado() { return this.gerenciando || this.encerrando || !!this.retomada; }

  private ativoNaPlaca(id: MembroId, s: any) { return id === "cabeca" ? s?.unificado?.ativo === true : s?.ativa === true; }
  private identidadeDe(id: MembroId, s: any): [number, number] {
    return [s?.boot_id, id === "cabeca" ? s?.sessao_pwm : s?.sessao];
  }
  private contatoSeguro(s: any) { return s?.seguranca?.contato === true && s?.seguranca?.wifi === true; }
  private cabecaCompativel(s: any) {
    const api = API_CABECA[s?.firmware];
    const v = s?.unificado?.mapa?.pescoco_v;
    return Number.isInteger(api) && api === s?.unificado?.api &&
      s?.unificado?.api === 7 && v?.canal_pca === 10 && v.calibrado === true && v.habilitado === true;
  }
  /** Mesma sessão pausada e pronta para retomar sem voltar aos iniciais (igual ao servidor). */
  private retomavel(id: MembroId, s: any) {
    if (!this.pronto(id) || this.ativoNaPlaca(id, s) || s?.falha_pca_travada) return false;
    return id === "cabeca"
      ? s.atuadores_habilitados === true && s.pca_inicializada === true && s.unificado?.pausado === true
      : s.armado === true && s.pausada === true && s.pca_online === true;
  }

  pronto(id: MembroId) {
    const r = this.m[id].resultado, s = this.placa(id);
    return s?.state === "connected" && this.contatoSeguro(s) &&
      (id === "cabeca" ? r.can_enable_all && this.cabecaCompativel(s) : r.can_control && r.standard_mode);
  }

  armado(id: MembroId) {
    const s = this.placa(id);
    if (s?.state !== "connected") return false;
    return id === "cabeca" ? s.atuadores_habilitados === true || s.unificado?.ativo || s.unificado?.pausado : s.armado === true;
  }

  podeDesligar(id: MembroId) {
    const r = this.m[id].resultado;
    return this.armado(id) && (id === "cabeca" ? r?.can_disable_all_pwm === true : r?.can_control === true);
  }

  motivo(id: MembroId): string {
    const x = this.m[id], r = x.resultado, s = this.placa(id);
    if (x.erro) return x.erro;
    if (r?.hardware_block_reason) return r.hardware_block_reason;
    if (!s) return "Aguardando consulta";
    if (s.state !== "connected") return ({
      identity_mismatch: "Firmware, identidade ou mapa divergente",
      invalid_response: "Resposta inválida da placa",
      not_configured: "Placa sem configuração local",
      unavailable: "Placa sem resposta",
    } as Record<string, string>)[s.state] || "Sem conexão confirmada";
    if (this.ativos.has(id)) return "Liberado · " + s.firmware;
    if (s.falha_pca_travada) return "Falha da PCA registrada pelo firmware";
    if (!this.contatoSeguro(s)) return "Ative as proteções de contato e Wi-Fi na aba Segurança";
    return this.pronto(id) ? "Pronto · " + s.firmware : "Controle conjunto indisponível · " + s.firmware;
  }

  estado(id: MembroId): EstadoMembro {
    const x = this.m[id], s = this.placa(id);
    if (x.incerto) return "incerto";
    if (!s || s.state === "not_checked" || s.state === "not_configured") return "desconectado";
    if (s.state !== "connected") return "falha";
    if (this.ativos.has(id)) return "liberado";
    if (s.falha_pca_travada) return "falha";
    if (id === "cabeca" ? s.unificado?.pausado : s.pausada) return "pausado";
    return "consultado";
  }

  /** Mínimo de velocidade exigido pelos firmwares escolhidos (0 = direta). */
  velocidadeMinima(ids: MembroId[] = [...this.ativos.keys()]) {
    return Math.max(0, ...ids.map((id) => this.m[id].resultado?.speed_min ?? 0));
  }

  /** Segundos até o prazo de habilitação do firmware, quando o prazo estiver ativo. */
  restante(id: MembroId): number | null {
    const x = this.m[id], s = this.placa(id);
    if (!this.ativos.has(id) || x.liberadoEm === null || s?.seguranca?.prazo !== true) return null;
    return Math.max(0, Math.ceil((x.duracao * 1000 - (this.relogio.agora() - x.liberadoEm)) / 1000));
  }

  /** Segundos que faltam na janela de retomada automática. */
  restanteRetomada(): number | null {
    return this.retomada ? Math.max(0, Math.ceil((this.retomada.expira - this.relogio.agora()) / 1000)) : null;
  }

  faixaCatalogo(junta: string): Faixa | undefined { return this.catalogo?.joints[junta]; }

  /** Posição comandada e alvo do firmware, mais os limites da sessão. Nunca posição medida. */
  valores(junta: string) {
    const id = membroDe(junta), s = this.placa(id), f = this.faixaCatalogo(junta);
    if (id === "cabeca") {
      const k = junta.split(".")[1];
      const ligado = s?.state === "connected" && s?.atuadores_habilitados === true;
      return { chave: k, comandado: ligado ? s?.unificado?.posicoes?.[k] : undefined,
        alvo: ligado ? s?.unificado?.alvos?.[k] : undefined, min: f?.min, max: f?.max };
    }
    const eixo = this.m[id].resultado?.axes?.find((a: any) => a.joint === junta);
    const linha = eixo && s?.eixos?.[eixo.id];
    const ok = (v: any) => (Number.isInteger(v) && v >= 0 ? v : undefined);
    const vivo = this.ativos.has(id);
    return { chave: eixo ? String(eixo.id) : undefined, comandado: ok(linha?.atual_comandado), alvo: ok(linha?.destino),
      min: vivo ? (linha?.limite_min ?? linha?.teste_min ?? f?.min) : f?.min,
      max: vivo ? (linha?.limite_max ?? linha?.teste_max ?? f?.max) : f?.max };
  }

  // ---------------------------------------------------------------- conexão
  async consultar(ids: MembroId[] = MEMBROS) {
    await Promise.all(ids.map(async (id) => {
      const x = this.m[id];
      x.erro = null;
      try { x.resultado = await this.tx.post(ROTAS[id].conectar); x.incerto = false; }
      catch (e: any) { x.resultado = null; x.erro = e.message; }
    }));
    this.avisar();
  }

  async conectar() {
    if (this.retomada) throw new Error("Aguarde ou cancele a retomada automática antes de consultar.");
    if (this.ocupado || this.emGrupo) throw new Error("Pause o grupo antes de consultar novamente.");
    this.gerenciando = true; this.avisar("Consultando os membros…");
    try { await this.consultar(); this.avisar("Confira o resultado por membro."); }
    finally { this.gerenciando = false; this.avisar(); }
  }

  async carregarCatalogo() { this.catalogo = await this.tx.get("/control/catalog"); this.avisar(); return this.catalogo; }

  // ---------------------------------------------------------------- comandos
  private fechando = false;

  private comando(id: MembroId, acao: string, extra: Record<string, unknown> = {}, velocidade = this.velocidade) {
    const [boot, session] = this.identidadeDe(id, this.placa(id));
    const corpo = { action: acao, boot, session, speed: velocidade, duration: this.m[id].duracao, ...extra };
    const cab = this.camera && acao === "alvos" ? { "X-Robertao-Camera-Revision": String(this.camera.revisao) } : undefined;
    return this.tx.post(ROTAS[id].controle, corpo, cab, this.fechando && acao === "parar");
  }

  private registrarFalha(id: MembroId, e: any) {
    if (e?.status === 503 || e?.status === 0 || e?.incerto) { this.m[id].incerto = true; }
  }

  /** Passo 3 do fluxo guiado. `confirmado` vem do diálogo explícito da interface. */
  async liberar(escolhidos: MembroId[], opcoes: { duracao: number; velocidade: number; confirmado: boolean }) {
    if (!opcoes.confirmado) throw new Error("Confirme a conferência antes de liberar.");
    if (this.retomada) throw new Error("Aguarde ou cancele a retomada automática antes de liberar.");
    if (this.ocupado || this.ativos.size) throw new Error("Pause a sessão atual antes de liberar novamente.");
    if (!escolhidos.length) throw new Error("Selecione ao menos um membro.");
    if (![15, 30, 60, 120, 300].includes(opcoes.duracao)) throw new Error("Tempo de liberação inválido.");
    this.gerenciando = true; this.avisar("Consultando antes de liberar…");
    try {
      await this.consultar();
      const bloqueados = escolhidos.filter((id) => !this.pronto(id) || this.ativoNaPlaca(id, this.placa(id)));
      if (bloqueados.length) throw new Error(bloqueados.map((id) => NOME_MEMBRO[id] + ": " +
        (this.ativoNaPlaca(id, this.placa(id)) ? "sessão já ativa" : this.motivo(id))).join(" · "));
      const minimo = this.velocidadeMinima(escolhidos);
      if (opcoes.velocidade < minimo) throw new Error("Um membro exige pelo menos " + minimo + " °/s.");
      await this.carregarCatalogo();
      if (this.relogio.oculto()) throw new Error("Volte para a janela antes de liberar.");
      this.velocidade = opcoes.velocidade;
      this.prepararContato();
      // Todos os membros escolhidos ao mesmo tempo; o contato de cada um começa assim que ele confirma.
      const resultados = await Promise.allSettled(escolhidos.map((id) => this.liberarUm(id, opcoes)));
      const falhas = resultados.flatMap((r, i) => r.status === "rejected" ? [NOME_MEMBRO[escolhidos[i]] + ": " + (r.reason as Error).message] : []);
      const falhaContato = this.falhaDuranteLiberacao; this.falhaDuranteLiberacao = null;
      if (this.relogio.oculto() || falhas.length || falhaContato) {
        this.gerenciando = false;
        await this.parar(falhas.join(" · ") || falhaContato?.texto || "Janela fora de foco",
          { reconectar: !falhas.length && !!falhaContato && recuperavel(falhaContato.causa) });
        return false;
      }
      for (const id of this.ativos.keys()) this.iniciarContatoMembro(id);
      this.evento({ tipo: "liberado", texto: "Liberados: " + escolhidos.map((id) => NOME_MEMBRO[id]).join(", ") });
      this.avisar("Controle liberado. Posição comandada pelo firmware, não medida.");
      return true;
    } catch (e) {
      if (this.ativos.size) { this.gerenciando = false; await this.parar((e as Error).message); }
      throw e;
    } finally { this.gerenciando = false; this.avisar(); }
  }

  /**
   * O que cada membro fará ao liberar, pela última consulta: retoma na posição atual (sessão pausada na
   * placa) ou escreve as posições iniciais configuradas de uma vez (placa recém-ligada ou reiniciada).
   */
  previaLiberacao(ids: MembroId[]) {
    return MEMBROS.filter((id) => ids.includes(id)).map((id) => {
      const s = this.placa(id);
      const retoma = id === "cabeca" ? s?.atuadores_habilitados === true && s?.unificado?.pausado === true
        : s?.armado === true && s?.pausada === true;
      return { id, retoma, reiniciou: s?.reset_reason !== undefined && !retoma && (s?.uptime_ms ?? Infinity) < 600000 };
    });
  }

  /** Libera um membro (corpo do envio de "habilitar"/"retomar"); o contato dele começa na hora. */
  private async liberarUm(id: MembroId, opcoes: { duracao: number; velocidade: number }) {
    const x = this.m[id];
    x.duracao = opcoes.duracao;
    const acao = id === "cabeca" && this.placa(id).unificado?.pausado ? "retomar" : "habilitar";
    // Com rampa, a liberação parte devagar; as rodadas de contato aceleram até a velocidade escolhida.
    const inicial = this.rampa && opcoes.velocidade > 0 ? Math.min(opcoes.velocidade, this.piso(id)) : opcoes.velocidade;
    x.vRampa = inicial; x.tRampa = this.relogio.agora();
    try { x.resultado = await this.comando(id, acao, { confirmed: true }, inicial); }
    catch (e) { this.registrarFalha(id, e); throw e; }
    const s = this.placa(id);
    if (!this.ativoNaPlaca(id, s)) throw new Error("liberação não confirmada");
    this.ativos.set(id, this.identidadeDe(id, s));
    x.identidade = this.identidadeDe(id, s);
    x.liberadoEm = this.relogio.agora();
    if (!this.contatoSeguro(s)) throw new Error("proteções de contato ou Wi-Fi inativas");
    // O vigia de 1 s da placa começa agora: o contato dela não espera os outros membros.
    this.iniciarContatoMembro(id);
  }

  /** Antes de liberar/retomar: sem alvos antigos. */
  private prepararContato() {
    this.pedidos = {}; this.ultimoEnvio = {}; this.falhaDuranteLiberacao = null;
    for (const id of MEMBROS) this.m[id].pendentes = {};
  }

  /** Começa a fila de contato de um membro já confirmado (uma vez; não duplica a fila). */
  private iniciarContatoMembro(id: MembroId) {
    const x = this.m[id];
    if (this.encerrando || !this.ativos.has(id) || x.timer !== null || x.voo) return;
    x.timer = this.relogio.agendar(() => this.bombear(id), 0);
  }

  /** Velocidade mínima aceita pelo firmware deste membro (nunca 0, que seria "direta"). */
  private piso(id: MembroId) { return Math.max(1, this.m[id].resultado?.speed_min ?? 0); }

  /**
   * Rampa trapezoidal de velocidade para a próxima rodada do membro.
   * Parado: começa no piso. Em movimento: sobe no máximo `aceleracao`·dt e desce antes de chegar
   * (v ≤ √(2·a·distância restante)), sem passar da velocidade escolhida. Velocidade 0 ("direta")
   * é escolha explícita do operador e fica sem rampa.
   */
  velocidadeRampa(id: MembroId, vmax: number, lote: Record<string, number> = {}) {
    const x = this.m[id], agora = this.relogio.agora();
    if (!this.rampa || vmax <= 0) { x.vRampa = vmax; x.tRampa = agora; return vmax; }
    const piso = Math.min(vmax, this.piso(id));
    let resto = 0;
    for (const junta of Object.keys(this.catalogo?.joints || {})) {
      if (membroDe(junta) !== id) continue;
      const v = this.valores(junta), alvo = lote[junta] ?? v.alvo;
      if (Number.isInteger(alvo) && Number.isInteger(v.comandado)) resto = Math.max(resto, Math.abs(alvo! - v.comandado!));
    }
    for (const [junta, alvo] of Object.entries(lote)) {
      const c = this.valores(junta).comandado;
      if (Number.isInteger(c)) resto = Math.max(resto, Math.abs(alvo - c!));
    }
    if (resto < 0.5) { x.vRampa = piso; x.tRampa = agora; return piso; }
    const dt = x.tRampa ? Math.min(0.5, Math.max(0, (agora - x.tRampa) / 1000)) : 0;
    x.tRampa = agora;
    let v = Math.max(piso, x.vRampa + this.aceleracao * dt);
    v = Math.min(v, piso + Math.sqrt(2 * this.aceleracao * resto), vmax);
    x.vRampa = v;
    return Math.max(piso, Math.round(v));
  }

  /** Um envio por vez por membro; agenda o próximo só depois da resposta. */
  private async bombear(id: MembroId) {
    const x = this.m[id];
    x.timer = null;
    if (!this.ativos.has(id) || this.encerrando) return;
    const inicioRodada = this.relogio.agora();
    if (this.camera && this.relogio.agora() - this.camera.ultimoQuadro > this.camera.perdaMs) {
      await this.parar("Controle por câmera pausado por perda de rastreamento."); return;
    }
    const pendentes = x.pendentes, expressao = x.expressao;
    x.pendentes = {}; x.expressao = null;
    const lote = pendentes;
    const alvos: Record<string, number> = {};
    const envio = (async () => {
      for (const [junta, v] of Object.entries(lote)) {
        const k = this.valores(junta).chave;
        if (k === undefined) throw new Error("Junta sem canal nesta sessão: " + junta);
        this.validar(junta, v);
        alvos[k] = v;
      }
      Object.assign(this.ultimoEnvio, lote);
      let r: any;
      try {
        const vmax = this.camera?.velocidade ?? this.velocidade;
        r = expressao
          ? await this.tx.post(`/presets/${encodeURIComponent(expressao)}/execute`, {
            action: "alvos", targets: {}, ...this.corpoBase(id), speed: this.velocidadeRampa(id, vmax) })
          : await this.comando(id, Object.keys(alvos).length ? "alvos" : "contato", { targets: alvos },
            this.velocidadeRampa(id, vmax, lote));
      } catch (e) { this.registrarFalha(id, e); throw e; }
      const s = r[ROTAS[id].chave], salvo = this.ativos.get(id);
      if (!salvo || this.identidadeDe(id, s).some((v, i) => v !== salvo[i]))
        throw new FalhaMembro("a placa reiniciou ou mudou de sessão", s?.boot_id !== salvo?.[0] ? "reinicio" : "sessao");
      x.resultado = r;
      if (!this.ativoNaPlaca(id, s) || !this.contatoSeguro(s)) {
        const motivo = s?.motivo || s?.mandibula_protecao?.motivo || "controle interrompido";
        throw new FalhaMembro(motivo, /perda_(contato|wifi)/.test(motivo) ? "perda_contato" : "outra");
      }
    })();
    x.voo = envio.then(() => undefined, () => undefined);
    try {
      await envio;
      x.voo = null;
      if (!this.ativos.has(id) || this.encerrando) return;
      this.avaliarExecucao();
      this.avisar();
      // Ritmo de 180 ms contado do início da rodada: resposta lenta não soma 180 ms ao intervalo que a placa vê.
      const decorrido = this.relogio.agora() - inicioRodada;
      if (this.ativos.has(id) && !this.encerrando)
        x.timer = this.relogio.agendar(() => this.bombear(id), Math.max(FOLGA_CONTATO_MS, INTERVALO_CONTATO_MS - decorrido));
    } catch (e: any) {
      x.voo = null;
      const causa = causaDe(e);
      const texto = NOME_MEMBRO[id] + ": " + e.message;
      this.evento({ tipo: causa === "reinicio" ? "reinicio" : "queda", membro: id, causa, texto });
      // Liberação/retomada ainda esperando outros membros: ela pausa o grupo ao terminar.
      if (this.gerenciando) { this.falhaDuranteLiberacao ??= { texto, causa }; return; }
      await this.parar(texto, { reconectar: recuperavel(causa) });
    }
  }

  private corpoBase(id: MembroId) {
    const [boot, session] = this.identidadeDe(id, this.placa(id));
    return { boot, session, speed: this.velocidade, duration: this.m[id].duracao };
  }

  /**
   * Pausa o grupo inteiro: "parar" mantém a posição com sinal. Não é parada de emergência.
   * `reconectar`: queda de comunicação; prepara a retomada automática se o operador permitir.
   */
  async parar(mensagem = "Controle pausado. A posição é mantida com sinal.", opcoes: { reconectar?: boolean } = {}) {
    if (this.encerrando) return;
    let tentativa: Retomada | null = null;
    // Várias quedas logo depois de retomar = conexão instável: para de retomar sozinho e avisa.
    const agoraP = this.relogio.agora();
    this.retomadasRecentes = this.retomadasRecentes.filter((t) => agoraP - t < JANELA_INSTAVEL_MS);
    const instavel = opcoes.reconectar && this.retomadasRecentes.length >= LIMITE_RETOMADAS;
    if (instavel) {
      mensagem += ` · Conexão instável: ${this.retomadasRecentes.length} retomadas automáticas em ${JANELA_INSTAVEL_MS / 1000} s. Retomada automática suspensa: confira o robô e libere manualmente.`;
      this.retomadasRecentes = [];
    }
    if (opcoes.reconectar && !instavel && this.autoRetomar && this.ativos.size && !this.relogio.oculto() && !this.fechando) {
      const agora = this.relogio.agora();
      tentativa = { sessoes: new Map(this.ativos), pausados: new Map(), camera: this.camera, revisao: this.catalogo?.revision,
        velocidade: this.camera?.velocidade ?? this.velocidade, inicio: agora, expira: agora + JANELA_RETOMADA_MS,
        timer: null, causa: mensagem, tentativas: 0, ultimoQuadro: this.camera?.ultimoQuadro ?? agora,
        execucao: !this.camera && this.execucao ? { ...this.execucao, poses: this.execucao.poses.map((q) => ({ ...q, targets: { ...q.targets } })) } : null };
    }
    this.cancelarRetomadaInterna();
    if (this.execucao && !tentativa?.execucao) mensagem += ` · A pose "${this.execucao.poses[this.execucao.indice]?.name}" foi interrompida; execute de novo quando quiser.`;
    this.encerrando = true; this.execucao = null; this.camera = null;
    for (const id of MEMBROS) { const x = this.m[id]; this.relogio.cancelar(x.timer); x.timer = null; x.pendentes = {}; x.expressao = null; }
    this.avisar();
    await Promise.all(MEMBROS.map((id) => this.m[id].voo));
    const lista = [...this.ativos.entries()];
    const res = await Promise.allSettled(lista.map(async ([id, salvo]) => {
      if (this.identidadeDe(id, this.placa(id)).some((v, i) => v !== salvo[i])) throw new Error("sessão mudou");
      try { this.m[id].resultado = await this.comando(id, "parar"); }
      catch (e) { this.registrarFalha(id, e); this.m[id].incerto = true; throw e; }
      const s = this.placa(id);
      if (tentativa && this.identidadeDe(id, s).every((v, i) => v === salvo[i]) && this.retomavel(id, s))
        tentativa.pausados.set(id, s.ultimo_comando);
    }));
    const semConfirmacao = res.filter((r) => r.status === "rejected").length;
    this.ativos.clear(); this.pedidos = {}; this.encerrando = false;
    const sufixo = semConfirmacao ? ` · Pausa sem confirmação em ${semConfirmacao} membro(s). Consulte de novo e confira o robô.` : "";
    if (tentativa && !this.relogio.oculto()) {
      this.retomada = tentativa;
      tentativa.timer = this.relogio.agendar(() => void this.tentarRetomar(tentativa!), INTERVALO_RETOMADA_MS);
      this.evento({ tipo: "retomando", texto: "Queda de comunicação. Tentando retomar por até " + JANELA_RETOMADA_MS / 1000 + " s." });
      this.avisar(mensagem + sufixo + " · Tentando reconectar e retomar automaticamente…");
      return;
    }
    this.evento({ tipo: "pausa", texto: mensagem + sufixo });
    this.avisar(mensagem + sufixo);
  }

  private cancelarRetomadaInterna() {
    if (this.retomada) { this.relogio.cancelar(this.retomada.timer); this.retomada = null; }
  }

  /** Cancela a retomada automática em andamento (botão do operador, janela oculta…). */
  cancelarRetomada(mensagem = "Retomada automática cancelada. Conecte e libere manualmente.") {
    if (!this.retomada) return;
    this.cancelarRetomadaInterna();
    this.evento({ tipo: "retomada_falhou", texto: mensagem });
    this.avisar(mensagem);
  }

  /** Uma tentativa de retomada: consulta, confere a mesma sessão pausada e retoma na posição atual. */
  private async tentarRetomar(r: Retomada) {
    if (this.retomada !== r) return;
    r.timer = null;
    const nova = () => { if (this.retomada === r) r.timer = this.relogio.agendar(() => void this.tentarRetomar(r), INTERVALO_RETOMADA_MS); };
    const falhar = (texto: string, membro?: MembroId, causa?: Causa) => {
      if (this.retomada !== r) return;
      this.retomada = null;
      this.evento({ tipo: causa === "reinicio" ? "reinicio" : "retomada_falhou", texto, membro, causa });
      this.avisar(texto);
    };
    const agora = this.relogio.agora();
    if (this.relogio.oculto()) { falhar("Retomada cancelada: janela fora de foco."); return; }
    if (agora > r.expira) {
      falhar(`Sem conexão confirmada em ${JANELA_RETOMADA_MS / 1000} s. Retomada automática encerrada: confira o robô, conecte e libere manualmente.`);
      return;
    }
    if (r.camera && agora - r.ultimoQuadro > r.camera.perdaMs * 2) { nova(); this.avisar("Aguardando a câmera para retomar…"); return; }
    if (this.gerenciando || this.encerrando || this.ativos.size) { nova(); return; }
    r.tentativas++;
    this.gerenciando = true; this.avisar(`Reconectando (tentativa ${r.tentativas})…`);
    try {
      const ids = [...r.sessoes.keys()];
      await this.consultar(ids);
      if (this.retomada !== r) return;
      const aguardando: MembroId[] = [];
      for (const id of ids) {
        const s = this.placa(id), salvo = r.sessoes.get(id)!;
        if (s?.state !== "connected") {
          if (s && s.state !== "unavailable") { falhar(NOME_MEMBRO[id] + ": " + this.motivo(id) + ". Libere manualmente.", id); return; }
          aguardando.push(id); continue;
        }
        const [boot, sessao] = this.identidadeDe(id, s);
        if (boot !== salvo[0]) {
          const motivo = textoReset(s.reset_reason);
          falhar(`${NOME_MEMBRO[id]}: a placa reiniciou${motivo ? " (" + motivo + ")" : ""}. Após reinício não há retomada automática: confira o robô, depois conecte e libere.`, id, "reinicio");
          return;
        }
        const motivoPlaca = id === "cabeca" ? s.mandibula_protecao?.motivo : s.motivo;
        const pausado = r.pausados.get(id);
        if (sessao !== salvo[1] || !this.retomavel(id, s) || !Number.isInteger(s.ultimo_comando) ||
            (pausado === undefined ? !/^perda_(contato(_unificado)?|wifi)$/.test(motivoPlaca) : pausado !== s.ultimo_comando)) {
          falhar(`${NOME_MEMBRO[id]}: pausa da mesma sessão não confirmada (${motivoPlaca || this.motivo(id)}). Libere manualmente.`, id);
          return;
        }
      }
      if (aguardando.length) {
        nova();
        this.avisar(`Aguardando ${aguardando.map((id) => NOME_MEMBRO[id]).join(", ")} responder… (${this.restanteRetomada()} s)`);
        return;
      }
      await this.carregarCatalogo();
      if (this.retomada !== r) return;
      if (r.revisao === undefined || this.catalogo?.revision !== r.revisao) { falhar("A calibração mudou durante a queda. Consulte e libere manualmente."); return; }
      for (const id of ids) for (const junta of Object.keys(this.catalogo?.joints || {})) {
        if (membroDe(junta) !== id) continue;
        const v = this.valores(junta);
        if (Number.isInteger(v.comandado) && v.comandado !== v.alvo) { falhar("Posição de pausa não confirmada em " + NOME_MEMBRO[id] + ". Libere manualmente.", id); return; }
      }
      if (this.relogio.oculto()) { falhar("Retomada cancelada: janela fora de foco."); return; }
      this.prepararContato();
      const res = await Promise.allSettled(ids.map(async (id) => {
        const [boot, sessao] = r.sessoes.get(id)!;
        const corpo = { action: id === "cabeca" ? "retomar" : "habilitar", boot, session: sessao, speed: r.velocidade,
          duration: this.m[id].duracao, confirmed: true, resume_command: this.placa(id).ultimo_comando };
        // O servidor reconfere a revisão da calibração e a pausa da mesma sessão antes de encaminhar.
        try { this.m[id].resultado = await this.tx.post(ROTAS[id].controle, corpo, { "X-Robertao-Camera-Revision": String(r.revisao) }); }
        catch (e) { this.registrarFalha(id, e); throw e; }
        const s = this.placa(id), ident = this.identidadeDe(id, s);
        if (ident[0] !== boot || ident[1] !== sessao + 1 || !this.ativoNaPlaca(id, s)) throw new Error("retomada não confirmada");
        this.ativos.set(id, ident);
        this.m[id].identidade = ident;
        this.m[id].liberadoEm = this.relogio.agora();
        if (!this.contatoSeguro(s)) throw new Error("proteções de contato ou Wi-Fi inativas");
        // Contato desta placa começa já (o vigia de 1 s dela está correndo); não espera os outros.
        this.iniciarContatoMembro(id);
      }));
      const falhas = res.flatMap((x, i) => x.status === "rejected" ? [NOME_MEMBRO[ids[i]] + ": " + (x.reason as Error).message] : []);
      const falhaContato = this.falhaDuranteLiberacao; this.falhaDuranteLiberacao = null;
      if (this.retomada !== r || falhas.length || this.relogio.oculto() || falhaContato) {
        const texto = "Retomada interrompida" + (falhas.length ? ": " + falhas.join(" · ") : falhaContato ? ": " + falhaContato.texto : "") + ". Consulte e libere manualmente.";
        if (this.retomada === r) this.retomada = null;
        this.gerenciando = false;
        this.evento({ tipo: "retomada_falhou", texto });
        if (this.ativos.size) await this.parar(texto); else this.avisar(texto);
        return;
      }
      this.retomada = null;
      const agoraOk = this.relogio.agora();
      this.retomadasRecentes = [...this.retomadasRecentes.filter((t) => agoraOk - t < JANELA_INSTAVEL_MS), agoraOk];
      if (r.camera) {
        const eixos: Camera["eixos"] = {};
        for (const [junta, e] of Object.entries(r.camera.eixos)) {
          const v = this.valores(junta);
          if (!Number.isInteger(v.comandado) || v.comandado! < e.min || v.comandado! > e.max) continue;
          // A âncora original continua: a pose do operador volta a mapear para as mesmas posições.
          eixos[junta] = { ...e, filtrado: v.comandado!, segurando: true };
        }
        this.camera = Object.keys(eixos).length ? { ...r.camera, eixos, ultimoQuadro: this.relogio.agora() } : null;
      }
      for (const id of this.ativos.keys()) this.iniciarContatoMembro(id);
      const segundos = ((this.relogio.agora() - r.inicio) / 1000).toFixed(1);
      let texto = `Conexão restabelecida em ${segundos} s. Controle retomado na posição em que pausou` + (r.camera ? "; câmera segurando até o próximo quadro." : ".");
      // A pose que a queda interrompeu continua do mesmo passo, replanejada a partir da posição atual
      // (sem isso o robô ficava parado no meio do movimento, parecendo travado).
      if (r.execucao && !r.camera && [...new Set(r.execucao.poses.flatMap((q) => Object.keys(q.targets).map(membroDe)))].every((id) => this.ativos.has(id))) {
        try {
          this.execucao = { ...r.execucao, chegou: null };
          this.proximaPose();
          texto += ` Continuando "${r.execucao.poses[r.execucao.indice].name}" (${r.execucao.indice + 1}/${r.execucao.poses.length}).`;
        } catch (e: any) { this.execucao = null; texto += " A pose não pôde continuar: " + e.message; }
      }
      this.evento({ tipo: "retomado", texto });
      this.avisar(texto);
    } catch (e: any) {
      const texto = "Reconexão automática interrompida: " + e.message;
      falhar(texto);
      if (this.ativos.size) { this.gerenciando = false; await this.parar(texto); }
    } finally { this.gerenciando = false; this.avisar(); }
  }

  /** Pausa um único membro ("parar" mantém o sinal). Os demais seguem em contato. */
  async pausarMembro(id: MembroId) {
    if (this.encerrando) return;
    if (this.ativos.size === 1 && this.ativos.has(id)) return this.parar();
    const salvo = this.ativos.get(id);
    this.relogio.cancelar(this.m[id].timer); this.m[id].timer = null; this.m[id].pendentes = {}; this.m[id].expressao = null;
    if (salvo) { this.execucao = null; this.camera = null; }
    await this.m[id].voo;
    this.ativos.delete(id);
    if (!salvo && !(id === "cabeca" ? this.placa(id)?.unificado?.ativo : this.placa(id)?.ativa)) {
      this.avisar(NOME_MEMBRO[id] + ": nada a pausar."); return;
    }
    try { this.m[id].resultado = await this.comando(id, "parar"); this.avisar(NOME_MEMBRO[id] + " pausado. Posição mantida com sinal."); }
    catch (e: any) { this.registrarFalha(id, e); this.m[id].incerto = true; this.avisar(NOME_MEMBRO[id] + ": pausa sem confirmação. Consulte de novo."); }
  }

  definirVelocidade(v: number) {
    if (!Number.isInteger(v) || v < 0 || v > 180) throw new Error("Velocidade de 0 a 180 °/s.");
    const minimo = this.velocidadeMinima(this.ativos.size ? undefined : MEMBROS);
    this.velocidade = Math.max(v, this.ativos.size ? minimo : 0);
    this.avisar();
  }

  definirPreferencias(p: { autoRetomar?: boolean; rampa?: boolean; aceleracao?: number }) {
    if (p.autoRetomar !== undefined) { this.autoRetomar = p.autoRetomar; if (!p.autoRetomar) this.cancelarRetomada(); }
    if (p.rampa !== undefined) this.rampa = p.rampa;
    if (p.aceleracao !== undefined && Number.isFinite(p.aceleracao)) this.aceleracao = Math.max(5, Math.min(200, p.aceleracao));
    this.avisar();
  }

  /** Preparar manutenção da cabeça: só com PCA e servos sem energia (confirmado na interface). */
  async manutencaoCabeca(potenciaDesligada: boolean) {
    if (!potenciaDesligada) throw new Error("Confirme PCA inteira e servos sem energia.");
    this.cancelarRetomada();
    if (this.ativos.has("cabeca")) await this.pausarMembro("cabeca");
    try { this.m.cabeca.resultado = await this.comando("cabeca", "manutencao", { power_off: true }); this.avisar("Cabeça em manutenção."); }
    catch (e: any) { this.registrarFalha("cabeca", e); this.avisar("Manutenção sem confirmação: " + e.message); throw e; }
  }

  /** Desligar sinais (cancela o PWM). Exige confirmação; a carga pode cair. */
  async desligar(ids: MembroId[], confirmado: boolean) {
    if (!confirmado) throw new Error("Confirme que a estrutura está apoiada antes de desligar os sinais.");
    if (this.gerenciando) throw new Error("Aguarde a operação em andamento.");
    this.cancelarRetomadaInterna();
    for (const id of ids) {
      this.relogio.cancelar(this.m[id].timer); this.m[id].timer = null; this.m[id].pendentes = {};
    }
    const contatoGeral = ids.filter((id) => this.ativos.has(id));
    if (contatoGeral.length) { this.execucao = null; this.camera = null; }
    await Promise.all(ids.map((id) => this.m[id].voo));
    contatoGeral.forEach((id) => this.ativos.delete(id));
    const alvo = ids.filter((id) => this.podeDesligar(id));
    const res = await Promise.allSettled(alvo.map(async (id) => {
      try { this.m[id].resultado = await this.comando(id, "desabilitar_pwm", { confirmed: true }); }
      catch (e) { this.registrarFalha(id, e); this.m[id].incerto = true; throw e; }
    }));
    const falhas = res.flatMap((r, i) => r.status === "rejected" ? [NOME_MEMBRO[alvo[i]] + ": " + (r.reason as Error).message] : []);
    this.avisar(falhas.length ? "Sinais sem confirmação: " + falhas.join(" · ") + ". Não houve repetição; consulte de novo."
      : alvo.length ? "Sinais desligados em: " + alvo.map((id) => NOME_MEMBRO[id]).join(", ") + ". Os 5 V continuam ligados."
        : "Nenhum membro com sinais ativos para desligar.");
  }

  // ---------------------------------------------------------------- alvos
  private validar(junta: string, v: number) {
    const id = membroDe(junta), lim = this.valores(junta);
    if (!this.ativos.has(id) || !Number.isInteger(v) || lim.min === undefined || lim.max === undefined || v < lim.min || v > lim.max)
      throw new Error("Membro indisponível ou posição fora do limite da sessão: " + junta);
  }

  pedir(junta: string, valor: number) {
    if (!this.emGrupo || this.execucao || this.camera) throw new Error("Libere o controle e aguarde a execução atual.");
    this.validar(junta, valor);
    const id = membroDe(junta);
    this.pedidos[junta] = valor;
    this.m[id].pendentes[junta] = valor;
    this.m[id].expressao = null;
    this.avisar();
  }

  executarExpressao(idExpressao: string) {
    if (!this.ativos.has("cabeca") || this.encerrando) throw new Error("Libere a cabeça antes de executar uma expressão.");
    if (this.execucao || this.camera) throw new Error("Aguarde a execução atual.");
    this.m.cabeca.pendentes = {};
    this.m.cabeca.expressao = idExpressao;
    this.avisar("Expressão enviada na próxima rodada de contato.");
  }

  /**
   * Quanto cada articulação vai andar (posição comandada → alvo), maiores deslocamentos primeiro.
   * Sem posição comandada conhecida o deslocamento é NaN e vai para o topo da lista.
   */
  previaMovimento(alvos: Record<string, number>) {
    const r: { junta: string; de: number | undefined; para: number; delta: number }[] = [];
    for (const [junta, para] of Object.entries(alvos)) {
      const de = this.valores(junta).comandado;
      const delta = Number.isInteger(de) ? para - de! : NaN;
      if (delta !== 0) r.push({ junta, de, para, delta });
    }
    const peso = (d: number) => (Number.isNaN(d) ? Infinity : Math.abs(d));
    return r.sort((a, b) => peso(b.delta) - peso(a.delta));
  }

  private confere(alvos: Record<string, number>) {
    return Object.entries(alvos).every(([j, v]) => { const r = this.valores(j); return r.comandado === v && r.alvo === v; });
  }

  /**
   * Nada pendente e a última posição pedida confirmada. `contatoEmVoo`: aceita uma rodada de contato
   * em andamento (com quatro membros a 180 ms quase sempre há uma; ela não muda alvos).
   */
  semPendencias(contatoEmVoo = false) {
    return MEMBROS.every((id) => !Object.keys(this.m[id].pendentes).length && !this.m[id].expressao && (contatoEmVoo || !this.m[id].voo))
      && this.confere(this.ultimoEnvio);
  }

  executarPrograma(p: Programa, todos: Programa[]) {
    if (!this.emGrupo || this.execucao || this.camera) throw new Error("Libere o controle e aguarde a execução atual.");
    if (!MEMBROS.every((id) => !Object.keys(this.m[id].pendentes).length) || !this.confere(this.ultimoEnvio))
      throw new Error("Aguarde a confirmação dos ajustes pendentes.");
    const poses = p.kind === "pose" ? [p] : (p.steps || []).map((id) => todos.find((q) => q.id === id && q.kind === "pose"));
    if (poses.some((q) => !q)) throw new Error("Uma pose da sequência está indisponível.");
    for (const q of poses as Programa[]) for (const [j, v] of Object.entries(q.targets || {})) this.validar(j, v);
    this.execucao = { indice: 0, poses: (poses as Programa[]).map((q) => ({ name: q.name, targets: { ...q.targets } })),
      espera: p.settle_ms ?? 0, chegou: null, prazo: 0 };
    this.proximaPose();
  }

  private enfileirarAlvos(alvos: Record<string, number>) {
    for (const [j, v] of Object.entries(alvos)) { this.validar(j, v); this.pedidos[j] = v; this.m[membroDe(j)].pendentes[j] = v; }
  }

  private proximaPose() {
    const e = this.execucao!, pose = e.poses[e.indice];
    for (const [j, v] of Object.entries(pose.targets)) this.validar(j, v);
    // Todas as articulações da pose saem juntas (cada placa anda com a velocidade e a rampa da sessão).
    this.enfileirarAlvos(Object.fromEntries(Object.entries(pose.targets).filter(([j, v]) => !this.confere({ [j]: v }))));
    e.chegou = null; e.prazo = this.relogio.agora() + PRAZO_POSE_MS;
    this.avisar(`Executando ${e.indice + 1}/${e.poses.length} · ${pose.name}`);
  }

  private avaliarExecucao() {
    const e = this.execucao;
    if (!e) return;
    if (this.relogio.agora() > e.prazo) { void this.parar("Tempo esgotado na pose " + (e.indice + 1)); return; }
    if (!this.confere(e.poses[e.indice].targets)) { e.chegou = null; return; }
    e.chegou ??= this.relogio.agora();
    if (this.relogio.agora() - e.chegou >= e.espera) {
      e.indice++;
      if (e.indice === e.poses.length) { this.execucao = null; this.avisar("Posições comandadas confirmadas."); }
      else this.proximaPose();
    }
  }

  /** Grava a posição comandada atual dos membros liberados. */
  capturarPose(): Record<string, number> {
    if (!this.emGrupo) throw new Error("Libere os membros no Início para salvar a posição.");
    if (this.execucao || this.camera) throw new Error("Pause a execução ou o controle por câmera antes de salvar.");
    // Contato em voo não muda alvos (o lote já entrou em ultimoEnvio e só confere depois da resposta):
    // com quatro membros a 180 ms quase sempre há um em voo, e exigir zero bloqueava o salvamento.
    if (!this.semPendencias(true)) throw new Error("Aguarde a confirmação da posição atual antes de salvar.");
    const alvos: Record<string, number> = {};
    for (const junta of Object.keys(this.catalogo?.joints || {})) {
      const id = membroDe(junta);
      if (!this.ativos.has(id)) continue;
      const v = this.valores(junta).comandado;
      if (Number.isInteger(v)) alvos[junta] = v;
    }
    for (const [j, v] of Object.entries(alvos)) this.validar(j, v);
    return alvos;
  }

  // ---------------------------------------------------------------- câmera
  /**
   * Inicia o controle por câmera. `ancoraNeutra`: a pose da pessoa é absoluta (repouso dela =
   * neutro salvo de cada eixo), usado na réplica pela visão do robô; senão, relativa à posição atual.
   */
  iniciarCamera(limites: Record<string, { min: number; max: number; rest?: number }>, revisao: number, velocidade: number,
    opcoes: { ancoraNeutra?: boolean; perdaMs?: number } = {}) {
    const perdaMs = Math.max(200, Math.min(1500, opcoes.perdaMs ?? PERDA_CAMERA_MS));
    if (this.ocupado || this.execucao || this.camera || !Number.isInteger(velocidade) || velocidade < 0 || velocidade > 180)
      throw new Error("Velocidade ou sessão indisponível para o controle por câmera.");
    if (!this.emGrupo) throw new Error("Libere os membros antes de iniciar o controle por câmera.");
    if (!this.semPendencias(true)) throw new Error("Aguarde a confirmação dos alvos atuais.");
    if (revisao !== this.catalogo?.revision) throw new Error("A calibração mudou. Consulte e libere de novo.");
    const ativos = [...this.ativos.keys()];
    if (ativos.some((id) => !this.ativoNaPlaca(id, this.placa(id)) || !this.contatoSeguro(this.placa(id))))
      throw new Error("Sessão pausada ou proteções de conexão inativas. Confira os membros.");
    const minimo = this.velocidadeMinima(ativos);
    if (velocidade < minimo) throw new Error("Um membro requer velocidade mínima de " + minimo + " °/s.");
    const eixos: Camera["eixos"] = {};
    for (const [junta, b] of Object.entries(limites)) {
      const id = membroDe(junta);
      if (!this.ativos.has(id)) continue;
      const v = this.valores(junta);
      if (!Number.isInteger(v.comandado) || v.comandado !== v.alvo) continue;
      const min = Math.max(b.min, v.min ?? b.min), max = Math.min(b.max, v.max ?? b.max);
      if (min > v.comandado! || v.comandado! > max || min === max) continue;
      const ancora = opcoes.ancoraNeutra && Number.isInteger(b.rest) ? Math.max(min, Math.min(max, b.rest!)) : v.comandado!;
      eixos[junta] = { membro: id, min, max, ancora, filtrado: v.comandado!, segurando: true };
    }
    if (!Object.keys(eixos).length) throw new Error("Nenhum eixo elegível. Confira a calibração e aguarde os alvos atuais.");
    this.camera = { revisao, velocidade, minimo, eixos, ultimoQuadro: this.relogio.agora(), perdaMs };
    this.avisar("Controle por câmera ativo.");
    return Object.keys(eixos);
  }

  /** Câmera ativa ou aguardando a retomada (a tela continua mandando quadros). */
  get cameraEmUso() { return !!this.camera || !!this.retomada?.camera; }

  velocidadeCamera(v: number) {
    const c = this.camera ?? this.retomada?.camera;
    if (c && Number.isInteger(v) && v >= c.minimo && v <= 180) { c.velocidade = v; if (this.retomada?.camera) this.retomada.velocidade = v; }
  }

  /**
   * Um quadro do rastreamento. `deltas` vai de -1 a 1 em torno da referência do operador.
   * O filtro de ruído fica na tela (One Euro). Aqui o alvo segue o sinal direto (sem segunda
   * média, que só atrasava), com histerese de 0,75° e limite de variação por quadro.
   * O firmware ainda limita a velocidade em °/s.
   */
  quadroCamera(deltas: Record<string, number>) {
    if (!this.camera && this.retomada?.camera) { this.retomada.ultimoQuadro = this.relogio.agora(); return; }
    const c = this.camera;
    if (!c) return;
    const agora = this.relogio.agora();
    if (agora - c.ultimoQuadro > c.perdaMs) { void this.parar("Controle pausado por perda de vídeo."); return; }
    const dt = Math.max(0, Math.min(0.12, (agora - c.ultimoQuadro) / 1000));
    c.ultimoQuadro = agora;
    for (const [junta, e] of Object.entries(c.eixos)) {
      const d = deltas[junta], fila = this.m[e.membro].pendentes;
      if (!Number.isFinite(d)) { delete fila[junta]; e.segurando = true; continue; }
      if (e.segurando) {
        const alvo = this.valores(junta).alvo;
        e.filtrado = Number.isInteger(alvo) ? alvo! : e.ancora;
        this.pedidos[junta] = e.filtrado; e.segurando = false; e.recuperando = true;
      }
      const sinal = Math.max(-1, Math.min(1, d));
      const vao = sinal >= 0 ? e.max - e.ancora : e.ancora - e.min;
      const bruto = e.ancora + sinal * vao;
      // Limita a mudança do alvo em cada quadro, inclusive após oclusão ou troca de pose.
      // Primeiro quadro: no máximo 1 grau; depois, passo limitado pelo tempo e velocidade.
      const passo = Math.min(6, Math.max(1, Math.min(60, Math.max(1, c.velocidade * 2)) * dt));
      e.filtrado += Math.max(-passo, Math.min(passo, bruto - e.filtrado));
      const atual = this.pedidos[junta] ?? e.ancora;
      if (Math.abs(e.filtrado - atual) < HISTERESE_CAMERA_GRAUS) continue;
      const alvo = Math.max(e.min, Math.min(e.max, Math.round(e.filtrado)));
      if (alvo !== atual) { this.pedidos[junta] = alvo; fila[junta] = alvo; }
    }
  }

  pararCamera(mensagem: string) {
    if (this.retomada?.camera) { this.cancelarRetomada(mensagem); return; }
    if (this.camera) void this.parar(mensagem);
  }

  // ---------------------------------------------------------------- janela
  /** Janela oculta, minimizada ou fechada: pausa como o painel atual. */
  observarJanela(janela: Window, documento: Document) {
    documento.addEventListener("visibilitychange", () => {
      if (!documento.hidden) return;
      if (this.retomada) this.cancelarRetomada("Retomada cancelada: janela fora de foco ou minimizada.");
      if (this.ativos.size) void this.parar("Janela fora de foco ou minimizada.");
    });
    janela.addEventListener("pagehide", () => {
      this.cancelarRetomadaInterna();
      if (!this.ativos.size) return;
      // Sem esperar a resposta em voo: a página está fechando; "parar" segue com keepalive.
      this.fechando = true;
      for (const id of MEMBROS) this.m[id].voo = null;
      void this.parar("Janela fechada.");
    });
    janela.addEventListener("beforeunload", (ev) => { if (this.ativos.size || this.retomada) { ev.preventDefault(); ev.returnValue = ""; } });
  }
}

export function membroDe(junta: string): MembroId {
  const id = junta.split(".")[0];
  if (id === "cabeca" || id === "braco_e" || id === "braco_d" || id === "estomago") return id;
  throw new Error("Junta desconhecida: " + junta);
}

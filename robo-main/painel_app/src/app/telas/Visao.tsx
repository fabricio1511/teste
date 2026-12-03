/**
 * Visão do robô em primeira pessoa: imagem dos olhos-câmera com HUD, identificação de pessoas e
 * objetos (detector local, 80 classes) e o estado do rastreamento do próprio robô.
 * Ver e identificar é só leitura. A Réplica (opcional) copia a pose da pessoa que o robô vê: passa
 * pela mesma sessão do controle (liberação, trava, rampa, retomada segura, pausa sem imagem).
 */
import { useEffect, useRef, useState } from "react";
import { api, origemServidor } from "../api";
import { Deslizante, graus, Interruptor, nomeJunta, Pagina, SeloNivel, useConfirmacao } from "../componentes";
import { useAcao, useDados, useSessao } from "../contexto";
import { Icone } from "../icones";
import { assinatura, interpolarPontos, OPCOES_OBJETOS, opcoesReplica, Rastreador, type Item } from "../visao";
import { MODELOS, MotorVisao } from "../motorVisao";
import { ancorasReplica, EIXOS_OLHAR, FORA_DA_REPLICA, lerPessoa, MOVE_CAMERA, saltosReplica, SeguidorOlhar, SinaisReplica, type Centro } from "../replica";
import { cantoneiras, desenharZona, etiqueta, traco } from "../desenhoCamera";
import { lerZonas, salvarZonas, zonaEntre, type Zona } from "../operador";
import type { Nivel } from "../telemetria";

type Ponto = { x: number; y: number; visibility?: number };
interface Esqueleto { pose: Ponto[]; maos: Ponto[][] }
const CORPO: [number, number][] = [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24], [0, 11], [0, 12]];
const MAO: [number, number][] = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];
/** Sem quadro NOVO do olho do robô por mais que isto, a réplica pausa (a câmera manda ~3 a 5 qps). */
const PERDA_REPLICA_MS = 1200;
/** Sem quadro novo por mais que isto, a tela avisa "imagem parada" (o servidor repete o último). */
const PARADA_MS = 1500;
/** Prazo de cada pedido de imagem: resposta presa não congela a tela. */
const PRAZO_MS = 2500;
/** Realce só para exibir (a IA usa a imagem original): contraste, cor e nitidez leves. */
const REALCE = "contrast(1.1) saturate(1.18) brightness(1.04) url(#visao-nitidez)";

type Lado = "esquerda" | "direita";
type Modo = Lado | "ambos";
const NOME_LADO: Record<Lado, string> = { esquerda: "Olho esquerdo", direita: "Olho direito" };
const INTERVALO_MS = 70;          // consulta frequente; quadro repetido não é decodificado
interface InfoCamera { rotacao: number; conectada: boolean; idade_s: number | null }
interface Tracking { pessoa_detectada?: boolean; comando_cabeca?: string; erro_x?: number; tracking_id?: number }
interface EstadoOlho { qps: number; semImagem: boolean; parada: number; resolucao: string; itens: Item[]; ms: number }
const VAZIO: EstadoOlho = { qps: 0, semImagem: true, parada: 0, resolucao: "", itens: [], ms: 0 };
/** Captura e análise avançam em cadências independentes. */
interface QuadroOlho { trabalho: HTMLCanvasElement; atual: HTMLCanvasElement; analisando: boolean; realce: boolean;
  assin: string; tNovo: number; intervalo: number; tDet: number; novos: number[]; itens: Item[]; esq: Esqueleto | null;
  esqAntes: Esqueleto | null; semImagem: boolean; ms: number; pintado: number }
const corDaClasse = (c: string) => (c === "person" ? "#5EB8FF" : "#FFC24B");

/** Onde a imagem do olho ficou dentro do canvas (para marcar zonas com o ponteiro). */
const areaDaImagem = new WeakMap<HTMLCanvasElement, { dx: number; dy: number; dw: number; dh: number; dpr: number }>();

function desenharHud(c: HTMLCanvasElement, img: HTMLCanvasElement | null, o: { lado: Lado; itens: Item[]; agora: number; qps: number; semImagem: boolean; tracking: Tracking | null; principal: boolean; esqueleto?: Esqueleto | null; replicando?: boolean;
  parada?: number | null; ultimoQuadro?: number; zonas?: Zona[]; rascunho?: Zona | null; aviso?: string; alvo?: number | null }) {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const L = Math.round(c.clientWidth * dpr), A = Math.round(c.clientHeight * dpr);
  if (!L || !A) return;
  if (c.width !== L || c.height !== A) { c.width = L; c.height = A; }
  const g = c.getContext("2d")!;
  g.fillStyle = "#03050A"; g.fillRect(0, 0, L, A);
  // Imagem ajustada à área (sem distorcer), centralizada.
  let dx = 0, dy = 0, dw = L, dh = A;
  if (img && img.width) {
    const k = Math.min(L / img.width, A / img.height);
    dw = img.width * k; dh = img.height * k; dx = (L - dw) / 2; dy = (A - dh) / 2;
    g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "low";
    g.drawImage(img, dx, dy, dw, dh);
    if (o.parada) { g.fillStyle = "rgba(3,5,10,.5)"; g.fillRect(dx, dy, dw, dh); }
  }
  areaDaImagem.set(c, { dx, dy, dw, dh, dpr });
  // Zonas do robô neste olho (membros dele na imagem): ignoradas pela réplica.
  for (const z of [...(o.zonas || []), ...(o.rascunho ? [o.rascunho] : [])])
    desenharZona(g, dx + z.x * dw, dy + z.y * dh, z.w * dw, z.h * dh, dpr, L, A, z !== o.rascunho);
  const fonte = (t: number, peso = 600) => `${peso} ${t * dpr}px "Segoe UI Variable", "Segoe UI", system-ui, sans-serif`;
  // Esqueleto da pessoa seguida pela réplica (verde quando a réplica está ativa): núcleo claro e halo.
  if (o.esqueleto && img) {
    const X = (q: Ponto) => dx + q.x * dw, Y = (q: Ponto) => dy + q.y * dh;
    const cor = o.replicando ? "#3EF0B4" : "#9FE8D0";
    const vis = (q?: Ponto) => !!q && (q.visibility ?? 1) > .5;
    for (const [a, b] of CORPO) { const pa = o.esqueleto.pose[a], pb = o.esqueleto.pose[b];
      if (vis(pa) && vis(pb)) traco(g, [{ x: X(pa), y: Y(pa) }, { x: X(pb), y: Y(pb) }], cor, o.principal ? 3.2 : 2.4, dpr, false); }
    g.save(); g.lineCap = "round"; g.strokeStyle = cor; g.globalAlpha = .9; g.lineWidth = 1.6 * dpr; g.beginPath();
    for (const mao of o.esqueleto.maos) for (const [a, b] of MAO) if (mao[a] && mao[b]) { g.moveTo(X(mao[a]), Y(mao[a])); g.lineTo(X(mao[b]), Y(mao[b])); }
    g.stroke(); g.restore();
    g.save(); g.lineWidth = 1.6 * dpr; g.strokeStyle = cor;
    for (const i of [0, 11, 12, 13, 14, 15, 16]) { const q = o.esqueleto.pose[i]; if (vis(q)) { g.beginPath(); g.arc(X(q), Y(q), 4 * dpr, 0, Math.PI * 2); g.fillStyle = "#06101C"; g.fill(); g.stroke(); } }
    g.restore();
  }
  // Pessoas e objetos: cantoneiras de mira e etiqueta (some aos poucos quando não é mais vista).
  for (const it of o.itens) {
    const idade = o.agora - it.visto, alfa = o.ultimoQuadro && it.visto >= o.ultimoQuadro ? 1 : Math.max(0.25, 1 - idade / 900);
    const x = dx + it.caixa.x * dw, y = dy + it.caixa.y * dh, w = it.caixa.w * dw, h = it.caixa.h * dh;
    const marcado = it.id === o.alvo && it.classe === "person";
    const cor = marcado ? "#22E1FF" : corDaClasse(it.classe);
    g.save(); g.globalAlpha = alfa;
    g.fillStyle = it.classe === "person" ? "rgba(94,184,255,.06)" : "rgba(255,194,75,.05)"; g.fillRect(x, y, w, h);
    g.strokeStyle = cor; g.globalAlpha = alfa * .35; g.lineWidth = 1 * dpr; g.strokeRect(x, y, w, h); g.globalAlpha = alfa;
    cantoneiras(g, x, y, w, h, cor, dpr, it.classe === "person" ? 20 : 14);
    const ty = y - 26 * dpr < Math.max(dy, 40 * dpr) ? y + 6 * dpr : y - 26 * dpr;
    etiqueta(g, marcado ? "ALVO DO OLHAR" : `${it.nome.toUpperCase()} ${Math.round(it.conf * 100)}%`, x, ty, cor, dpr, L, A, o.principal ? 11 : 9.5);
    if (marcado) { g.beginPath(); g.arc(x + w / 2, y + h * 0.18, 7 * dpr, 0, Math.PI * 2); g.strokeStyle = cor; g.lineWidth = 2 * dpr; g.stroke(); }
    g.restore();
  }
  if (o.aviso && o.principal) etiqueta(g, o.aviso, 20 * dpr, A - 74 * dpr, "#FF8095", dpr, L, A, 10.5);
  // HUD: cantos, mira e rótulos.
  g.strokeStyle = "rgba(238,242,251,.55)"; g.lineWidth = 2 * dpr;
  const m = 14 * dpr, t = 26 * dpr;
  for (const [cx, cy, sx, sy] of [[m, m, 1, 1], [L - m, m, -1, 1], [m, A - m, 1, -1], [L - m, A - m, -1, -1]]) {
    g.beginPath(); g.moveTo(cx, cy + sy * t); g.lineTo(cx, cy); g.lineTo(cx + sx * t, cy); g.stroke();
  }
  g.strokeStyle = "rgba(238,242,251,.45)"; g.lineWidth = 1.5 * dpr;
  g.beginPath(); g.arc(L / 2, A / 2, 10 * dpr, 0, Math.PI * 2); g.moveTo(L / 2 - 20 * dpr, A / 2); g.lineTo(L / 2 - 12 * dpr, A / 2);
  g.moveTo(L / 2 + 12 * dpr, A / 2); g.lineTo(L / 2 + 20 * dpr, A / 2); g.stroke();
  g.font = fonte(o.principal ? 12 : 10.5, 700); g.textBaseline = "top"; g.fillStyle = "rgba(238,242,251,.9)";
  g.fillText(`${NOME_LADO[o.lado].toUpperCase()} · ${o.semImagem ? "SEM IMAGEM" : o.parada ? `IMAGEM PARADA · HÁ ${Math.round(o.parada)} S` : `AO VIVO · ${o.qps} QPS`}${o.replicando ? " · RÉPLICA" : ""}`, m + 6 * dpr, m + 6 * dpr);
  if (o.semImagem) {
    g.textAlign = "center"; g.font = fonte(o.principal ? 15 : 12); g.fillStyle = "rgba(163,175,201,.95)";
    g.fillText("Sem imagem recente desta câmera", L / 2, A / 2 + 22 * dpr); g.textAlign = "start";
  } else if (o.parada) {
    g.textAlign = "center"; g.font = fonte(o.principal ? 15 : 12, 700); g.fillStyle = "#FBBF24";
    g.fillText(`Imagem parada: a câmera não manda quadro novo há ${Math.round(o.parada)} s`, L / 2, A / 2 + 22 * dpr); g.textAlign = "start";
  }
  // Rastreamento do próprio robô (servidor): seta para onde a cabeça quer ir.
  const tr = o.tracking;
  if (o.principal && tr && !o.semImagem && !o.parada) {
    const txt = tr.pessoa_detectada ? `Rastreando pessoa · cabeça: ${tr.comando_cabeca || "manter"}` : "Rastreamento: nenhuma pessoa";
    g.font = fonte(12, 700); const tw = g.measureText(txt).width + 18 * dpr, th = 24 * dpr;
    const x = (L - tw) / 2, y = A - m - th - 4 * dpr;
    g.fillStyle = "rgba(7,10,18,.78)"; g.beginPath(); g.roundRect(x, y, tw, th, 12 * dpr); g.fill();
    g.fillStyle = tr.pessoa_detectada ? "#34D399" : "rgba(163,175,201,.95)"; g.textBaseline = "middle"; g.fillText(txt, x + 9 * dpr, y + th / 2);
    if (tr.pessoa_detectada && Number.isFinite(tr.erro_x)) {
      const desloc = Math.max(-1, Math.min(1, (tr.erro_x as number) / 160)) * (L / 2 - 40 * dpr);
      g.strokeStyle = "#34D399"; g.lineWidth = 2.5 * dpr; g.beginPath(); g.moveTo(L / 2, A / 2); g.lineTo(L / 2 + desloc, A / 2); g.stroke();
      g.beginPath(); g.arc(L / 2 + desloc, A / 2, 5 * dpr, 0, Math.PI * 2); g.fillStyle = "#34D399"; g.fill();
    }
  }
}

export function Visao() {
  const [modo, setModo] = useState<Modo>("esquerda");
  const [identificar, setIdentificar] = useState(true);
  const [realcar, setRealcar] = useState(true);
  const [limiar, setLimiar] = useState(0.45);
  const [cameras, setCameras] = useState<Record<Lado, InfoCamera> | null>(null);
  const [tracking, setTracking] = useState<Tracking | null>(null);
  const [olhos, setOlhos] = useState<Record<Lado, EstadoOlho>>({ esquerda: VAZIO, direita: VAZIO });
  const [detector, setDetector] = useState<{ estado: "desligado" | "carregando" | "pronto" | "erro"; delegado?: string; erro?: string }>({ estado: "desligado" });
  const [historico, setHistorico] = useState<Record<string, { nome: string; visto: number; conf: number }>>({});
  const sessao = useSessao();
  const executar = useAcao();
  const { porId } = useDados();
  /** IA no Worker (detector e réplica): a linha principal fica livre para o contato e o desenho. */
  const motor = useRef<MotorVisao | null>(null);
  const obterMotor = () => (motor.current ??= new MotorVisao());
  const criarReplica = async (comPescoco: boolean, cpu: boolean) => {
    const op = opcoesReplica(comPescoco), m = obterMotor();
    await Promise.all([m.criar("pose", "pose", MODELOS.pose, op.pose, cpu), m.criar("maos", "maos", MODELOS.maos, op.maos, cpu),
      m.criar("rosto", "rosto", MODELOS.rosto, op.rosto, cpu)]);
  };
  const [pedir, dialogo] = useConfirmacao();
  const [mostrarRep, setMostrarRep] = useState(false);
  const [espelhar, setEspelhar] = useState(true);
  const [comPescoco, setComPescoco] = useState(false);
  const [velRep, setVelRep] = useState(10);
  const [conferidoRep, setConferidoRep] = useState(false);
  /** Copiar a pose (réplica) e/ou seguir com o olhar a pessoa marcada na imagem. */
  const [copiar, setCopiar] = useState(true);
  const [seguir, setSeguir] = useState(false);
  const [olharPescoco, setOlharPescoco] = useState(true);
  const [inverterOlharH, setInverterOlharH] = useState(false);
  const [inverterOlharV, setInverterOlharV] = useState(false);
  const [alvo, setAlvo] = useState<number | null>(null);
  const [modelosRep, setModelosRep] = useState<"desligado" | "carregando" | "pronto" | "erro">("desligado");
  const [infoRep, setInfoRep] = useState({ pessoas: 0, seguindo: false, eixos: 0, acompanhados: 0, ignorados: "" });
  /** Zonas onde os membros do próprio robô aparecem em cada olho: a réplica ignora o que cair nelas. */
  const [zonas, setZonas] = useState<Record<Lado, Zona[]>>(() => ({ esquerda: lerZonas("visao-esquerda"), direita: lerZonas("visao-direita") }));
  const [marcando, setMarcando] = useState<Lado | null>(null);
  const marca = useRef({ inicio: null as { x: number; y: number } | null, rascunho: null as Zona | null });
  const telas = { esquerda: useRef<HTMLCanvasElement>(null), direita: useRef<HTMLCanvasElement>(null) };
  const ref = useRef({ det: null as any, falhas: [] as number[], cpu: false, cameras: null as Record<Lado, InfoCamera> | null, tracking: null as Tracking | null,
    rastreadores: { esquerda: new Rastreador(700), direita: new Rastreador(700) } as Record<Lado, Rastreador>, identificar, limiar, realcar,
    zonas: { esquerda: [] as Zona[], direita: [] as Zona[] } as Record<Lado, Zona[]>,
    rep: { ignorados: "", modelos: null as any, mostrar: false, ativa: false, espelhar: true, eixos: new Set<string>(), centro: null as Centro | null,
      sinais: new SinaisReplica(), ultimaInfo: 0, copiar: true, seguir: false, eixosOlhar: new Set<string>(), seguidor: new SeguidorOlhar(),
      alvo: null as number | null, alvoVisto: 0, olharPescoco: true, inverterH: false, inverterV: false } });
  ref.current.identificar = identificar; ref.current.limiar = limiar; ref.current.realcar = realcar; ref.current.cameras = cameras; ref.current.tracking = tracking;
  ref.current.rep.mostrar = mostrarRep; ref.current.rep.espelhar = espelhar; ref.current.rep.alvo = alvo;
  Object.assign(ref.current.rep, { inverterH: inverterOlharH, inverterV: inverterOlharV });
  const ladoReplica: Lado = modo === "ambos" ? "esquerda" : modo;
  const replicando = !!sessao.camera && ref.current.rep.ativa;
  const lados: Lado[] = modo === "ambos" ? ["esquerda", "direita"] : [modo];
  const comPescocoRef = useRef(comPescoco); comPescocoRef.current = comPescoco;
  const marcandoRef = useRef(marcando); marcandoRef.current = marcando;
  ref.current.zonas = zonas;

  const iniciarReplica = () => executar(async () => {
    const r = ref.current.rep;
    if (!sessao.emGrupo) throw new Error("Libere os membros no Início antes de iniciar.");
    if (!copiar && !seguir) throw new Error("Escolha copiar a pose, seguir com o olhar, ou os dois.");
    if (!conferidoRep) throw new Error("Confirme o espaço e o corte de energia antes de iniciar.");
    if (copiar && !r.modelos) throw new Error("Aguarde os modelos de corpo, mãos e rosto carregarem.");
    if (seguir && !identificar) throw new Error("Ligue a identificação de pessoas para seguir com o olhar.");
    if (seguir && !sessao.ativos.has("cabeca")) throw new Error("Libere a cabeça para seguir com o olhar.");
    if (olhos[ladoReplica].semImagem) throw new Error("O olho escolhido está sem imagem.");
    const perfil = await api<{ revision: number; axes: Record<string, { min: number; max: number; rest: number }> }>("/camera-control/limits");
    // Olhar: olhos (e pescoço, se escolhido) ficam com o seguidor; a réplica não mexe neles.
    const doOlhar = (id: string) => seguir && EIXOS_OLHAR.includes(id) && (olharPescoco || !/pescoco/.test(id));
    const daReplica = (id: string) => copiar && !FORA_DA_REPLICA.test(id) && (comPescoco || !MOVE_CAMERA.test(id)) && !doOlhar(id);
    const limites = ancorasReplica(Object.fromEntries(Object.entries(perfil.axes).filter(([id]) => doOlhar(id) || daReplica(id))), sessao.catalogo?.joints || {});
    if (!Object.keys(limites).length) throw new Error("Nenhum eixo disponível para os modos escolhidos.");
    // Âncora longe da posição atual = o robô anda assim que começa: mostrar e confirmar antes.
    const saltos = saltosReplica(limites, (j) => sessao.valores(j).comandado);
    if (saltos.length && !(await pedir({ titulo: "Iniciar?", confirmar: "Iniciar",
      texto: <><p>Com a pessoa em repouso, {saltos.length} articulação(ões) andam mais de 20° assim que começar:</p>
        <ul>{saltos.slice(0, 6).map((m) => <li key={m.junta}>{nomeJunta(m.junta, porId)}: {graus(m.de)} → <strong>{graus(m.para)}</strong></li>)}</ul></> })))
      throw new Error("Não iniciado.");
    const eixos = sessao.iniciarCamera(limites, perfil.revision, velRep, { ancoraNeutra: true, perdaMs: PERDA_REPLICA_MS });
    r.sinais.limpar(); r.seguidor.zerar();
    r.eixos = new Set(eixos.filter((id) => !doOlhar(id))); r.eixosOlhar = new Set(eixos.filter(doOlhar));
    Object.assign(r, { copiar, seguir, olharPescoco, ativa: true });
  }, seguir && copiar ? "Ativo: copiando a pose e seguindo a pessoa marcada com o olhar." : seguir ? "Ativo: seguindo a pessoa marcada com o olhar." : "Réplica ativa: o robô copia a pessoa que está vendo.");
  const pausarReplica = () => { ref.current.rep.ativa = false; sessao.pararCamera("Réplica e olhar pausados pelo operador."); };

  // Câmeras (rotação e estado) e rastreamento do robô.
  useEffect(() => {
    let vivo = true;
    const ler = async () => {
      api<Record<Lado, InfoCamera>>("/vision/cameras", { prazoMs: 3000 }).then((c) => vivo && setCameras(c)).catch(() => {});
      fetch(origemServidor() + "/tracking_atual", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).then((t) => vivo && setTracking(t)).catch(() => vivo && setTracking(null));
    };
    ler(); const t = setInterval(ler, 700);
    return () => { vivo = false; clearInterval(t); };
  }, []);

  // Detector: carrega quando a identificação está ligada; recria na CPU se falhar.
  useEffect(() => {
    if (!identificar) return;
    let vivo = true;
    const r = ref.current;
    if (r.det) { setDetector((d) => ({ ...d, estado: "pronto" })); return; }
    setDetector({ estado: "carregando" });
    obterMotor().criar("objetos", "objetos", MODELOS.objetos, OPCOES_OBJETOS, r.cpu).then((delegado) => {
      if (!vivo) return;
      r.det = true; setDetector({ estado: "pronto", delegado });
    }).catch((e) => vivo && setDetector({ estado: "erro", erro: String(e?.message || e) }));
    return () => { vivo = false; };
  }, [identificar]); // eslint-disable-line react-hooks/exhaustive-deps
  // Ao sair da tela, o Worker (e a memória de GPU dos modelos) é encerrado.
  useEffect(() => () => { ref.current.det = null; ref.current.rep.modelos = null; motor.current?.encerrar(); motor.current = null; }, []);

  // Modelos da réplica: carregados ao mostrar o esqueleto; recriados se o pescoço entrar/sair.
  useEffect(() => {
    const r = ref.current.rep;
    if (!mostrarRep) return;
    let vivo = true;
    setModelosRep("carregando");
    r.modelos = null;
    criarReplica(comPescoco, false).then(() => {
      if (!vivo) return;
      r.modelos = true; setModelosRep("pronto");
    }).catch(() => vivo && setModelosRep("erro"));
    return () => { vivo = false; };
  }, [mostrarRep, comPescoco]);
  // A sessão saiu do modo câmera (pausa, queda sem retomada, outro motivo): a réplica para.
  useEffect(() => { if (!sessao.cameraEmUso && ref.current.rep.ativa) ref.current.rep.ativa = false; });
  // Trocar de olho com a réplica ativa pausa (a referência mudaria).
  useEffect(() => { if (ref.current.rep.ativa) { ref.current.rep.ativa = false; sessao.pararCamera("Réplica pausada ao trocar de olho."); } }, [modo]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => {
    const r = ref.current.rep;
    if (r.ativa) { r.ativa = false; sessao.pararCamera("Réplica encerrada ao sair da tela Visão do robô."); }
    r.modelos = null;
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Cada olho exibe imediatamente o JPEG novo. Quando a IA está ocupada, passa direto para a próxima imagem.
  useEffect(() => {
    let vivo = true, raf = 0, analisandoGlobal = false;
    const pedidos = new Set<AbortController>();
    const esperar = (ms: number) => new Promise((ok) => setTimeout(ok, ms));
    const tela = () => document.createElement("canvas");
    const quadros = {} as Record<Lado, QuadroOlho>;
    for (const l of lados) quadros[l] = { trabalho: tela(), atual: tela(), analisando: false, realce: false, assin: "", tNovo: 0, intervalo: 250,
      tDet: 0, novos: [], itens: [], esq: null, esqAntes: null, semImagem: true, ms: 0, pintado: 0 };

    const processar = async (lado: Lado, q: QuadroOlho, dados: ArrayBuffer) => {
      const bmp = await createImageBitmap(new Blob([dados], { type: "image/jpeg" }));
      if (!vivo) { bmp.close(); return; }
      const w = q.trabalho, rot = ref.current.cameras?.[lado]?.rotacao === 180;
      if (w.width !== bmp.width || w.height !== bmp.height) { w.width = bmp.width; w.height = bmp.height; }
      const g = w.getContext("2d")!;
      g.save(); if (rot) { g.translate(w.width, w.height); g.rotate(Math.PI); } g.drawImage(bmp, 0, 0); g.restore(); bmp.close();
      // Só copia quando o realce está ativo. A IA sempre usa a imagem original.
      if (ref.current.realcar) {
        const pr = q.atual;
        if (pr.width !== w.width || pr.height !== w.height) { pr.width = w.width; pr.height = w.height; }
        const gp = pr.getContext("2d")!;
        gp.filter = REALCE; gp.drawImage(w, 0, 0); gp.filter = "none";
      }
      q.realce = ref.current.realcar;
      const ts = performance.now();
      q.tNovo = ts;
      q.novos.push(ts);
      while (q.novos.length && ts - q.novos[0] > 2000) q.novos.shift();
      if (q.analisando || analisandoGlobal) return;
      q.analisando = true; analisandoGlobal = true;
      void analisar(lado, q, ts, w.width, w.height).catch(() => {
        q.esq = q.esqAntes = null;
        q.itens = [];
      }).finally(() => { q.analisando = false; analisandoGlobal = false; });
    };

    const analisar = async (lado: Lado, q: QuadroOlho, ts: number, largura: number, altura: number) => {
      let ms = 0;
      const r = ref.current;
      const rep = r.rep;
      const replicaAqui = lado === (modo === "ambos" ? "esquerda" : modo) && rep.mostrar && !!rep.modelos;
      // Uma única análise no Worker por quadro novo: detector e réplica juntos, a imagem vai sem cópia.
      const nomes = [...(r.identificar && r.det ? ["objetos"] : []), ...(replicaAqui ? ["pose", "maos", "rosto"] : [])];
      let res: Record<string, any> = {}, erros: Record<string, string> = {};
      const engine = motor.current;
      if (nomes.length && engine) {
        try {
          const escala = Math.min(1, 480 / Math.max(largura, altura));
          largura = Math.max(1, Math.round(largura * escala)); altura = Math.max(1, Math.round(altura * escala));
          const bmp = await createImageBitmap(q.trabalho, { resizeWidth: largura, resizeHeight: altura, resizeQuality: "low" });
          if (!vivo || engine !== motor.current) { bmp.close(); return; }
          const a = await engine.analisar(bmp, ts, nomes);
          res = a.res; erros = a.erros; ms = a.ms;
        } catch { erros = Object.fromEntries(nomes.map((n) => [n, "motor indisponível"])); }
      }
      if (!vivo || q.semImagem || performance.now() - ts > Math.min(700, PERDA_REPLICA_MS)) return;
      let deteccoes: { classe: string; conf: number; caixa: { x: number; y: number; w: number; h: number } }[] = [];
      if (res.objetos) deteccoes = (res.objetos.detections || []).flatMap((d: any) => {
        const cat = d.categories?.[0], b = d.boundingBox;
        if (!cat || !b || cat.score < r.limiar) return [];
        return [{ classe: cat.categoryName, conf: cat.score, caixa: { x: b.originX / largura, y: b.originY / altura, w: b.width / largura, h: b.height / altura } }];
      });
      if (erros.objetos && r.det) {
        // Falha interna do detector: recria (na CPU se repetir); a imagem continua.
        r.det = null;
        const agora = performance.now(); r.falhas = [...r.falhas.filter((x) => agora - x < 30000), agora];
        if (r.falhas.length >= 2) r.cpu = true;
        setDetector({ estado: r.falhas.length >= 4 ? "erro" : "carregando", erro: "Falha no detector; " + (r.falhas.length >= 4 ? "desligado." : "reiniciando…") });
        if (r.falhas.length < 4) obterMotor().criar("objetos", "objetos", MODELOS.objetos, OPCOES_OBJETOS, r.cpu)
          .then((delegado) => { r.det = true; setDetector({ estado: "pronto", delegado }); })
          .catch(() => setDetector({ estado: "erro", erro: "Detector não pôde ser reiniciado." }));
      }
      const tDet = performance.now();
      const itens = r.identificar ? r.rastreadores[lado].atualizar(deteccoes, tDet) : (r.rastreadores[lado].limpar(), []);
      // Réplica (mesmo pipeline da webcam) e olhar: só no olho escolhido.
      let esqueleto: Esqueleto | null = null;
      const noOlhoEscolhido = lado === (modo === "ambos" ? "esquerda" : modo);
      const deltas: Record<string, number> = {};
      let leitura: ReturnType<typeof lerPessoa> = null;
      if (replicaAqui && (erros.pose || erros.maos || erros.rosto)) {
        // Falha interna de um modelo: recria os três na CPU; a réplica segura enquanto isso.
        rep.modelos = null; setModelosRep("carregando");
        criarReplica(comPescocoRef.current, true).then(() => { rep.modelos = true; setModelosRep("pronto"); }).catch(() => setModelosRep("erro"));
      } else if (replicaAqui && res.pose) {
        const aspecto = largura / altura;
        // Pessoa mais próxima (a mesma do quadro anterior); membros do robô e zonas marcadas ignorados;
        // na câmera do robô a posição do rosto no quadro não entra no pescoço (seria realimentação).
        leitura = lerPessoa(res.pose, res.maos, res.rosto, aspecto, rep.centro, { zonas: ref.current.zonas[lado], pesoPosicao: 0 });
        rep.centro = leitura?.centro ?? (rep.ativa ? rep.centro : null);
        rep.ignorados = leitura?.ignorados ?? "";
        if (leitura) {
          const vals = rep.sinais.filtrar(leitura.valores, ts);
          if (rep.ativa && rep.copiar) Object.assign(deltas, rep.sinais.deltas(vals, rep.eixos, rep.espelhar));
          esqueleto = { pose: leitura.pose, maos: leitura.maos };
        }
      }
      // Olhar: o rosto da pessoa marcada (parte de cima da caixa) vai para o centro da imagem do olho.
      if (noOlhoEscolhido && rep.ativa && rep.seguir) {
        const pessoa = itens.find((it) => it.id === rep.alvo && it.classe === "person" && it.visto >= tDet);
        if (pessoa) rep.alvoVisto = ts;
        const d = rep.seguidor.passo(pessoa ? { x: pessoa.caixa.x + pessoa.caixa.w / 2, y: pessoa.caixa.y + pessoa.caixa.h * 0.18 } : null,
          { pescoco: rep.olharPescoco, inverterH: rep.inverterH, inverterV: rep.inverterV });
        if (d) for (const [id, x] of Object.entries(d)) if (rep.eixosOlhar.has(id)) deltas[id] = x;
      }
      // Quadro novo sempre informa a sessão (prova que a câmera do robô está viva); sem pessoa = segura.
      if (noOlhoEscolhido && rep.ativa) sessao.quadroCamera(deltas);
      if (noOlhoEscolhido && ts - rep.ultimaInfo > 250) {
        rep.ultimaInfo = ts;
        setInfoRep({ pessoas: leitura?.pessoas ?? (res.pose?.landmarks?.length || 0), seguindo: !!leitura, eixos: rep.eixos.size + rep.eixosOlhar.size,
          acompanhados: Object.keys(deltas).length, ignorados: rep.ignorados });
      }
      q.intervalo = q.tDet ? Math.min(800, tDet - q.tDet) : 250;
      q.esqAntes = q.esq; q.esq = esqueleto; q.itens = [...itens]; q.tDet = tDet; q.ms = ms;
      if (itens.length) setHistorico((h) => {
        const n = { ...h };
        for (const it of itens) if (it.visto >= tDet) n[it.classe] = { nome: it.nome, visto: Date.now(), conf: Math.max(it.conf, h[it.classe]?.conf ?? 0) };
        return n;
      });
    };

    const buscar = async (lado: Lado) => {
      const q = quadros[lado];
      let informado = 0;
      while (vivo) {
        const inicio = performance.now();
        if (document.hidden) { await esperar(500); continue; }
        let falhou = false;
        try {
          const ctrl = new AbortController(), prazo = setTimeout(() => ctrl.abort(), PRAZO_MS);
          pedidos.add(ctrl);
          let dados: ArrayBuffer;
          try {
            const resp = await fetch(`${origemServidor()}/monitor/camera/${lado}`, { cache: "no-store", signal: ctrl.signal });
            if (!resp.ok) throw new Error("sem imagem");
            dados = await resp.arrayBuffer();
          } finally { clearTimeout(prazo); pedidos.delete(ctrl); }
          if (!vivo) return;
          const a = assinatura(new Uint8Array(dados));
          q.semImagem = false;
          if (a !== q.assin) { await processar(lado, q, dados); q.assin = a; }
        } catch {
          falhou = true; q.semImagem = true; q.novos.length = 0; q.esq = q.esqAntes = null;
        }
        if (!vivo) return;
        const agora = performance.now();
        if (agora - informado > 250 || falhou) {
          informado = agora;
          const idade = agora - q.tNovo;
          setOlhos((o) => ({ ...o, [lado]: q.semImagem ? { ...VAZIO } : { qps: Math.round(q.novos.filter((t) => agora - t <= 2000).length / 2),
            semImagem: false, parada: q.tNovo && idade > PARADA_MS ? Math.round(idade / 1000) : 0, resolucao: `${q.trabalho.width}×${q.trabalho.height}`, itens: q.itens, ms: Math.round(q.ms) } }));
        }
        await esperar(falhou ? 1000 : Math.max(0, INTERVALO_MS - (performance.now() - inicio)));
      }
    };

    const pintar = () => {
      const agora = performance.now();
      for (const lado of lados) {
        const q = quadros[lado], c = telas[lado].current;
        if (!c) continue;
        const tem = !q.semImagem && q.tNovo > 0;
        const fade = Math.max(60, Math.min(220, q.intervalo * 0.6));
        const m = tem && q.esq ? Math.min(1, (agora - q.tDet) / fade) : 1;
        // Fora da transição, repinta só ~10 vezes por segundo (textos do HUD).
        if (q.pintado >= q.tNovo && m >= 1 && agora - q.pintado < 100) continue;
        q.pintado = agora;
        const idade = agora - q.tNovo, parada = tem && idade > PARADA_MS ? idade / 1000 : null;
        const esq = q.esq ? { pose: interpolarPontos(q.esqAntes?.pose, q.esq.pose, m), maos: q.esq.maos.map((h, i) => interpolarPontos(q.esqAntes?.maos[i], h, m)) } : null;
        desenharHud(c, tem ? (q.realce ? q.atual : q.trabalho) : null, { lado, itens: tem ? q.itens : [], agora, qps: Math.round(q.novos.filter((t) => agora - t <= 2000).length / 2),
          semImagem: !tem, parada, ultimoQuadro: q.tDet, tracking: ref.current.tracking,
          principal: modo !== "ambos", esqueleto: esq, replicando: ref.current.rep.ativa && !!esq && !parada,
          zonas: ref.current.zonas[lado], rascunho: marcandoRef.current === lado ? marca.current.rascunho : null, alvo: ref.current.rep.alvo,
          aviso: ref.current.rep.ignorados && esq ? `ROBÔ NA IMAGEM · IGNORANDO ${ref.current.rep.ignorados.toUpperCase()}` : undefined });
      }
      raf = requestAnimationFrame(pintar);
    };
    raf = requestAnimationFrame(pintar);
    lados.forEach((l) => void buscar(l));
    return () => { vivo = false; cancelAnimationFrame(raf); pedidos.forEach((p) => p.abort()); };
  }, [modo]); // eslint-disable-line react-hooks/exhaustive-deps

  // Marcação da zona do robô direto na imagem do olho (coordenadas da imagem, já girada).
  const pontoNoOlho = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const a = areaDaImagem.get(e.currentTarget);
    if (!a || !a.dw || !a.dh) return null;
    const r = e.currentTarget.getBoundingClientRect();
    return { x: ((e.clientX - r.left) * a.dpr - a.dx) / a.dw, y: ((e.clientY - r.top) * a.dpr - a.dy) / a.dh };
  };
  /** Clique numa pessoa da imagem: ela vira o alvo do olhar (clique de novo nela para desmarcar). */
  const marcarPessoa = (l: Lado, e: React.PointerEvent<HTMLCanvasElement>) => {
    const p = pontoNoOlho(e); if (!p) return;
    const pessoa = [...ref.current.rastreadores[l].itens].reverse().find((it) => it.classe === "person"
      && p.x >= it.caixa.x && p.x <= it.caixa.x + it.caixa.w && p.y >= it.caixa.y && p.y <= it.caixa.y + it.caixa.h);
    setAlvo((atual) => (pessoa ? (pessoa.id === atual ? null : pessoa.id) : atual));
  };
  const zonaInicio = (l: Lado, e: React.PointerEvent<HTMLCanvasElement>) => {
    if (marcando !== l) { marcarPessoa(l, e); return; }
    const p = pontoNoOlho(e); if (!p) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    marca.current.inicio = p; marca.current.rascunho = zonaEntre(p, p);
  };
  const zonaMove = (l: Lado, e: React.PointerEvent<HTMLCanvasElement>) => {
    if (marcando !== l || !marca.current.inicio) return;
    const p = pontoNoOlho(e); if (p) marca.current.rascunho = zonaEntre(marca.current.inicio, p);
  };
  const zonaFim = (l: Lado) => {
    const z = marca.current.rascunho;
    marca.current.inicio = null; marca.current.rascunho = null;
    if (marcando !== l || !z) return;
    setMarcando(null);
    if (z.w < 0.04 || z.h < 0.04) return;
    setZonas((atual) => { const n = { ...atual, [l]: [...atual[l], z] }; salvarZonas("visao-" + l, n[l]); return n; });
  };
  const limparZonas = (l: Lado) => setZonas((atual) => { salvarZonas("visao-" + l, []); return { ...atual, [l]: [] }; });

  // Lista do que está sendo visto agora (todos os olhos visíveis).
  const agora = performance.now();
  const contagem = new Map<string, { nome: string; n: number; conf: number; lados: Set<Lado> }>();
  for (const l of lados) for (const it of olhos[l].itens) {
    if (agora - it.visto > 1000) continue;
    const c = contagem.get(it.classe) || { nome: it.nome, n: 0, conf: 0, lados: new Set<Lado>() };
    c.n++; c.conf = Math.max(c.conf, it.conf); c.lados.add(l); contagem.set(it.classe, c);
  }
  const vendo = [...contagem.entries()].sort((a, b) => (a[0] === "person" ? -1 : b[0] === "person" ? 1 : b[1].n - a[1].n));
  const pessoas = contagem.get("person")?.n ?? 0;
  const recentes = Object.entries(historico).filter(([c]) => !contagem.has(c)).sort((a, b) => b[1].visto - a[1].visto).slice(0, 12);
  const nivelDetector: Nivel = !identificar ? "sem_dado" : detector.estado === "pronto" ? "ok" : detector.estado === "erro" ? "critico" : "atencao";
  const hora = (t: number) => new Date(t).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });

  return (
    <Pagina titulo="Visão do robô" icone="olho" descricao="O que os olhos-câmera do robô estão vendo, em primeira pessoa, com identificação de pessoas e objetos. Só leitura."
      acoes={<div className="segmentado" role="group" aria-label="Câmera">
        {(["esquerda", "direita", "ambos"] as Modo[]).map((m) => <button key={m} aria-pressed={modo === m} onClick={() => setModo(m)}>{m === "ambos" ? "Os dois olhos" : NOME_LADO[m]}</button>)}
      </div>}>
      <div className="grade visao">
        <section className={"visao-olhos" + (modo === "ambos" ? " dois" : "")}>
          {lados.map((l) => (
            <figure key={l} className="olho-camera">
              <canvas ref={telas[l]} role="img" className={marcando === l ? "marcando" : undefined}
                onPointerDown={(e) => zonaInicio(l, e)} onPointerMove={(e) => zonaMove(l, e)} onPointerUp={() => zonaFim(l)} onPointerCancel={() => zonaFim(l)}
                aria-label={`${NOME_LADO[l]}: ${olhos[l].semImagem ? "sem imagem" : olhos[l].itens.map((i) => i.nome).join(", ") || "nada identificado"}`} />
              <figcaption className="pequeno muted">
                {NOME_LADO[l]} · {olhos[l].semImagem ? "sem imagem recente" : olhos[l].parada ? `imagem parada há ${olhos[l].parada} s` : `${olhos[l].resolucao} · ${olhos[l].qps} qps${identificar && detector.estado === "pronto" ? ` · detector ${olhos[l].ms} ms` : ""}`}
                {cameras?.[l]?.rotacao === 180 ? " · imagem girada 180°" : ""}
              </figcaption>
            </figure>
          ))}
        </section>

        <aside className="grade" style={{ alignContent: "start" }}>
          <section className="cartao grade" style={{ gap: 10 }}>
            <h2 style={{ margin: 0 }}>Imagem</h2>
            <Interruptor marcado={realcar} aoMudar={setRealcar}
              descricao="Contraste, cor e nitidez leves só na tela; a identificação e a réplica usam a imagem original.">
              Realçar imagem</Interruptor>
            <p className="pequeno muted" style={{ margin: 0 }}>A câmera do olho manda {olhos[ladoReplica].semImagem ? "—" : `~${olhos[ladoReplica].qps}`} quadros por segundo; a tela mostra cada quadro assim que ele chega. Imagem repetida pelo servidor aparece como “parada”.</p>
          </section>
          <section className="cartao grade" style={{ gap: 10 }}>
            <div className="linha entre"><h2 style={{ margin: 0 }}>Identificação</h2>
              <SeloNivel nivel={nivelDetector} texto={!identificar ? "Desligada" : detector.estado === "pronto" ? `Ativa · ${detector.delegado}` : detector.estado === "carregando" ? "Carregando…" : "Indisponível"} /></div>
            <Interruptor marcado={identificar} aoMudar={setIdentificar}
              descricao="Detector local de 80 tipos (pessoas, cadeira, garrafa, celular, mochila…). Roda neste aparelho, sem pesar no servidor do robô.">
              Identificar pessoas e objetos</Interruptor>
            <label className="campo">Confiança mínima: {Math.round(limiar * 100)}%
              <Deslizante min={0.3} max={0.9} step={0.05} value={limiar} onChange={(e) => setLimiar(Number(e.target.value))} /></label>
            {detector.estado === "erro" && <p className="aviso erro pequeno"><Icone nome="alerta" tamanho={16} />{/404|not found/i.test(detector.erro || "")
              ? "Modelo do detector não encontrado no servidor do robô." : "Detector indisponível: " + (detector.erro || "erro desconhecido")}</p>}
          </section>

          <section className="cartao grade" style={{ gap: 10 }}>
            <div className="linha entre"><h2 style={{ margin: 0 }}>O que o robô está vendo</h2>
              <SeloNivel nivel={pessoas ? "ok" : "sem_dado"} texto={pessoas === 1 ? "1 pessoa" : `${pessoas} pessoas`} /></div>
            {!vendo.length ? <p className="vazio">{identificar ? "Nada identificado agora." : "Ligue a identificação para listar pessoas e objetos."}</p> : (
              <ul className="lista visao-lista">
                {vendo.map(([c, v]) => (
                  <li key={c}><i style={{ background: corDaClasse(c) }} aria-hidden="true" />
                    <strong>{v.nome}</strong>{v.n > 1 && <span className="contador">×{v.n}</span>}
                    <span className="muted pequeno">{Math.round(v.conf * 100)}%{modo === "ambos" ? " · " + [...v.lados].map((x) => (x === "esquerda" ? "esq." : "dir.")).join(" e ") : ""}</span></li>
                ))}
              </ul>
            )}
            {recentes.length > 0 && <>
              <h3 style={{ margin: "6px 0 0" }}>Visto há pouco</h3>
              <ul className="lista visao-lista pequeno">
                {recentes.map(([c, v]) => <li key={c}><i style={{ background: corDaClasse(c), opacity: .5 }} aria-hidden="true" />{v.nome}<span className="muted">{hora(v.visto)}</span></li>)}
              </ul>
            </>}
          </section>

          <section className={"cartao grade" + (replicando ? " destaque" : "")} style={{ gap: 10 }}>
            <div className="linha entre"><h2 style={{ margin: 0 }}>Réplica e olhar</h2>
              <SeloNivel nivel={replicando ? (infoRep.seguindo ? "ok" : "atencao") : "sem_dado"}
                texto={replicando ? (infoRep.seguindo ? `Copiando · ${infoRep.acompanhados}/${infoRep.eixos} eixos` : "Sem pessoa: segurando") : "Parada"} /></div>
            <p className="pequeno muted" style={{ margin: 0 }}>O robô copia a pose da pessoa que está vendo ({NOME_LADO[ladoReplica].toLowerCase()}), igual à webcam: braços, mãos e cabeça, menos o tronco. E pode seguir com o olhar a pessoa que você marcar na imagem.</p>
            <Interruptor marcado={copiar} aoMudar={setCopiar} desabilitado={replicando}
              descricao="Pessoa mais próxima; as outras são ignoradas. Cabeça pelo rosto (pescoço, olhos, pálpebras, boca, sobrancelhas).">Copiar a pose da pessoa</Interruptor>
            <Interruptor marcado={seguir} aoMudar={setSeguir} desabilitado={replicando}
              descricao={alvo === null ? "Clique numa pessoa na imagem do olho para marcá-la (precisa da identificação ligada)." : "Pessoa marcada. Clique nela de novo para desmarcar, ou em outra para trocar."}>
              Seguir com o olhar a pessoa marcada</Interruptor>
            {seguir && (
              <div className="linha" style={{ paddingLeft: 52 }}>
                <label className="check pequeno"><input type="checkbox" checked={olharPescoco} disabled={replicando} onChange={(e) => setOlharPescoco(e.target.checked)} />Virar o pescoço também</label>
                <label className="check pequeno"><input type="checkbox" checked={inverterOlharH} onChange={(e) => setInverterOlharH(e.target.checked)} />Inverter horizontal</label>
                <label className="check pequeno"><input type="checkbox" checked={inverterOlharV} onChange={(e) => setInverterOlharV(e.target.checked)} />Inverter vertical</label>
              </div>
            )}
            <Interruptor marcado={mostrarRep} aoMudar={setMostrarRep} desabilitado={replicando}
              descricao={modelosRep === "carregando" ? "Carregando modelos de corpo, mãos e rosto…" : modelosRep === "erro" ? "Modelos indisponíveis." : `${infoRep.pessoas} pessoa(s) na imagem. Só mostra; não move o robô.`}>
              Mostrar esqueleto da pessoa</Interruptor>
            <div className="zona-robo grade" style={{ gap: 8 }}>
              <div className="linha entre">
                <strong className="pequeno">Membros do robô na imagem</strong>
                <SeloNivel nivel={infoRep.ignorados ? "atencao" : "ok"} texto={infoRep.ignorados ? "Ignorando: " + infoRep.ignorados : "Nenhum lido como pessoa"} />
              </div>
              <p className="pequeno muted" style={{ margin: 0 }}>Braço ou mão colados na câmera (muito maiores que a pessoa) são reconhecidos como do robô e ignorados sozinhos. Marque também onde os braços do robô aparecem neste olho: o que cair ali nunca vira movimento.</p>
              <div className="linha">
                <button className={marcando === ladoReplica ? "primario" : ""} aria-pressed={marcando === ladoReplica}
                  onClick={() => setMarcando((m) => (m === ladoReplica ? null : ladoReplica))}>
                  <Icone nome="alvo" />{marcando === ladoReplica ? "Arraste na imagem do olho…" : "Marcar zona do robô"}</button>
                {zonas[ladoReplica].length > 0 && <button className="fantasma-botao" onClick={() => limparZonas(ladoReplica)}>Limpar zonas ({zonas[ladoReplica].length})</button>}
              </div>
            </div>
            <Interruptor marcado={espelhar} aoMudar={setEspelhar} desabilitado={replicando}
              descricao="Como um espelho: a pessoa levanta a mão direita, o robô levanta a mão do mesmo lado que ela vê. Desligado: o robô usa o mesmo lado do corpo da pessoa.">
              Espelhar</Interruptor>
            <Interruptor marcado={comPescoco} aoMudar={setComPescoco} desabilitado={replicando}
              descricao="Mexer pescoço e olhos move a própria câmera do robô e disputa com o rastreamento da cabeça do servidor. Use só com supervisão.">
              Incluir pescoço e olhos</Interruptor>
            <label className="campo">Velocidade: {velRep} °/s
              <Deslizante min={Math.max(1, sessao.velocidadeMinima())} max={60} value={velRep} onChange={(e) => { const v = Number(e.target.value); setVelRep(v); sessao.velocidadeCamera(v); }} /></label>
            <label className="check pequeno"><input type="checkbox" checked={conferidoRep} disabled={replicando} onChange={(e) => setConferidoRep(e.target.checked)} />
              Conferi o espaço em volta do robô e o corte de energia</label>
            {!sessao.emGrupo && !replicando && <p className="aviso info pequeno"><Icone nome="info" tamanho={16} />Libere os membros no Início para a réplica mover o robô.</p>}
            <div className="linha">
              <button className="primario" disabled={replicando || (copiar && (!mostrarRep || modelosRep !== "pronto")) || (!copiar && !seguir) || !conferidoRep || !sessao.emGrupo} onClick={iniciarReplica}>
                <Icone nome="play" />Iniciar</button>
              <button className="parar" disabled={!replicando} onClick={pausarReplica}><Icone nome="pausar" />Pausar</button>
            </div>
            <p className="pequeno muted" style={{ margin: 0 }}>Pose absoluta: braço da pessoa abaixado = braço do robô no repouso. Começa devagar (rampa); sem imagem nova do olho por 1,2 s, tudo pausa. A rotação do ombro e a do tronco ficam fora da réplica. Os sentidos de cada eixo seguem os da webcam e ainda precisam de conferência física.</p>
          </section>

          <section className="cartao grade" style={{ gap: 8 }}>
            <h2 style={{ margin: 0 }}>Rastreamento do robô</h2>
            {tracking ? (
              <ul className="lista pequeno">
                <li><span className="muted">Pessoa para seguir:</span> {tracking.pessoa_detectada ? "detectada" : "nenhuma"}</li>
                <li><span className="muted">Comando da cabeça:</span> {tracking.comando_cabeca || "manter"}</li>
                {Number.isFinite(tracking.erro_x) && <li><span className="muted">Desvio horizontal:</span> {Math.round(tracking.erro_x as number)} px</li>}
              </ul>
            ) : <p className="pequeno muted" style={{ margin: 0 }}>Sem informação de rastreamento do servidor.</p>}
            <p className="pequeno muted" style={{ margin: 0 }}>A identificação desta tela é só para ver; o rastreamento da cabeça continua com o YOLO do servidor.</p>
          </section>
        </aside>
      </div>
      {/* Nitidez leve usada pelo realce (filtro do canvas). */}
      <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
        <filter id="visao-nitidez"><feConvolveMatrix order="3" kernelMatrix="0 -0.35 0 -0.35 2.4 -0.35 0 -0.35 0" preserveAlpha="true" /></filter>
      </svg>
      {dialogo}
    </Pagina>
  );
}

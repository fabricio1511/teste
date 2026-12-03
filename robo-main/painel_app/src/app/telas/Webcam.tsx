/**
 * Controle por webcam: o mesmo pipeline da réplica pela câmera dos olhos do robô (replica.ts).
 *
 *  - Pose absoluta, sem calibrar: braço da pessoa abaixado = braço do robô no repouso; a pessoa mais
 *    próxima controla; zona do robô e membros do robô na imagem nunca viram controle.
 *  - Todos os movimentos menos o tronco (e a rotação do ombro): braços, mãos, dedos, elevações e a
 *    cabeça pelo rosto, no método do projeto de referência (cabecaGeometria.ts).
 *  - A IA roda num Web Worker (motorVisao.ts): a linha principal fica livre para o contato com as
 *    placas e para o desenho; sem picos de ping. Um quadro novo por vez (o mais recente), em 640 px.
 *  - Os rastros são desenhados a 60 qps, interpolados entre os resultados da IA.
 *  - A tela (React) atualiza no máximo 10 vezes por segundo: o rastreamento não disputa com ela.
 * Segurança inalterada: sem leitura por 400 ms, o gerenciador pausa; na retomada automática
 * a tela continua mandando quadros para provar que a câmera segue viva.
 */
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { Deslizante, graus, Interruptor, Medidor, nomeJunta, Pagina, SeloNivel, useConfirmacao } from "../componentes";
import { useAcao, useDados, useSessao } from "../contexto";
import { Icone } from "../icones";
import { membroDe } from "../sessao";
import { AnimadorCena, corDoEixo, desenharCamera } from "../desenhoCamera";
import { excluirZonas, lerZonas, salvarZonas, zonaEntre, type Zona } from "../operador";
import { MODELOS, MotorVisao, type ClasseTarefa } from "../motorVisao";
import { EIXOS_VIDA, ModoVida } from "../modoVida";
import { ancorasReplica, anguloPrevisto, FORA_DA_REPLICA, lerPessoa, saltosReplica, SinaisReplica, type Centro } from "../replica";
import type { Nivel } from "../telemetria";
import { acentuar, NOME_MEMBRO } from "../../shared/tipos";

type Limite = { name: string; min: number; max: number; rest: number };
interface Perfil { revision: number; axes: Record<string, Limite>; blocked: Record<string, { name: string; reason: string }> }
type Modelo = "pose" | "hands" | "face";
const VAZIO = { pose: { landmarks: [], worldLandmarks: [] }, hands: { landmarks: [], worldLandmarks: [], handedness: [] }, face: { faceLandmarks: [] } };
const DE_MAO = /^braco_[ed]\.(polegar|indicador|medio|anelar|mindinho|punho)$/;
const NOME_MODELO: Record<Modelo, string> = { pose: "corpo", hands: "mãos", face: "rosto" };

/** Modelos que os eixos escolhidos precisam. A mão depende do corpo para saber o lado. */
function modelosPara(eixos: string[]): Set<Modelo> {
  const m = new Set<Modelo>(["pose"]);
  for (const id of eixos) {
    if (id.startsWith("cabeca.")) m.add("face");
    else if (DE_MAO.test(id)) m.add("hands");
  }
  return m;
}

interface Medidas { fps: number; ms: number; acompanhados: number; total: number; delegado: string; modelos: string }

export function Webcam() {
  const sessao = useSessao();
  const executar = useAcao();
  const { porId } = useDados();
  const [pedir, dialogo] = useConfirmacao();
  const video = useRef<HTMLVideoElement>(null), tela = useRef<HTMLCanvasElement>(null);
  const [perfil, setPerfil] = useState<Perfil | null>(null);
  const [status, setStatus] = useState("Câmera desligada.");
  const [ligada, setLigada] = useState(false);
  const [modoVida, setModoVida] = useState(false);
  const vida = useRef<ModoVida | null>(null);
  const [abrindo, setAbrindo] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [eixo, setEixo] = useState("");
  const [invertidos, setInvertidos] = useState<Set<string>>(new Set());
  const [velocidade, setVelocidade] = useState(10);
  const [espelhar, setEspelhar] = useState(true);
  const [conferido, setConferido] = useState(false);
  const [deltasTela, setDeltasTela] = useState<Record<string, number>>({});
  const [medidas, setMedidas] = useState<Medidas>({ fps: 0, ms: 0, acompanhados: 0, total: 0, delegado: "", modelos: "" });
  /** Zonas onde o robô aparece nesta câmera: tudo dentro delas é ignorado (o robô nunca se controla). */
  const [zonas, setZonas] = useState<Zona[]>(() => lerZonas("webcam"));
  const [marcando, setMarcando] = useState(false);
  const [proporcao, setProporcao] = useState(4 / 3);
  const desenho = useRef({ zonas, rascunho: null as Zona | null, inicio: null as { x: number; y: number } | null, raf: 0, animador: new AnimadorCena() });
  desenho.current.zonas = zonas;
  /** Limites com a âncora da réplica (repouso real do robô), para o controle e para a prévia dos ângulos. */
  const limites = perfil ? ancorasReplica(perfil.axes, sessao.catalogo?.joints || {}) : {};
  /** Valores atuais para o laço de quadros (as funções do laço são as do momento em que ligou). */
  const atual = useRef({ perfil, eixo, invertidos, espelhar, limites });
  atual.current = { perfil, eixo, invertidos, espelhar, limites };
  const captura = useRef({ epoca: 0, abrindo: false });
  const estado = useRef<{
    det: Partial<Record<Modelo, any>>; delegado: string; gpuUsada: boolean; reiniciouCpu: boolean; usar: Set<Modelo>; stream: MediaStream | null; anim: number; rvfc: number;
    vt: number; deltas: Record<string, number>; sinais: SinaisReplica; centro: Centro | null; controle: Set<string> | null;
    quadros: number[]; custo: number; larguraIA: number; ultimaResolucao: number; ultimaTela: number; processando: boolean; status: string; medidas: Medidas;
    /** Falhas por modelo (últimos 30 s), modelos forçados à CPU, recriações em curso e desativados. */
    falhas: Partial<Record<Modelo, number[]>>; cpu: Set<Modelo>; recriando: Set<Modelo>; desativados: Set<Modelo>; avisoModelo: string;
  }>({ det: {}, delegado: "", gpuUsada: false, reiniciouCpu: false, usar: new Set(), stream: null, anim: 0, rvfc: 0, vt: -1, deltas: {}, sinais: new SinaisReplica(), centro: null, controle: null,
    quadros: [], custo: 0, larguraIA: 480, ultimaResolucao: 0, ultimaTela: 0, processando: false, status: "", medidas: { fps: 0, ms: 0, acompanhados: 0, total: 0, delegado: "", modelos: "" },
    falhas: {}, cpu: new Set(), recriando: new Set(), desativados: new Set(), avisoModelo: "" });

  const carregarPerfil = async () => {
    const bruto = await api<Perfil>("/camera-control/limits");
    // O servidor guarda os nomes sem acento; só a exibição é corrigida. O tronco fica fora da réplica.
    const p: Perfil = { ...bruto, axes: Object.fromEntries(Object.entries(bruto.axes).filter(([k]) => !FORA_DA_REPLICA.test(k)).map(([k, a]) => [k, { ...a, name: acentuar(a.name) }])),
      blocked: Object.fromEntries(Object.entries(bruto.blocked || {}).map(([k, b]) => [k, { ...b, name: acentuar(b.name) }])) };
    setPerfil(p); setEixo((e) => e || Object.keys(p.axes)[0] || ""); return p; };
  useEffect(() => { carregarPerfil().catch((e) => setStatus(e.message)); return () => desligar("Câmera desligada ao sair da tela."); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // Sessão pausada (sem retomada pendente): o controle acaba; a prévia continua.
  useEffect(() => {
    if (!sessao.cameraEmUso && estado.current.controle) { estado.current.controle = null; setConferido(false); }
  });

  /** Eixos que serão usados: os do perfil cujo membro está liberado (ou todos, só para a prévia). */
  const eixosDesejados = (p: Perfil | null) => {
    const todos = Object.keys(p?.axes || {});
    const vivos = todos.filter((id) => sessao.ativos.has(membroDe(id)));
    return vivos.length ? vivos : todos;
  };

  /** IA no Worker: a linha principal fica livre para o contato com as placas e para o desenho. */
  const motor = useRef<MotorVisao | null>(null);
  const obterMotor = () => (motor.current ??= new MotorVisao());
  useEffect(() => () => { motor.current?.encerrar(); motor.current = null; }, []);
  const TAREFA: Record<Modelo, { classe: ClasseTarefa; arquivo: string }> = {
    pose: { classe: "pose", arquivo: MODELOS.pose }, hands: { classe: "maos", arquivo: MODELOS.maos }, face: { classe: "rosto", arquivo: MODELOS.rosto },
  };
  function opcoesDe(m: Modelo): Record<string, unknown> {
    if (m === "pose") return { numPoses: 2, minPoseDetectionConfidence: .6, minPosePresenceConfidence: .6, minTrackingConfidence: .6 };
    if (m === "hands") return { numHands: 2, minHandDetectionConfidence: .6, minHandPresenceConfidence: .6, minTrackingConfidence: .6 };
    // Cabeça pelos pontos do rosto (método da referência): sem blendshapes nem matriz, mais leve.
    return { numFaces: 2, minFaceDetectionConfidence: .6, minFacePresenceConfidence: .6, minTrackingConfidence: .6 };
  }
  /** GPU quando o navegador permitir (e o modelo não tiver falhado nela); senão CPU, mesmo resultado. */
  async function abrirModelo(m: Modelo) {
    const s = estado.current;
    const engine = obterMotor();
    const d = await engine.criar(m, TAREFA[m].classe, TAREFA[m].arquivo, opcoesDe(m), s.delegado === "CPU" || s.cpu.has(m));
    if (motor.current !== engine) return false;
    if (d === "GPU") s.gpuUsada = true;
    if (!s.delegado || d === "CPU") s.delegado = d;
    return true;
  }

  async function garantirModelos(usar: Set<Modelo>, epoca: number) {
    const s = estado.current;
    const faltam = [...usar].filter((m) => !s.det[m] && !s.desativados.has(m) && !s.recriando.has(m));
    if (!faltam.length) { s.usar = usar; return; }
    setCarregando(true);
    setStatus("Carregando modelos locais: " + faltam.map((m) => NOME_MODELO[m]).join(", ") + "…");
    try {
      for (const m of faltam) {
        const aberto = await abrirModelo(m);
        if (epoca !== captura.current.epoca) return;
        s.det[m] = aberto;
      }
      s.usar = usar;
    } finally { if (epoca === captura.current.epoca) setCarregando(false); }
  }

  /**
   * Falha dentro de um modelo do MediaPipe: só aquele modelo sai deste quadro e é recriado em segundo
   * plano; os eixos dele seguram a posição e o resto continua. Repetiu em 30 s: recria na CPU. 5 falhas: desativa.
   */
  function tratarFalha(m: Modelo, erro: any) {
    const s = estado.current, agora = performance.now();
    delete s.det[m];
    void motor.current?.fechar(m);
    const f = (s.falhas[m] = [...(s.falhas[m] || []).filter((t) => agora - t < 30000), agora]);
    console.warn("Robertron: falha no modelo", m, erro?.message?.slice?.(0, 200));
    if (f.length >= 5) { s.desativados.add(m); s.avisoModelo = `${NOME_MODELO[m]} desativado após falhas repetidas; os eixos dele seguram a posição. Desligue e ligue a câmera para tentar de novo.`; return; }
    if (f.length >= 2) s.cpu.add(m);
    s.avisoModelo = `${NOME_MODELO[m]}: falha momentânea no reconhecimento; reiniciando o modelo${s.cpu.has(m) ? " na CPU" : ""}…`;
    if (s.recriando.has(m)) return;
    s.recriando.add(m);
    const epoca = captura.current.epoca, engine = motor.current;
    const atual = () => epoca === captura.current.epoca && engine === motor.current;
    abrirModelo(m)
      .then((d) => { if (!atual()) return; s.det[m] = d; s.avisoModelo = ""; })
      .catch(() => { if (!atual() || !engine?.ativo) return; s.desativados.add(m); s.avisoModelo = `${NOME_MODELO[m]} não pôde ser reiniciado; os eixos dele seguram a posição.`; })
      .finally(() => { if (atual()) s.recriando.delete(m); });
  }

  function pararLaco() {
    const s = estado.current, v = video.current as any;
    cancelAnimationFrame(s.anim);
    if (s.rvfc && v?.cancelVideoFrameCallback) v.cancelVideoFrameCallback(s.rvfc);
    s.anim = 0; s.rvfc = 0;
  }
  function agendar() {
    const s = estado.current, v = video.current as any;
    if (!s.stream || !v) return;
    if (v.requestVideoFrameCallback) s.rvfc = v.requestVideoFrameCallback(() => { agendar(); void processar(); });
    else s.anim = requestAnimationFrame(() => { agendar(); void processar(); });
  }

  /** Desenho dos rastros na cadência da tela (60 qps), separado da IA. */
  function lacoDesenho() {
    const d = desenho.current;
    const vazia = { marks: {}, ativos: new Set<string>(), destaque: "", ambiguo: false, semOperador: false };
    const passo = () => {
      if (!estado.current.stream) { d.raf = 0; return; }
      const agora = performance.now(), c = tela.current;
      const cena = d.animador.amostrar(agora) || vazia;
      if (c) desenharCamera(c, { ...cena, zonas: d.zonas, rascunho: d.rascunho }, { espelhar: true, cauda: d.animador.caudaAtual(), agora });
      d.raf = requestAnimationFrame(passo);
    };
    cancelAnimationFrame(d.raf); d.raf = requestAnimationFrame(passo);
  }

  function desligar(texto = "Câmera desligada.") {
    const s = estado.current;
    vida.current = null;
    captura.current.epoca++;
    captura.current.abrindo = false;
    setAbrindo(false);
    setCarregando(false);
    s.recriando.clear();
    pararLaco();
    cancelAnimationFrame(desenho.current.raf); desenho.current.raf = 0; desenho.current.animador.limpar();
    s.stream?.getTracks().forEach((t) => t.stop()); s.stream = null; motor.current?.encerrar(); motor.current = null; s.det = {}; s.delegado = ""; s.cpu.clear(); s.controle = null; s.centro = null; s.sinais.limpar();
    if (video.current) video.current.srcObject = null;
    const c = tela.current; c?.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    sessao.pararCamera(texto); setLigada(false); setStatus(texto); setConferido(false);
  }

  async function ligar() {
    const s = estado.current;
    if (s.stream || captura.current.abrindo) return;
    if (!navigator.mediaDevices?.getUserMedia) { setStatus("Câmera indisponível nesta janela. Use o app Windows ou o endereço local do servidor."); return; }
    const epoca = ++captura.current.epoca;
    captura.current.abrindo = true;
    setAbrindo(true);
    // Nova tentativa do zero: modelos desativados por falha voltam a ser tentados.
    s.desativados.clear(); s.falhas = {}; s.avisoModelo = "";
    s.gpuUsada = false; s.reiniciouCpu = false;
    s.vt = -1; s.quadros.length = 0; s.custo = 0; s.larguraIA = modoVida ? 320 : 384; s.ultimaResolucao = performance.now();
    try {
      const p = await carregarPerfil();
      if (epoca !== captura.current.epoca) return;
      await garantirModelos(modelosPara(modoVida ? [] : eixosDesejados(p)), epoca);
      if (epoca !== captura.current.epoca) return;
      // Prévia nativa do vídeo. O Worker recebe uma imagem menor para o rastreamento.
      setStatus("Abrindo câmera. Conceda a permissão se solicitada.");
      const aberto = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30, max: 30 } } }).catch((erro) => {
        if (epoca !== captura.current.epoca || !["OverconstrainedError", "NotFoundError", "TypeError"].includes(erro?.name)) throw erro;
        return navigator.mediaDevices.getUserMedia({ audio: false, video: true });
      });
      const v = video.current;
      if (epoca !== captura.current.epoca || !v) { aberto.getTracks().forEach((t) => t.stop()); return; }
      s.stream = aberto;
      aberto.getVideoTracks().forEach((t) => t.addEventListener("ended", () => { if (s.stream === aberto) desligar("Câmera desconectada. Sessão pausada."); }));
      v.srcObject = aberto;
      await v.play();
      if (epoca !== captura.current.epoca) return;
      if (v.videoWidth && v.videoHeight) setProporcao(v.videoWidth / v.videoHeight);
      setLigada(true); lacoDesenho(); setStatus("Prévia ativa. Fique de frente, com rosto, braços e mãos visíveis.");
      agendar();
    } catch (e: any) {
      if (epoca === captura.current.epoca) desligar("Não foi possível abrir a câmera: " + e.message);
    } finally {
      if (epoca === captura.current.epoca) {
        captura.current.abrindo = false;
        setAbrindo(false);
      }
    }
  }

  /** Atualiza a parte React no máximo a cada 100 ms. */
  function publicar(agora: number) {
    const s = estado.current;
    if (agora - s.ultimaTela < 100) return;
    s.ultimaTela = agora;
    setDeltasTela({ ...s.deltas }); setStatus(s.status); setMedidas({ ...s.medidas });
  }

  async function processar() {
    const s = estado.current, v = video.current;
    // Um quadro em análise por vez: com a IA ocupada, o quadro novo é pulado e o próximo é o mais recente.
    if (!s.stream || !v || s.processando) return;
    const agora = performance.now();
    if (v.readyState < 2 || v.currentTime === s.vt || !motor.current) return;
    const stream = s.stream, engine = motor.current, epoca = captura.current.epoca;
    const nomes = (["pose", "hands", "face"] as Modelo[]).filter((m) => s.usar.has(m) && s.det[m]);
    if (!nomes.length) return;
    s.vt = v.currentTime; s.processando = true;
    try {
      const aspecto = v.videoWidth / v.videoHeight;
      const lw = Math.min(s.larguraIA, v.videoWidth), lh = Math.max(1, Math.round(lw / aspecto));
      const bmp = await createImageBitmap(v, { resizeWidth: lw, resizeHeight: lh, resizeQuality: "low" });
      if (s.stream !== stream || motor.current !== engine) { bmp.close(); return; }
      const r = await engine.analisar(bmp, agora, nomes);
      if (s.stream !== stream) return;
      const custo = performance.now() - agora;
      s.custo = s.custo ? s.custo * .85 + custo * .15 : custo;
      if (custo > 350) {
        s.sinais.limpar(); s.larguraIA = 256;
        s.medidas.ms = Math.round(s.custo);
        s.status = "Processamento lento: reduzindo resolução. Alvos antigos descartados."; publicar(performance.now());
        return; // Não usar uma pose antiga para mover servos. O vigia continua ativo.
      }
      for (const [m, e] of Object.entries(r.erros)) tratarFalha(m as Modelo, new Error(e));
      // O próprio robô (zona marcada) sai antes: não vira operador nem "segunda pessoa".
      const { rPose, rMaos, rRosto } = excluirZonas(r.res.pose ?? VAZIO.pose, r.res.hands ?? VAZIO.hands, r.res.face ?? VAZIO.face, desenho.current.zonas);
      // Mesmo pipeline da réplica pelos olhos do robô (pessoa mais próxima, membros do robô ignorados,
      // cabeça pelo rosto). Na webcam a posição do rosto no quadro entra no pescoço (como na referência).
      const leitura = lerPessoa(rPose, rMaos, rRosto, aspecto, s.centro, { zonas: desenho.current.zonas, pesoPosicao: 0.55 });
      s.centro = leitura?.centro ?? (s.controle ? s.centro : null);
      // Reduz a entrada da IA sob carga. Margens distintas evitam oscilar a resolução.
      if (agora - s.ultimaResolucao > 2000) {
        const anterior = s.larguraIA;
        if (s.custo > 110) s.larguraIA = 256;
        else if (s.custo > 70 && s.larguraIA > 320) s.larguraIA = 320;
        else if (s.custo < 42 && s.larguraIA === 256) s.larguraIA = 320;
        else if (s.custo < 30 && s.larguraIA === 320 && !modoVida) s.larguraIA = 384;
        if (anterior !== s.larguraIA) s.ultimaResolucao = agora;
      }
      s.quadros.push(agora); while (s.quadros.length && agora - s.quadros[0] > 1000) s.quadros.shift();

      const { perfil: p, eixo: destacado, invertidos: inv, espelhar: esp, limites: lim } = atual.current;
      const animacao = s.controle && sessao.cameraEmUso && !sessao.retomada ? vida.current?.passo(leitura?.centro ?? null, agora) : undefined;
      if (animacao?.cumprimentar && typeof SpeechSynthesisUtterance !== "undefined" && window.speechSynthesis) {
        const fala = new SpeechSynthesisUtterance("Olá! Prazer em te ver.");
        fala.lang = "pt-BR";
        window.speechSynthesis.speak(fala);
      }
      const filtrados = s.sinais.filtrar(animacao?.valores ?? leitura?.valores ?? {}, agora);
      const todos = new Set(Object.keys(p?.axes || {}));
      const deltas = s.sinais.deltas(filtrados, s.controle ?? todos, esp, inv);
      s.deltas = deltas;
      if (s.controle) {
        // Todo quadro informa a sessão (prova de câmera viva); sem pessoa, os eixos seguram.
        sessao.quadroCamera(deltas);
        const n = Object.keys(deltas).length;
        s.status = sessao.retomada ? "Conexão caiu: mantendo a câmera ativa enquanto reconecta…"
          : animacao ? (leitura ? "Modo Vida ativo. Acompanhando a pessoa." : "Modo Vida ativo. Aguardando uma pessoa.")
          : leitura ? `${n} de ${s.controle.size} eixos acompanhados.${n < s.controle.size ? " Os demais seguram o último alvo." : ""}` : "Sem pessoa na imagem: o robô segura a posição.";
        s.medidas.acompanhados = n; s.medidas.total = s.controle.size;
      } else {
        s.status = leitura ? `Prévia · ${Object.keys(deltas).length} eixos lidos${leitura.ignorados ? " · ignorando " + leitura.ignorados : ""}.` : "Procurando a pessoa: fique de frente para a câmera, com o rosto visível.";
      }
      const angDest = s.controle ? sessao.pedidos[destacado] : anguloPrevisto(deltas[destacado], lim[destacado]);
      const rotulo = p?.axes[destacado] && Number.isFinite(angDest) ? `${p.axes[destacado].name} · ${angDest}°` : undefined;
      Object.assign(s.medidas, { fps: s.quadros.length, ms: Math.round(s.custo), delegado: s.delegado, modelos: [...s.usar].map((x) => NOME_MODELO[x]).join(" · ") });
      // O desenho roda à parte, a cada quadro de tela, interpolando entre os resultados da IA.
      desenho.current.animador.empurrar({
        pose: leitura?.pose, maos: leitura?.maos, marks: leitura?.marks ?? {}, ativos: new Set(s.controle ?? []), destaque: destacado, rotulo,
        ambiguo: false, semOperador: !leitura, travado: !!s.controle && !!leitura,
      }, agora);
      if (s.avisoModelo) s.status = s.avisoModelo + " " + s.status;
      publicar(agora);
    } catch (e: any) {
      if (s.stream === stream) {
        console.error("Falha de rastreamento", e);
        sessao.pararCamera("Rastreamento falhou. Controle pausado; prévia mantida.");
        s.controle = null; s.sinais.limpar(); s.centro = null; s.deltas = {};
        vida.current = null;
        s.status = "Falha de rastreamento: " + String(e?.message || e) + ". Desligue e ligue a câmera se persistir.";
        setConferido(false);
        if (!engine.ativo && motor.current === engine) {
          s.det = {}; s.recriando.clear(); s.avisoModelo = "";
          s.quadros.length = 0; s.custo = 0;
          s.medidas = { fps: 0, ms: 0, acompanhados: 0, total: 0, delegado: "", modelos: "" };
          desenho.current.animador.limpar();
          s.ultimaTela = -Infinity;
          publicar(performance.now());
          if (s.gpuUsada && !s.reiniciouCpu) {
            s.reiniciouCpu = true;
            motor.current = null;
            s.delegado = "CPU";
            s.larguraIA = 256;
            let recuperado: MotorVisao | undefined;
            try {
              recuperado = obterMotor();
              await garantirModelos(s.usar, epoca);
              if (s.stream !== stream || epoca !== captura.current.epoca) return;
              s.status = "Prévia retomada na CPU. Controle pausado.";
            } catch (falha) {
              if (s.stream !== stream || epoca !== captura.current.epoca) return;
              recuperado?.encerrar(); motor.current = null; s.det = {};
              s.status = "A recuperação do rastreamento na CPU falhou: " + String(falha instanceof Error ? falha.message : falha) + ". Desligue e ligue a câmera.";
            }
            s.ultimaTela = -Infinity;
          }
        }
        publicar(performance.now());
      }
    }
    finally { s.processando = false; }
  }

  /** Começa a controlar: mesmos limites e âncoras da réplica pelos olhos; saltos grandes pedem confirmação. */
  const iniciarControle = () => executar(async () => {
    if (!ligada) throw new Error("Abra a prévia antes de iniciar.");
    if (!conferido) throw new Error("Confirme o espaço e o corte de energia antes de iniciar.");
    if (!sessao.emGrupo) throw new Error("Libere os membros no Início antes de iniciar.");
    const epoca = captura.current.epoca, engine = motor.current;
    const verificarCaptura = () => {
      if (epoca !== captura.current.epoca) throw new Error("A câmera foi desligada. Abra a prévia para iniciar o controle.");
      if (!engine?.ativo || engine !== motor.current) throw new Error("O rastreamento foi interrompido. Confira a prévia antes de iniciar o controle.");
    };
    const p = await carregarPerfil();
    verificarCaptura();
    await garantirModelos(modelosPara(modoVida ? [] : eixosDesejados(p)), epoca);
    verificarCaptura();
    const eixosModo = modoVida ? Object.fromEntries(Object.entries(p.axes).filter(([id]) => EIXOS_VIDA.has(id))) : p.axes;
    const lim = ancorasReplica(eixosModo, sessao.catalogo?.joints || {});
    const saltos = saltosReplica(lim, (j) => sessao.valores(j).comandado);
    if (saltos.length && !(await pedir({ titulo: "Iniciar o controle pela webcam?", confirmar: "Iniciar",
      texto: <><p>Com você em repouso, {saltos.length} articulação(ões) andam mais de 20° assim que começar:</p>
        <ul>{saltos.slice(0, 6).map((m) => <li key={m.junta}>{nomeJunta(m.junta, porId)}: {graus(m.de)} → <strong>{graus(m.para)}</strong></li>)}</ul></> })))
      throw new Error("Controle não iniciado.");
    verificarCaptura();
    const eixos = sessao.iniciarCamera(lim, p.revision, velocidade, { ancoraNeutra: true });
    estado.current.sinais.limpar(); estado.current.centro = null;
    vida.current = modoVida ? new ModoVida() : null;
    estado.current.controle = new Set(eixos);
  }, modoVida ? "Modo Vida ativo." : "Controle pela webcam ativo: o robô copia os seus movimentos.");

  /** Ponto normalizado da imagem original (sem espelho) a partir do ponteiro sobre o vídeo. */
  const pontoDoPonteiro = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: 1 - (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  };
  const zonaInicio = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!marcando) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    desenho.current.inicio = pontoDoPonteiro(e); desenho.current.rascunho = zonaEntre(desenho.current.inicio, desenho.current.inicio);
  };
  const zonaMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = desenho.current;
    if (marcando && d.inicio) d.rascunho = zonaEntre(d.inicio, pontoDoPonteiro(e));
  };
  const zonaFim = () => {
    const d = desenho.current, z = d.rascunho;
    d.inicio = null; d.rascunho = null;
    if (!marcando || !z) return;
    setMarcando(false);
    if (z.w < 0.04 || z.h < 0.04) { setStatus("Zona muito pequena: arraste um retângulo em volta do robô."); return; }
    const novas = [...zonas, z]; setZonas(novas); salvarZonas("webcam", novas);
    setStatus("Zona do robô marcada: o que aparecer nela é ignorado pelo controle.");
  };
  const limparZonas = () => { setZonas([]); salvarZonas("webcam", []); setStatus("Zonas do robô removidas."); };

  const ativo = !!sessao.camera;
  const retomando = !!sessao.retomada?.camera;
  const qualidade: Nivel = !ligada ? "sem_dado" : medidas.total ? (medidas.acompanhados === medidas.total ? "ok" : medidas.acompanhados ? "atencao" : "critico") : "sem_dado";
  const desempenho: Nivel = !ligada ? "sem_dado" : medidas.ms > 120 ? "critico" : medidas.ms > 60 ? "atencao" : "ok";
  const eixosLista = Object.entries(perfil?.axes || {});
  const usados = estado.current.controle;
  const alternarInversao = (id: string) => setInvertidos((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });

  return (
    <Pagina titulo="Webcam" icone="webcam" descricao="O robô copia os seus movimentos (menos o tronco), igual à réplica pelos olhos dele. Fique de frente, com rosto, braços e mãos visíveis.">
      <div className="grade webcam">
        <section className="cartao grade" style={{ gap: 12 }}>
          <div className={"video-camera" + (ativo ? " ao-vivo" : "") + (marcando ? " marcando" : "")} style={{ aspectRatio: String(proporcao) }}
            onPointerDown={zonaInicio} onPointerMove={zonaMove} onPointerUp={zonaFim} onPointerCancel={zonaFim}>
            <video ref={video} muted playsInline hidden={!ligada} />
            <canvas ref={tela} aria-hidden="true" />
            {!ligada && <div className="vazio"><Icone nome="camera" tamanho={36} /><span>{carregando ? "Carregando modelos…" : abrindo ? "Abrindo câmera…" : "Câmera desligada"}</span></div>}
            {ligada && (
              <div className="sobre-video">
                <SeloNivel nivel={desempenho} texto={`IA ${medidas.fps} qps · ${medidas.ms} ms`} />
                {medidas.delegado && <SeloNivel nivel="sem_dado" texto={medidas.delegado + (medidas.modelos ? " · " + medidas.modelos : "")} />}
                {(ativo || retomando) && <SeloNivel nivel={retomando ? "atencao" : qualidade} texto={retomando ? "Reconectando" : `${medidas.acompanhados}/${medidas.total} eixos`} />}
                {ativo && <span className="chip-real">AO VIVO</span>}
              </div>
            )}
            {marcando && <div className="dica-zona" role="status"><Icone nome="alvo" tamanho={16} />Arraste um retângulo em volta do robô na imagem</div>}
          </div>
          <div className="legenda-camera">
            <span><i style={{ background: corDoEixo("braco_e.x") }} />Lado esquerdo</span>
            <span><i style={{ background: corDoEixo("braco_d.x") }} />Lado direito</span>
            <span><i style={{ background: corDoEixo("cabeca.x") }} />Cabeça</span>
            <span><i className="destaque-amostra" />Eixo destacado</span>
          </div>
          <p role="status" className="muted pequeno" style={{ margin: 0 }}>{status}</p>
          <label className="check"><input type="checkbox" checked={modoVida} disabled={ligada || abrindo}
            onChange={(e) => setModoVida(e.target.checked)} />Modo Vida</label>
          <div className="linha">
            <button className="primario" disabled={ligada || abrindo} onClick={ligar}>
              {abrindo ? <span className="anel pequeno-anel" aria-hidden="true" /> : <Icone nome="camera" />}Ligar câmera (prévia)</button>
            <button className="parar" disabled={!ligada && !abrindo} onClick={() => desligar()}><Icone nome="pausar" />Parar câmera e controle</button>
          </div>
          <div className="linha zona-robo">
            <button className={marcando ? "primario" : ""} disabled={!ligada} onClick={() => setMarcando((m) => !m)} aria-pressed={marcando}>
              <Icone nome="alvo" />{marcando ? "Cancelar marcação" : "Marcar zona do robô"}</button>
            {zonas.length > 0 && <button className="fantasma-botao" onClick={limparZonas}>Limpar zonas ({zonas.length})</button>}
            <span className="pequeno muted">Se o robô aparece nesta câmera, marque onde ele está: ele nunca será lido como operador.</span>
          </div>
        </section>

        <section className="cartao grade" style={{ gap: 14 }}>
          <h2 style={{ margin: 0 }}>Controle do robô pela câmera</h2>
          {!sessao.emGrupo && !retomando && <p className="aviso info"><Icone nome="info" />Libere os membros no Início antes de iniciar.</p>}
          <label className="campo">Velocidade: {velocidade === 0 ? "direta" : velocidade + " °/s"}
            <Deslizante min={0} max={180} value={velocidade} onChange={(e) => { const v = Number(e.target.value); setVelocidade(v); sessao.velocidadeCamera(v); }} /></label>
          <Interruptor marcado={espelhar} aoMudar={setEspelhar}
            descricao="Como um espelho: você levanta a mão direita, o robô levanta a mão do mesmo lado que você vê. Desligado: o robô usa o mesmo lado do corpo que você.">
            Espelhar</Interruptor>
          <label className="check"><input type="checkbox" checked={conferido} disabled={ativo} onChange={(e) => setConferido(e.target.checked)} />Conferi o espaço e o corte de energia para mover os membros liberados</label>
          <div className="linha">
            <button className="primario" disabled={!ligada || carregando || !conferido || ativo || !sessao.emGrupo} onClick={iniciarControle}>
              <Icone nome="play" />{modoVida ? "Iniciar Modo Vida" : "Iniciar controle"}</button>
            <button className="parar" disabled={!ativo && !retomando}
              onClick={() => sessao.pararCamera("Controle por câmera pausado pelo operador.")}><Icone nome="pausar" />Pausar</button>
          </div>
          <p className="pequeno muted" style={{ margin: 0 }}>{modoVida
            ? "Libere a cabeça para piscar, acompanhar a pessoa e cumprimentar com voz e um aceno de cabeça. O navegador reproduz a voz."
            : 'Pose absoluta, sem calibrar: braço abaixado = braço do robô no repouso. Começa devagar (rampa). Sem rastreamento por 400 ms, tudo pausa. Sentidos de cada eixo precisam de conferência física. Use "Inverter sentido" se algum sair ao contrário.'}</p>
          <div className="linha entre">
            <h3 style={{ margin: 0 }}>Eixos · alvos {ativo ? "comandados" : "previstos"}</h3>
            <span className="pequeno muted">Toque num eixo para destacá-lo</span>
          </div>
          <div className="eixos-camera" role="list">
            {eixosLista.map(([id, a]) => {
              const usado = !usados || usados.has(id);
              const ang = ativo ? (sessao.pedidos[id] ?? sessao.valores(id).alvo ?? null) : anguloPrevisto(deltasTela[id], limites[id]);
              const acompanhado = Number.isFinite(deltasTela[id]);
              return (
                <div key={id} role="listitem" className={"eixo-camera" + (usado ? "" : " inativo") + (id === eixo ? " destacado" : "")} onClick={() => setEixo(id)}>
                  <div className="linha">
                    <span className="eixo-nome"><i className={"ponto-eixo" + (acompanhado ? " vivo" : "")} style={{ background: corDoEixo(id) }} aria-hidden="true" />
                      {a.name} <span className="muted pequeno">· {NOME_MEMBRO[membroDe(id)]}</span></span>
                    <span className="num">{ang === null || ang === undefined ? "—" : ang + "°"} <span className="muted pequeno">[{a.min}–{a.max}°]</span></span>
                  </div>
                  <Medidor valor={Number.isFinite(ang) ? (ang as number) : null} min={a.min} max={a.max} neutro={limites[id]?.rest ?? a.rest} rotulo={a.name} />
                  <label className="check pequeno inverter" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" checked={invertidos.has(id)} onChange={() => alternarInversao(id)} />Inverter sentido</label>
                </div>
              );
            })}
            {Object.entries(perfil?.blocked || {}).map(([id, b]) => <p key={id} className="pequeno muted" style={{ margin: 0 }}>{b.name}: bloqueado · {b.reason}</p>)}
          </div>
        </section>
      </div>
      {dialogo}
    </Pagina>
  );
}

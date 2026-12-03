/**
 * Robertron em SVG em camadas, baseado no vídeo de referência: casca branca, cabeça com
 * mecanismo aparente e olhos-câmera, dentes, peito com furos, disco abdominal e base.
 *
 * Mostra a posição COMANDADA (traço cheio) e o ALVO (contorno tracejado). Sem dado,
 * desenha o neutro salvo, esmaecido, e diz isso: nunca inventa posição medida.
 *
 * Sentidos usados (fonte: notas do catálogo e expressões salvas do projeto):
 *  olhos H: valor menor olha para a direita do robô; olho D V: maior = cima; olho E V: menor = cima;
 *  pálpebras: sup E fecha subindo o valor, sup D fecha descendo, inf E fecha descendo, inf D fecha subindo;
 *  sobrancelhas: E sobe com valor menor, D sobe com valor maior; testa E curva subindo, D curva descendo;
 *  bochechas: E sobe com valor menor, D com maior; lábio sobe com valor maior; mandíbula abre com maior;
 *  vertical da cabeça: 0 cima, 60 reto, 120 baixo; inclinação: 105 esquerda, 129 centro, 150 direita;
 *  elevação lateral: 180 repouso, 120 na linha dos ombros; dedos: 180 abertos, mínimo fechado.
 *  A CONFIRMAR (ver SENTIDOS_A_CONFIRMAR): rotação horizontal da cabeça, rotação do tronco,
 *  rotação do ombro, bíceps, punho e o quanto a elevação frontal sobe.
 */
import { useMemo } from "react";
import type { EstadoMembro, Faixa, MembroId } from "./tipos";
import { ROTULO_ESTADO } from "./tipos";

export const SENTIDOS_A_CONFIRMAR = new Set([
  "cabeca.pescoco_h", "estomago.rotacao", "braco_e.rotacao", "braco_d.rotacao",
  "braco_e.biceps", "braco_d.biceps", "braco_e.punho", "braco_d.punho", "estomago.frente_e", "estomago.frente_d",
]);

export type Vista = "frente" | "esquerda" | "direita";
type Pose = Record<string, number>;

interface Props {
  faixas: Record<string, Faixa>;
  comandada: Pose;
  alvo?: Pose;
  estados?: Partial<Record<MembroId, EstadoMembro>>;
  selecionada?: string | null;
  zoom?: MembroId | null;
  vista?: Vista;
  aoSelecionar?: (junta: string) => void;
  rotulo?: string;
}

const ZOOM: Record<MembroId | "todo", Record<Vista, string>> = {
  todo: { frente: "28 0 344 470", esquerda: "28 0 344 470", direita: "28 0 344 470" },
  cabeca: { frente: "156 0 88 112", esquerda: "146 0 108 136", direita: "146 0 108 136" },
  braco_d: { frente: "62 112 130 350", esquerda: "100 112 200 350", direita: "100 112 200 350" },
  braco_e: { frente: "208 112 130 350", esquerda: "100 112 200 350", direita: "100 112 200 350" },
  estomago: { frente: "116 108 168 222", esquerda: "116 108 168 222", direita: "116 108 168 222" },
};

const lim = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** Fração 0..1 entre `de` e `ate` (aceita faixas decrescentes). */
function fracao(v: number, de: number, ate: number) { return ate === de ? 0 : lim((v - de) / (ate - de), 0, 1); }

function geometria(p: Pose, f: Record<string, Faixa>) {
  const v = (j: string, padrao = 90) => (Number.isFinite(p[j]) ? p[j] : f[j]?.rest ?? padrao);
  const rel = (j: string, padrao = 90) => v(j, padrao) - (f[j]?.rest ?? padrao);
  const fe = (j: string) => f[j] || { min: 0, max: 180, rest: 90, initial: 90 };
  const dedo = (j: string) => 0.32 + 0.68 * fracao(v(j, 180), fe(j).min, 180);
  const braco = (l: "e" | "d") => ({
    abd: lim((180 - v("estomago.lateral_" + l, 180)) * 1.5, -10, 110),
    frontal: lim((180 - v("estomago.frente_" + l, 180)) * 0.75, -20, 120),
    rotacao: rel("braco_" + l + ".rotacao"),
    cotovelo: lim(-rel("braco_" + l + ".biceps") * 0.8, -90, 90),
    punho: Math.cos(((180 - v("braco_" + l + ".punho", 180)) * Math.PI) / 180),
    dedos: ["polegar", "indicador", "medio", "anelar", "mindinho"].map((n) => dedo("braco_" + l + "." + n)),
  });
  return {
    yaw: lim(rel("cabeca.pescoco_h", 100) * 0.16, -14, 14),
    pitch: lim((v("cabeca.pescoco_v", 60) - 60) * 0.18, -12, 12),
    inclina: lim(-rel("estomago.tronco", 129) * 0.6, -30, 30),
    giro: Math.cos(lim(rel("estomago.rotacao", 86), -90, 90) * Math.PI / 180),
    olhoD: { x: lim(rel("cabeca.olho_d_h", 85) * 0.22, -6, 6), y: lim(-rel("cabeca.olho_d_v", 100) * 0.16, -6, 6) },
    olhoE: { x: lim(rel("cabeca.olho_e_h", 70) * 0.18, -6, 6), y: lim(rel("cabeca.olho_e_v", 90) * 0.18, -6, 6) },
    // Fechamento contado a partir do neutro salvo, no sentido do valor "fechada" do catálogo
    // (sup E 50, sup D 0, inf E 15, inf D 35). No neutro a pálpebra fica aberta, como na foto.
    palp: {
      supE: fracao(v("cabeca.palpebra_sup_e", 25), fe("cabeca.palpebra_sup_e").rest, 50),
      supD: fracao(v("cabeca.palpebra_sup_d", 10), fe("cabeca.palpebra_sup_d").rest, 0),
      infE: fracao(v("cabeca.palpebra_inf_e", 40), fe("cabeca.palpebra_inf_e").rest, 15),
      infD: fracao(v("cabeca.palpebra_inf_d", 10), fe("cabeca.palpebra_inf_d").rest, 35),
    },
    sobrE: lim(rel("cabeca.sobrancelha_e", 80) * 0.22, -7, 7), sobrD: lim(-rel("cabeca.sobrancelha_d", 75) * 0.22, -7, 7),
    testaE: lim(rel("cabeca.testa_e", 84) * 1.0, 0, 25), testaD: lim(-rel("cabeca.testa_d", 137) * 1.0, 0, 25),
    bochE: lim(rel("cabeca.bochecha_e", 90) * 0.15, -4, 4), bochD: lim(-rel("cabeca.bochecha_d", 90) * 0.15, -4, 4),
    labio: lim(rel("cabeca.labio", 5) * 0.4, -2, 5),
    mandibula: lim((v("cabeca.mandibula", 125) - 115) * 0.35, 0, 18),
    d: braco("d"), e: braco("e"),
  };
}
type Geo = ReturnType<typeof geometria>;

/* ------------------------------------------------------------------ desenho
 * Proporções medidas na foto frontal do Robertron (1 unidade ≈ 3,6 px da foto):
 * cabeça estreita tipo caveira mecânica sob casco branco, olhos esféricos grandes, barra
 * central do nariz, dentes superiores e inferiores, pescoço longo e fino; ombros em bloco
 * com fendas; peitorais com costura; faixa com furos redondos e grades hexagonais; disco
 * abdominal com digital; cinto preto; base redonda sobre a cadeira; braços longos com a
 * parte superior aberta (rosca à mostra) e mãos grandes de palma à frente, polegar para fora.
 */

/** Segmento de círculo (pálpebra) cobrindo a fração `c` a partir do topo ou da base. */
function concha(cx: number, cy: number, r: number, c: number, deCima: boolean) {
  const k = lim(c, 0, 1);
  if (k <= 0.02) return "";
  const y = deCima ? cy - r + 2 * r * k : cy + r - 2 * r * k;
  const w = Math.sqrt(Math.max(0, r * r - (y - cy) ** 2));
  const grande = k > 0.5 ? 1 : 0;
  return deCima
    ? `M${cx - w} ${y} A${r} ${r} 0 ${grande} 1 ${cx + w} ${y} Z`
    : `M${cx + w} ${y} A${r} ${r} 0 ${grande} 1 ${cx - w} ${y} Z`;
}

function Gradientes() {
  return (
    <defs>
      <linearGradient id="rv-plastico" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#FFFFFF" /><stop offset=".6" stopColor="#ECEFF5" /><stop offset="1" stopColor="#C4CBD8" />
      </linearGradient>
      <linearGradient id="rv-cilindro" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#B4BCCB" /><stop offset=".3" stopColor="#F2F4F8" /><stop offset=".5" stopColor="#FFFFFF" />
        <stop offset=".8" stopColor="#DDE2EA" /><stop offset="1" stopColor="#A8B1C0" />
      </linearGradient>
      <radialGradient id="rv-cupula" cx=".4" cy=".3" r=".9">
        <stop offset="0" stopColor="#FFFFFF" /><stop offset=".65" stopColor="#E6EAF1" /><stop offset="1" stopColor="#B3BBC9" />
      </radialGradient>
      <radialGradient id="rv-globo" cx=".38" cy=".32" r=".75">
        <stop offset="0" stopColor="#FFFFFF" /><stop offset=".7" stopColor="#E9ECF2" /><stop offset="1" stopColor="#AEB6C4" />
      </radialGradient>
      <linearGradient id="rv-cavidade" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#1C2232" /><stop offset="1" stopColor="#2D3446" />
      </linearGradient>
      <linearGradient id="rv-mecanismo" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#8F99AC" /><stop offset="1" stopColor="#636C80" />
      </linearGradient>
      <linearGradient id="rv-assento" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#2A3858" /><stop offset="1" stopColor="#141C2E" />
      </linearGradient>
      <filter id="rv-sombra" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="2" stdDeviation="2.2" floodColor="#000" floodOpacity=".5" />
      </filter>
    </defs>
  );
}

/**
 * Cabeça em coordenadas locais (100 × 140), reduzida para o corpo.
 * Capacete mecânico: topo achatado e laterais retas (não oval), módulos nas têmporas,
 * rosto aberto com olhos no terço médio, barra do nariz e mandíbula quadrada com dobradiças.
 */
function Cabeca({ g, junta }: { g: Geo; junta: (j: string) => any }) {
  const R = 12, CY = 64;
  const olho = (cx: number, o: { x: number; y: number }, id: "d" | "e", sup: number, inf: number) => (
    <g>
      <circle className="rv-cavidade" cx={cx} cy={CY} r={R + 3} />
      <circle className="rv-anel-olho" cx={cx} cy={CY} r={R + 3} />
      <g {...junta(`cabeca.olho_${id}_h`)}><g {...junta(`cabeca.olho_${id}_v`)}>
        <circle className="rv-globo" cx={cx} cy={CY} r={R} />
        <circle className="rv-iris" cx={cx + o.x} cy={CY + o.y} r={6} />
        <circle className="rv-pupila" cx={cx + o.x} cy={CY + o.y} r={3.2} />
        <circle className="rv-brilho" cx={cx + o.x - 2.2} cy={CY + o.y - 2.4} r={1.5} />
      </g></g>
      <g {...junta(`cabeca.palpebra_sup_${id}`)}><path className="rv-palpebra" d={concha(cx, CY, R + 1, 0.12 + sup * 0.82, true) || `M${cx - R} ${CY - R} h${2 * R}`} /></g>
      <g {...junta(`cabeca.palpebra_inf_${id}`)}><path className="rv-palpebra" d={concha(cx, CY, R + 1, 0.08 + inf * 0.78, false) || `M${cx - R} ${CY + R} h${2 * R}`} /></g>
    </g>
  );
  const dentes = (y: number, n: number, x0: number, h: number) => (
    <g className="rv-dentes">{Array.from({ length: n }, (_, i) => <rect key={i} x={x0 + i * 5} y={y} width={4.4} height={h} rx={1.3} />)}</g>
  );
  return (
    <g transform={`translate(${(g.yaw * 1.6).toFixed(2)},${(g.pitch * 1.4).toFixed(2)})`} {...junta("cabeca.pescoco_h")}>
      <g {...junta("cabeca.pescoco_v")}>
        {/* Módulos das têmporas (atrás do casco) */}
        <rect className="rv-casca" x={-3} y={54} width={15} height={32} rx={5} />
        <rect className="rv-casca" x={88} y={54} width={15} height={32} rx={5} />
        {/* Casco: topo achatado, laterais retas, rosto aberto */}
        <path className="rv-cupula" d="M5 90 L4 40 C4 15 24 4 50 4 C76 4 96 15 96 40 L95 90 L86 94 L86 43 C86 27 72 19 50 19 C28 19 14 27 14 43 L14 94 Z" />
        <path className="rv-costura" d="M26 9 Q50 1 74 9 M50 4 V19 M8 46 V80 M92 46 V80" />
        <circle className="rv-parafuso" cx={4.5} cy={70} r={3.6} /><circle className="rv-parafuso" cx={95.5} cy={70} r={3.6} />
        {/* Cavidade do rosto */}
        <path className="rv-cavidade" d="M14 28 Q50 20 86 28 L88 92 L78 118 L22 118 L12 92 Z" />
        {/* Barra do nariz e viga da testa (T) */}
        <rect className="rv-casca" x={46} y={24} width={8} height={54} rx={2} />
        <rect className="rv-mecanismo" x={18} y={41} width={64} height={3.4} rx={1.7} />
        {/* Dobradiças da mandíbula */}
        <rect className="rv-mecanismo" x={14} y={96} width={7} height={16} rx={2} /><rect className="rv-mecanismo" x={79} y={96} width={7} height={16} rx={2} />
        <circle className="rv-parafuso" cx={17.5} cy={102} r={3.2} /><circle className="rv-parafuso" cx={82.5} cy={102} r={3.2} />
      </g>
      <g {...junta("cabeca.testa_d")}><path className="rv-casca" d={`M18 31 L42 ${29 - g.testaD * 0.3} L42 38 L19 39 Z`} /></g>
      <g {...junta("cabeca.testa_e")}><path className="rv-casca" d={`M82 31 L58 ${29 - g.testaE * 0.3} L58 38 L81 39 Z`} /></g>
      <g {...junta("cabeca.sobrancelha_d")}><path className="rv-casca" d={`M15 ${48 - g.sobrD} L40 ${45 - g.sobrD} L41 ${50 - g.sobrD} L16 ${54 - g.sobrD} Z`} /></g>
      <g {...junta("cabeca.sobrancelha_e")}><path className="rv-casca" d={`M85 ${48 - g.sobrE} L60 ${45 - g.sobrE} L59 ${50 - g.sobrE} L84 ${54 - g.sobrE} Z`} /></g>
      {olho(31, g.olhoD, "d", g.palp.supD, g.palp.infD)}
      {olho(69, g.olhoE, "e", g.palp.supE, g.palp.infE)}
      <path className="rv-nariz" d="M45 80 L55 80 L52.5 88 L47.5 88 Z" />
      <g {...junta("cabeca.bochecha_d")}><path className="rv-casca" d={`M14 ${82 - g.bochD * 1.3} L37 ${81 - g.bochD * 1.3} L40 ${89 - g.bochD * 1.3} L17 ${92 - g.bochD * 1.3} Z`} /></g>
      <g {...junta("cabeca.bochecha_e")}><path className="rv-casca" d={`M86 ${82 - g.bochE * 1.3} L63 ${81 - g.bochE * 1.3} L60 ${89 - g.bochE * 1.3} L83 ${92 - g.bochE * 1.3} Z`} /></g>
      <g {...junta("cabeca.labio")}><path className="rv-casca" d={`M26 ${94 - g.labio} L74 ${94 - g.labio} L72 ${99 - g.labio} L28 ${99 - g.labio} Z`} /></g>
      {dentes(99, 9, 27.6, 8)}
      <g transform={`translate(0 ${(g.mandibula * 1.1).toFixed(2)})`} {...junta("cabeca.mandibula")}>
        <path className="rv-casca" d="M20 108 L80 108 L79 121 Q76 133 62 136 L38 136 Q24 133 21 121 Z" />
        <path className="rv-costura" d="M31 127 Q50 132 69 127" />
        {dentes(109, 8, 30.1, 7)}
      </g>
    </g>
  );
}

function Mao({ g, lado, junta }: { g: Geo["d"]; lado: "e" | "d"; junta: (j: string) => any }) {
  const fora = lado === "d" ? -1 : 1;  // polegar para fora do corpo, palma à frente (foto)
  const dedos: [string, number, number][] = [["indicador", 10 * fora, 34], ["medio", 3.4 * fora, 38], ["anelar", -3.4 * fora, 35], ["mindinho", -10 * fora, 29]];
  const sx = Math.abs(g.punho) < 0.3 ? 0.3 * Math.sign(g.punho || 1) : g.punho;
  return (
    <g transform={`scale(${sx.toFixed(3)},1)`} {...junta("braco_" + lado + ".punho")}>
      <rect className="rv-mecanismo" x={-10} y={-4} width={20} height={7} rx={2} />
      <path className="rv-casca" d="M-15 1 L15 1 Q18 22 15 40 L-15 40 Q-18 22 -15 1 Z" />
      <path className="rv-costura" d="M-10 14 Q0 18 10 14" />
      <circle className="rv-parafuso-escuro" cx={-9 * fora} cy={8} r={1.4} /><circle className="rv-parafuso-escuro" cx={6 * fora} cy={30} r={1.2} />
      <g transform={`translate(${15 * fora},10) rotate(${-34 * fora})`} {...junta("braco_" + lado + ".polegar")}>
        <rect className="rv-casca" x={-3.4} y={0} width={6.8} height={Math.max(6, 22 * g.dedos[0])} rx={3.4} />
        <path className="rv-junta-dedo" d={`M-3 ${11 * g.dedos[0]} h6`} />
      </g>
      {dedos.map(([n, x, l], i) => {
        const total = Math.max(6, l * g.dedos[i + 1]);
        return (
          <g key={n} transform={`translate(${x},39)`} {...junta("braco_" + lado + "." + n)}>
            <rect className="rv-casca" x={-2.9} y={0} width={5.8} height={total} rx={2.9} />
            <path className="rv-junta-dedo" d={`M-2.6 ${total * 0.38} h5.2 M-2.6 ${total * 0.7} h5.2`} />
          </g>
        );
      })}
    </g>
  );
}

function BracoFrente({ g, lado, x, junta }: { g: Geo["d"]; lado: "e" | "d"; x: number; junta: (j: string) => any }) {
  const sinal = lado === "e" ? -1 : 1, fora = lado === "d" ? -1 : 1;
  // Elevação frontal vista de frente: o braço vem na direção de quem olha (encurta e "aproxima").
  // O piso evita o braço "toco"; a largura cresce um pouco para indicar que está mais perto.
  const encurta = Math.max(0.55, Math.cos((g.frontal * Math.PI) / 180));
  const perto = 1 + 0.12 * (1 - encurta);
  return (
    <g transform={`translate(${x},142) rotate(${sinal * (g.abd + 4)}) scale(${perto.toFixed(3)},${encurta.toFixed(3)})`} {...junta("estomago.lateral_" + lado)}>
      <g {...junta("braco_" + lado + ".rotacao")}>
        {/* Braço superior aberto: casca em U com a rosca do cotovelo à mostra */}
        <path className="rv-casca" d="M-17 12 L17 12 L16 106 L-16 106 Z" />
        <path className="rv-cavidade" d="M-10 30 L10 30 L10 98 L-10 98 Z" />
        <path className="rv-rosca" d={`M-6 ${40} ${Array.from({ length: 10 }, (_, i) => `L${i % 2 ? -6 : 6} ${44 + i * 5}`).join(" ")}`} />
        <path className="rv-costura" d={`M-15 ${24 + g.rotacao * 0.06} h30`} />
      </g>
      <g {...junta("estomago.frente_" + lado)}>
        {/* Bloco do ombro, anguloso, com fendas */}
        <path className="rv-casca" d={`M${-19 * fora} -22 L${21 * fora} -20 L${24 * fora} 14 L${-18 * fora} 18 Z`} />
        <path className="rv-costura" d={`M${-18 * fora} -6 L${23 * fora} -8`} />
        {[0, 1, 2].map((i) => <path key={i} className="rv-fenda" d={`M${(-4 + i * 7) * fora} -16 L${(1 + i * 7) * fora} 10`} />)}
      </g>
      <g transform={`translate(0,108) rotate(${-sinal * g.cotovelo})`} {...junta("braco_" + lado + ".biceps")}>
        <rect className="rv-mecanismo" x={-12} y={-6} width={24} height={10} rx={3} />
        <circle className="rv-parafuso-escuro" cx={-8} cy={-1} r={1.6} /><circle className="rv-parafuso-escuro" cx={8} cy={-1} r={1.6} />
        <path className="rv-cilindro" d="M-17 4 Q-19 44 -11 100 L11 100 Q19 44 17 4 Z" />
        <path className="rv-costura" d="M-17 36 Q0 40 17 36 M-14 72 Q0 76 14 72" />
        <circle className="rv-parafuso-escuro" cx={9 * fora} cy={20} r={1.2} />
        <g transform="translate(0,104)"><Mao g={g} lado={lado} junta={junta} /></g>
      </g>
    </g>
  );
}

function Frente({ g, junta }: { g: Geo; junta: (j: string) => any }) {
  const hex = (x0: number, y0: number) => [0, 1, 2, 3, 4].flatMap((c) => [0, 1].map((l) => (
    <circle key={c + "-" + l} className="rv-furo" cx={x0 + c * 4.2 + (l ? 2.1 : 0)} cy={y0 + l * 3.6} r={1.5} />)));
  return (
    <g>
      <ellipse className="rv-chao" cx={200} cy={464} rx={128} ry={9} />
      {/* Cadeira com as cintas, como na foto */}
      <path className="rv-assento" d="M116 324 L284 324 L294 366 L106 366 Z" />
      <path className="rv-perna" d="M120 366 L126 470 M280 366 L274 470 M150 366 L150 455 M250 366 L250 455" />
      <path className="rv-cinta" d="M158 300 L156 372 M244 300 L246 372" />
      <g transform={`rotate(${g.inclina} 200 300)`} {...junta("estomago.tronco")}>
        <g transform={`translate(200 0) scale(${(0.86 + 0.14 * g.giro).toFixed(3)},1) translate(-200 0)`} {...junta("estomago.rotacao")}>
          {/* Base redonda, carcaça inferior e cinto */}
          <ellipse className="rv-casca" cx={200} cy={314} rx={52} ry={9} />
          <path className="rv-casca" d="M158 290 L242 290 L238 310 L162 310 Z" />
          <rect className="rv-cinto" x={150} y={281} width={100} height={9} rx={2} />
          {/* Abdômen: painéis laterais e disco com digital */}
          <path className="rv-mecanismo" d="M150 208 L250 208 L254 280 L146 280 Z" />
          <path className="rv-casca" d="M152 210 L182 212 L176 278 L150 276 Z" /><path className="rv-casca" d="M248 210 L218 212 L224 278 L250 276 Z" />
          <circle className="rv-cupula" cx={200} cy={252} r={25} />
          <circle className="rv-costura" cx={200} cy={252} r={19} />
          <path className="rv-digital" d="M193 252 a7 7 0 0 1 14 0 M190 254 a10 10 0 0 1 20 -2 M196 256 a4 4 0 0 1 8 -1 M188 258 a12 12 0 0 1 24 -4" />
          {[0, 1, 2, 3].map((i) => <circle key={i} className="rv-parafuso-escuro" cx={200 + 22 * Math.cos(i * Math.PI / 2 + .8)} cy={252 + 22 * Math.sin(i * Math.PI / 2 + .8)} r={1.1} />)}
          {/* Faixa com furos redondos e grades hexagonais */}
          <path className="rv-casca" d="M144 180 L256 180 L252 208 L148 208 Z" />
          {[[166, 2.6], [176, 2.6], [200, 3.2], [224, 2.6], [234, 2.6]].map(([x, r], i) => <circle key={i} className="rv-furo" cx={x} cy={190} r={r} />)}
          {hex(158, 199)}{hex(224, 199)}
          <path className="rv-cavidade" d="M194 200 L206 200 L206 208 L194 208 Z" />
          {/* Clavícula aparafusada e peitorais */}
          <path className="rv-casca" d="M138 124 Q200 116 262 124 L264 140 L136 140 Z" />
          <circle className="rv-parafuso-escuro" cx={150} cy={133} r={2.6} /><circle className="rv-parafuso-escuro" cx={250} cy={133} r={2.6} />
          <path className="rv-casca" d="M142 140 L199 140 L199 180 L147 181 Q139 160 142 140 Z" />
          <path className="rv-casca" d="M258 140 L201 140 L201 180 L253 181 Q261 160 258 140 Z" />
          <path className="rv-relevo" d="M188 150 L212 150 L214 160 L186 160 Z" />
          <text className="rv-marca" x={231} y={176} textAnchor="middle">ROBERTRON</text>
          <circle className="rv-parafuso" cx={166} cy={148} r={1} /><circle className="rv-parafuso" cx={234} cy={148} r={1} />
        </g>
        {/* Pescoço: haste com colar na base */}
        <path className="rv-mecanismo" d="M184 126 Q200 117 216 126 L213 133 L187 133 Z" />
        <rect className="rv-cilindro" x={192} y={78} width={16} height={50} rx={3} />
        <rect className="rv-mecanismo" x={188} y={110} width={24} height={5} rx={2.5} />
        <BracoFrente g={g.d} lado="d" x={121} junta={junta} />
        <BracoFrente g={g.e} lado="e" x={279} junta={junta} />
        <g className="cabeca-local" transform="translate(169,4) scale(0.62)"><Cabeca g={g} junta={junta} /></g>
      </g>
    </g>
  );
}

function Lado({ g, lado, junta }: { g: Geo; lado: "e" | "d"; junta: (j: string) => any }) {
  // Visto pelo lado esquerdo do robô, ele olha para a direita da tela (espelhado no outro lado).
  const espelho = lado === "d" ? "translate(400 0) scale(-1 1)" : "";
  const perto = lado === "e" ? g.e : g.d, longe = lado === "e" ? g.d : g.e;
  const braco = (b: Geo["e"], l: "e" | "d", classe: string) => (
    <g className={classe} transform={`translate(196,142) rotate(${-b.frontal - 3})`} {...junta("estomago.frente_" + l)}>
      <g {...junta("braco_" + l + ".rotacao")}>
        <path className="rv-casca" d="M-16 12 L16 12 L15 106 L-15 106 Z" />
        <path className="rv-cavidade" d="M-8 30 L8 30 L8 98 L-8 98 Z" />
        <path className="rv-rosca" d={`M-5 40 ${Array.from({ length: 10 }, (_, i) => `L${i % 2 ? -5 : 5} ${44 + i * 5}`).join(" ")}`} />
      </g>
      <g {...junta("estomago.lateral_" + l)}><path className="rv-casca" d="M-20 -18 L20 -18 L22 16 L-20 18 Z" /><path className="rv-costura" d="M-19 -2 L21 -3" /></g>
      <g transform={`translate(0,108) rotate(${-Math.abs(b.cotovelo) * 0.9})`} {...junta("braco_" + l + ".biceps")}>
        <rect className="rv-mecanismo" x={-12} y={-6} width={24} height={10} rx={3} />
        <path className="rv-cilindro" d="M-16 4 Q-18 44 -10 100 L10 100 Q18 44 16 4 Z" />
        <g transform="translate(0,104)" {...junta("braco_" + l + ".punho")}>
          <path className="rv-casca" d="M-7 0 Q-9 20 -6 40 L7 40 Q9 20 7 0 Z" />
          {b.dedos.slice(1).map((d, i) => <rect key={i} className="rv-casca" x={-4 + i * 2.4} y={38} width={4.4} height={Math.max(6, 34 * d)} rx={2.2} />)}
          <rect className="rv-casca" x={5} y={8} width={6} height={Math.max(6, 20 * b.dedos[0])} rx={3} transform="rotate(-24 8 8)" />
        </g>
      </g>
    </g>
  );
  return (
    <g transform={espelho}>
      <path className="rv-assento" d="M136 324 L258 324 L266 366 L130 366 Z" />
      <path className="rv-perna" d="M140 366 L144 470 M256 366 L252 470" />
      {braco(longe, lado === "e" ? "d" : "e", "distante")}
      <g {...junta("estomago.rotacao")}>
        <ellipse className="rv-casca" cx={196} cy={314} rx={42} ry={8} />
        <path className="rv-casca" d="M164 290 L226 290 L224 310 L168 310 Z" />
        <rect className="rv-cinto" x={160} y={281} width={72} height={9} rx={2} />
        <path className="rv-mecanismo" d="M168 208 L228 208 L230 280 L166 280 Z" />
        <path className="rv-casca" d={`M${172 + 8 * (1 - g.giro)} 124 Q196 118 224 126 Q244 150 240 180 L234 208 L170 208 Q164 168 ${172 + 8 * (1 - g.giro)} 124 Z`} />
        <path className="rv-costura" d="M204 132 Q236 150 236 182 M172 180 L236 180" />
        {[0, 1, 2].map((i) => <circle key={i} className="rv-furo" cx={212 + i * 7} cy={192} r={1.8} />)}
        <ellipse className="rv-cupula" cx={226} cy={252} rx={8} ry={24} />
      </g>
      <rect className="rv-cilindro" x={188} y={78} width={16} height={50} rx={3} />
      <rect className="rv-mecanismo" x={184} y={110} width={24} height={5} rx={2.5} />
      <g transform={`rotate(${g.pitch * 1.6} 196 84)`} {...junta("cabeca.pescoco_v")}>
        <g className="cabeca-local" transform="translate(163,4) scale(0.62)">
          {/* Silhueta inteira em perfil: nuca arredondada, topo achatado, testa reta; rosto à direita */}
          <path className="rv-cupula" d="M14 100 C4 74 4 34 22 16 C34 6 52 3 70 6 C88 9 99 22 100 40 L101 92 L90 106 L64 108 L40 106 Z" />
          <path className="rv-costura" d="M22 18 Q50 0 86 14 M24 92 Q14 60 26 30" />
          {/* Faixa do rosto (aberta) na frente */}
          <path className="rv-cavidade" d="M84 30 L100 36 L101 92 L92 104 L82 104 Z" />
          {/* Módulo da têmpora */}
          <rect className="rv-casca" x={40} y={50} width={26} height={34} rx={7} />
          <circle className="rv-parafuso" cx={53} cy={67} r={5.5} />
          <circle className="rv-parafuso-escuro" cx={53} cy={67} r={1.8} />
          {/* Olho, sobrancelha e nariz de perfil */}
          <circle className="rv-globo" cx={92} cy={62} r={10} />
          <g {...junta("cabeca.olho_" + lado + "_h")}><circle className="rv-iris" cx={99} cy={62} r={4.5} /><circle className="rv-pupila" cx={100.5} cy={62} r={2.2} /></g>
          <path className="rv-casca" d="M82 44 L103 46 L103 52 L82 53 Z" />
          <path className="rv-nariz" d="M100 76 L107 82 L100 87 Z" />
          <g className="rv-dentes"><rect x={92} y={93} width={9} height={8} rx={1.5} /></g>
          {/* Dobradiça e mandíbula */}
          <rect className="rv-mecanismo" x={58} y={90} width={9} height={18} rx={2.5} />
          <circle className="rv-parafuso" cx={62.5} cy={97} r={4} />
          <g transform={`translate(0 ${(g.mandibula * 1.1).toFixed(2)})`} {...junta("cabeca.mandibula")}>
            <path className="rv-casca" d="M60 104 L102 102 L101 116 Q94 130 78 130 L64 122 Z" />
            <path className="rv-costura" d="M70 120 Q86 124 98 116" />
            <g className="rv-dentes"><rect x={92} y={103} width={8} height={7} rx={1.5} /></g>
          </g>
        </g>
      </g>
      {braco(perto, lado, "")}
    </g>
  );
}

export function RoboVista(p: Props) {
  const vista = p.vista || "frente";
  const temComandada = Object.keys(p.comandada).length > 0;
  const gc = useMemo(() => geometria(p.comandada, p.faixas), [p.comandada, p.faixas]);
  const ga = useMemo(() => (p.alvo ? geometria(p.alvo, p.faixas) : null), [p.alvo, p.faixas]);
  const diferente = !!p.alvo && Object.entries(p.alvo).some(([k, v]) => p.comandada[k] !== v);
  const junta = (j: string) => ({
    "data-junta": j,
    className: p.selecionada === j ? "junta selecionada" : "junta",
    onClick: p.aoSelecionar ? (e: React.MouseEvent) => { e.stopPropagation(); p.aoSelecionar!(j); } : undefined,
  });
  const nada = () => ({});
  const Figura = ({ g, j }: { g: Geo; j: (x: string) => any }) =>
    vista === "frente" ? <Frente g={g} junta={j} /> : <Lado g={g} lado={vista === "esquerda" ? "e" : "d"} junta={j} />;
  return (
    <svg className={"robo" + (temComandada ? "" : " sem-dado")} viewBox={ZOOM[p.zoom || "todo"][vista]} role="img"
      aria-label={p.rotulo || "Robertron: posição comandada e alvo. Representação, não posição medida."}>
      <Gradientes />
      <g className="comandada" filter="url(#rv-sombra)"><Figura g={gc} j={junta} /></g>
      {ga && diferente && <g className="fantasma" aria-hidden="true"><Figura g={ga} j={nada} /></g>}
      {p.estados && vista === "frente" && !p.zoom && (
        <g className="selos">
          {([["cabeca", 232, 10], ["braco_d", 34, 448], ["braco_e", 282, 448], ["estomago", 262, 236]] as const).map(([m, x, y]) => {
            const e = p.estados![m];
            return e ? <g key={m} className={"selo selo-" + e} transform={`translate(${x},${y})`}>
              <rect width={24 + ROTULO_ESTADO[e].length * 6.3} height={20} rx={10} /><circle className="selo-ponto" cx={11} cy={10} r={3.2} />
              <text x={19} y={14}>{ROTULO_ESTADO[e]}</text>
            </g> : null;
          })}
        </g>
      )}
    </svg>
  );
}

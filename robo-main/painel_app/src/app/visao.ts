/**
 * Visão do robô: opções do detector de objetos (MediaPipe ObjectDetector, EfficientDet-Lite0, 80 classes
 * COCO) e da réplica, criados no motor de visão (Worker), e utilidades para caixas estáveis na tela.
 * Roda no aparelho que está olhando (GPU do PC ou do celular): não pesa no servidor do robô.
 */
/** Detector de objetos (criado no motor de visão, fora da linha principal). */
export const OPCOES_OBJETOS = { maxResults: 25, scoreThreshold: 0.3 };

/**
 * Modelos da réplica (corpo, mãos e rosto), em modo vídeo, para várias pessoas na cena.
 * O rosto só calcula a matriz de orientação se o pescoço entrar na réplica (é a parte que falha
 * com rosto degenerado e só serve para o pescoço).
 */
export function opcoesReplica(comPescoco: boolean) {
  const conf = { minPoseDetectionConfidence: .6, minPosePresenceConfidence: .6, minTrackingConfidence: .6 };
  return {
    pose: { numPoses: 3, ...conf },
    maos: { numHands: 4, minHandDetectionConfidence: .6, minHandPresenceConfidence: .6, minTrackingConfidence: .6 },
    rosto: { numFaces: 3, minFaceDetectionConfidence: .6, minFacePresenceConfidence: .6, minTrackingConfidence: .6,
      outputFaceBlendshapes: true, outputFacialTransformationMatrixes: comPescoco },
  };
}

/** Nomes das classes COCO em português (exibição). */
export const ROTULOS: Record<string, string> = {
  person: "Pessoa", bicycle: "Bicicleta", car: "Carro", motorcycle: "Moto", airplane: "Avião", bus: "Ônibus", train: "Trem",
  truck: "Caminhão", boat: "Barco", "traffic light": "Semáforo", "fire hydrant": "Hidrante", "stop sign": "Placa de pare",
  "parking meter": "Parquímetro", bench: "Banco", bird: "Pássaro", cat: "Gato", dog: "Cachorro", horse: "Cavalo", sheep: "Ovelha",
  cow: "Vaca", elephant: "Elefante", bear: "Urso", zebra: "Zebra", giraffe: "Girafa", backpack: "Mochila", umbrella: "Guarda-chuva",
  handbag: "Bolsa", tie: "Gravata", suitcase: "Mala", frisbee: "Frisbee", skis: "Esquis", snowboard: "Snowboard", "sports ball": "Bola",
  kite: "Pipa", "baseball bat": "Taco", "baseball glove": "Luva", skateboard: "Skate", surfboard: "Prancha", "tennis racket": "Raquete",
  bottle: "Garrafa", "wine glass": "Taça", cup: "Copo", fork: "Garfo", knife: "Faca", spoon: "Colher", bowl: "Tigela", banana: "Banana",
  apple: "Maçã", sandwich: "Sanduíche", orange: "Laranja", broccoli: "Brócolis", carrot: "Cenoura", "hot dog": "Cachorro-quente",
  pizza: "Pizza", donut: "Rosquinha", cake: "Bolo", chair: "Cadeira", couch: "Sofá", "potted plant": "Planta", bed: "Cama",
  "dining table": "Mesa", toilet: "Vaso sanitário", tv: "TV / monitor", laptop: "Notebook", mouse: "Mouse", remote: "Controle remoto",
  keyboard: "Teclado", "cell phone": "Celular", microwave: "Micro-ondas", oven: "Forno", toaster: "Torradeira", sink: "Pia",
  refrigerator: "Geladeira", book: "Livro", clock: "Relógio", vase: "Vaso", scissors: "Tesoura", "teddy bear": "Ursinho",
  "hair drier": "Secador", toothbrush: "Escova de dentes",
};
export const rotulo = (c: string) => ROTULOS[c] || c;

/**
 * Assinatura rápida (FNV-1a) dos bytes do JPEG: o servidor devolve o último quadro recebido mesmo
 * que a câmera tenha parado; quadro igual ao anterior não é imagem nova (nem prova de câmera viva).
 */
export function assinatura(d: Uint8Array) {
  let h = 0x811c9dc5;
  for (let i = 0; i < d.length; i++) { h ^= d[i]; h = Math.imul(h, 0x01000193); }
  return `${d.length}:${h >>> 0}`;
}

/** Pontos a caminho de `b` (t de 0 a 1): suaviza o esqueleto entre um quadro da câmera e outro. */
export function interpolarPontos<T extends { x: number; y: number }>(a: T[] | null | undefined, b: T[], t: number): T[] {
  if (!a || a.length !== b.length || t >= 1) return b;
  const k = Math.max(0, t);
  return b.map((q, i) => ({ ...q, x: a[i].x + (q.x - a[i].x) * k, y: a[i].y + (q.y - a[i].y) * k }));
}

export interface Caixa { x: number; y: number; w: number; h: number }
export interface Item { id: number; classe: string; nome: string; conf: number; caixa: Caixa; visto: number; primeiro: number; quadros: number }

const iou = (a: Caixa, b: Caixa) => {
  const x1 = Math.max(a.x, b.x), y1 = Math.max(a.y, b.y), x2 = Math.min(a.x + a.w, b.x + b.w), y2 = Math.min(a.y + a.h, b.y + b.h);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  return inter / (a.w * a.h + b.w * b.h - inter || 1);
};

/**
 * Rastreador simples: casa as detecções novas com as anteriores (mesma classe, maior sobreposição),
 * suaviza as caixas (sem tremer) e mantém um item por até `retencaoMs` depois de sumir (sem piscar).
 */
export class Rastreador {
  itens: Item[] = [];
  private proximo = 1;
  constructor(public retencaoMs = 450, public suavizacao = 0.55) {}
  atualizar(deteccoes: { classe: string; conf: number; caixa: Caixa }[], agora: number) {
    const livres = new Set(this.itens.map((i) => i.id));
    for (const d of deteccoes.sort((a, b) => b.conf - a.conf)) {
      let melhor: Item | null = null, nota = 0.25;
      for (const it of this.itens) {
        if (!livres.has(it.id) || it.classe !== d.classe) continue;
        const v = iou(it.caixa, d.caixa);
        if (v > nota) { nota = v; melhor = it; }
      }
      if (melhor) {
        livres.delete(melhor.id);
        const k = this.suavizacao, c = melhor.caixa;
        melhor.caixa = { x: c.x + (d.caixa.x - c.x) * k, y: c.y + (d.caixa.y - c.y) * k, w: c.w + (d.caixa.w - c.w) * k, h: c.h + (d.caixa.h - c.h) * k };
        melhor.conf = melhor.conf * 0.6 + d.conf * 0.4; melhor.visto = agora; melhor.quadros++;
      } else {
        this.itens.push({ id: this.proximo++, classe: d.classe, nome: rotulo(d.classe), conf: d.conf, caixa: d.caixa, visto: agora, primeiro: agora, quadros: 1 });
      }
    }
    this.itens = this.itens.filter((i) => agora - i.visto <= this.retencaoMs);
    return this.itens;
  }
  limpar() { this.itens = []; }
}

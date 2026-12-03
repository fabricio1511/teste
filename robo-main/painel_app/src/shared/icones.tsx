/** Ícones de traço (24×24), desenhados para o app. Herdam a cor do texto. */
import type { SVGProps } from "react";

const CAMINHOS = {
  inicio: "M3 10.5 12 3l9 7.5M5.5 9v11h13V9M10 20v-6h4v6",
  controle: "M4 7h10M18 7h2M4 17h4M12 17h8M14 4.5v5M8 14.5v5",
  expressoes: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM8.5 14.5s1.3 2 3.5 2 3.5-2 3.5-2M9 9.5h.01M15 9.5h.01",
  programas: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  biblioteca: "M4 5.5A1.5 1.5 0 0 1 5.5 4H19v14H5.5A1.5 1.5 0 0 0 4 19.5v-14ZM4 19.5A1.5 1.5 0 0 0 5.5 21H19v-3M8 8h7",
  webcam: "M12 15a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM12 11a1 1 0 1 0 0-2 1 1 0 0 0 0 2ZM8 19.5h8M12 15v4.5",
  monitor: "M3 12h4l2.5-6 4 12 2.5-6H21",
  seguranca: "M12 3 4.5 6v5.5c0 4.5 3.2 8.2 7.5 9.5 4.3-1.3 7.5-5 7.5-9.5V6L12 3ZM9 12l2 2 4-4",
  diagnostico: "M14.7 6.3a4 4 0 0 0-5.4 5.3L3.5 17.4a1.4 1.4 0 0 0 2 2l5.8-5.8a4 4 0 0 0 5.3-5.4l-2.4 2.4-2-.6-.6-2 2.4-2.4Z",
  sobre: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 11v5M12 8h.01",
  pausar: "M9 5v14M15 5v14",
  energia: "M12 3v8M6.3 6.8a8 8 0 1 0 11.4 0",
  menu: "M4 7h16M4 12h16M4 17h16",
  fechar: "M6 6l12 12M18 6 6 18",
  recolher: "M15 6l-6 6 6 6",
  expandir: "M9 6l6 6-6 6",
  check: "M5 12.5l4.5 4.5L19 7",
  alerta: "M12 4 2.5 20h19L12 4ZM12 10v4.5M12 17.5h.01",
  erro: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9 9l6 6M15 9l-6 6",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 11v5M12 8h.01",
  wifi: "M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.8 16a5 5 0 0 1 6.4 0M12 19.5h.01",
  raio: "M13 2 4.5 13.5H11L10 22l8.5-11.5H13L13 2Z",
  relogio: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7v5l3 2",
  servidor: "M4 5h16v5H4zM4 14h16v5H4zM7.5 7.5h.01M7.5 16.5h.01",
  chip: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
  baixar: "M12 4v11M7 10.5l5 5 5-5M5 20h14",
  atualizar: "M20 11a8 8 0 0 0-14.6-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.6 4.5L20 16M20 20v-4h-4",
  play: "M7 5v14l11-7L7 5Z",
  camera: "M4 8h3l2-3h6l2 3h3v11H4V8ZM12 16.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z",
  alvo: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  filtro: "M4 5h16l-6 7.5V19l-4 1.5v-8L4 5Z",
  cima: "M12 19V5M6 11l6-6 6 6",
  baixo: "M12 5v14M6 13l6 6 6-6",
  enviar: "M12 20V8M7 12.5l5-5 5 5M5 4h14",
  lixeira: "M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13M10 11v6M14 11v6",
  editar: "M4 20h4L19 9l-4-4L4 16v4ZM13.5 6.5l4 4",
  salvar: "M5 4h11l3 3v13H5V4ZM8 4v5h7V4M8 20v-6h8v6",
  olho: "M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7S2.5 12 2.5 12ZM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  celular: "M8 2.5h8a1.5 1.5 0 0 1 1.5 1.5v16a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 20V4A1.5 1.5 0 0 1 8 2.5ZM11 18h2",
  robo: "M8 4h8M12 4v3M6 7h12v10H6zM9.5 11h.01M14.5 11h.01M9.5 14h5M3 11v3M21 11v3",
} as const;
export type NomeIcone = keyof typeof CAMINHOS;

export function Icone({ nome, tamanho = 18, ...resto }: { nome: NomeIcone; tamanho?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...resto}>
      <path d={CAMINHOS[nome]} />
    </svg>
  );
}

/**
 * Organização do app: telas agrupadas pelo que o operador está fazendo.
 *  Operação → colocar o robô em movimento com segurança.
 *  Visão    → câmera externa e olhos do robô (rastros, réplica).
 *  Estúdio  → criar e revisar movimentos sem enviar nada ao robô.
 *  Sistema  → saúde das placas, celular pareado.
 *  Restrito → limites, calibração e diagnóstico (senha).
 */
import type { NomeIcone } from "./icones";

export type TelaId = "inicio" | "controle" | "expressoes" | "programas" | "biblioteca" | "webcam" | "visao" | "monitoramento" | "celular" | "seguranca" | "diagnostico" | "sobre";
export type GrupoId = "operacao" | "visao" | "estudio" | "sistema" | "restrito";

export const NOME_GRUPO: Record<GrupoId, string> = {
  operacao: "Operação", visao: "Visão", estudio: "Estúdio", sistema: "Sistema", restrito: "Restrito",
};

export interface Tela { id: TelaId; nome: string; icone: NomeIcone; grupo: GrupoId; resumo: string }

export const TELAS: Tela[] = [
  { id: "inicio", nome: "Centro de comando", icone: "inicio", grupo: "operacao", resumo: "Conectar, conferir e liberar" },
  { id: "controle", nome: "Controle", icone: "controle", grupo: "operacao", resumo: "Articulação por articulação" },
  { id: "expressoes", nome: "Expressões", icone: "expressoes", grupo: "operacao", resumo: "16 expressões da cabeça" },
  { id: "programas", nome: "Poses e sequências", icone: "programas", grupo: "operacao", resumo: "Salvar e executar" },
  { id: "webcam", nome: "Webcam", icone: "webcam", grupo: "visao", resumo: "Controle pelo seu corpo" },
  { id: "visao", nome: "Visão do robô", icone: "olho", grupo: "visao", resumo: "Olhos, objetos e réplica" },
  { id: "biblioteca", nome: "Biblioteca", icone: "biblioteca", grupo: "estudio", resumo: "Linha do tempo e simulação" },
  { id: "monitoramento", nome: "Monitoramento", icone: "monitor", grupo: "sistema", resumo: "Latência, Wi-Fi e tensão" },
  { id: "celular", nome: "Celular", icone: "celular", grupo: "sistema", resumo: "Aparelhos pareados" },
  { id: "seguranca", nome: "Segurança", icone: "seguranca", grupo: "restrito", resumo: "Limites e calibração" },
  { id: "diagnostico", nome: "Diagnóstico", icone: "diagnostico", grupo: "restrito", resumo: "Microfone e manutenção" },
  { id: "sobre", nome: "Sobre", icone: "sobre", grupo: "restrito", resumo: "Versões e créditos" },
];

/** Grupo de uma tela pelo ícone do cabeçalho (o componente Pagina só conhece o ícone). */
export const grupoDoIcone = (icone?: NomeIcone) => TELAS.find((t) => t.icone === icone)?.grupo;

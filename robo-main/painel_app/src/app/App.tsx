import { useEffect, useState } from "react";
import { MEMBROS, NOME_MEMBRO } from "../shared/tipos";
import { Avisos, Confirmar } from "./componentes";
import { useAcao, useDados, useSessao, useTelemetria } from "./contexto";
import { Icone } from "./icones";
import { CANAIS, NOME_CANAL, type CanalId, type Nivel } from "./telemetria";
import { Inicio } from "./telas/Inicio";
import { Controle } from "./telas/Controle";
import { Expressoes } from "./telas/Expressoes";
import { Programas } from "./telas/Programas";
import { Biblioteca } from "./telas/Biblioteca";
import { Webcam } from "./telas/Webcam";
import { Visao } from "./telas/Visao";
import { Monitoramento } from "./telas/Monitoramento";
import { Celular } from "./telas/Celular";
import { modoCelular } from "./api";
import { Seguranca } from "./telas/Seguranca";
import { Diagnostico } from "./telas/Diagnostico";
import { Sobre } from "./telas/Sobre";

import { NOME_GRUPO, TELAS as TODAS, type TelaId } from "./navegacao";
export type { TelaId } from "./navegacao";

/** No celular: só o que foi pedido (câmera, expressões, poses) e o fluxo de liberação. */
const DO_CELULAR: TelaId[] = ["inicio", "webcam", "visao", "expressoes", "programas", "sobre"];
const telasVisiveis = () => TODAS.filter((t) => !modoCelular() || DO_CELULAR.includes(t.id)).map((t) => (modoCelular() && t.id === "sobre" ? { ...t, grupo: "sistema" as const } : t));
const telaDoEndereco = (): TelaId => {
  const id = location.hash.replace(/^#\/?/, "") as TelaId;
  return telasVisiveis().some((t) => t.id === id) ? id : "inicio";
};

const ROTULO_NIVEL: Record<Nivel, string> = { ok: "normal", atencao: "atenção", critico: "falha", sem_dado: "sem dado" };
const CURTO: Record<CanalId, string> = { servidor: "Serv", cabeca: "Cab", braco_e: "BrE", braco_d: "BrD", estomago: "Tron" };

/** Saúde de cada canal na barra superior. Clicar abre o Monitoramento. */
function Canais({ irPara }: { irPara: (t: TelaId) => void }) {
  const telemetria = useTelemetria();
  const sessao = useSessao();
  const nivel = (c: CanalId): Nivel => {
    if (c !== "servidor") {
      const e = sessao.estado(c);
      if (e === "falha") return "critico";
      if (e === "incerto") return "atencao";
    }
    return telemetria.nivel(c);
  };
  return (
    <button className="canais" onClick={() => !modoCelular() && irPara("monitoramento")} title={modoCelular() ? "Saúde dos canais" : "Abrir Monitoramento"} aria-label="Saúde dos canais de comunicação.">
      {CANAIS.map((c) => {
        const n = nivel(c);
        return (
          <span key={c} className={"canal nivel-" + n} title={`${NOME_CANAL[c]}: ${ROTULO_NIVEL[n]}`}><i aria-hidden="true" />
            <span className="canal-nome">{NOME_CANAL[c].replace("Braço esquerdo", "Braço E").replace("Braço direito", "Braço D")}</span>
            <span className="canal-curto" aria-hidden="true">{CURTO[c]}</span><span className="sr">{NOME_CANAL[c]}: {ROTULO_NIVEL[n]}</span></span>
        );
      })}
    </button>
  );
}

function BarraFixa({ irPara, abrirMenu }: { irPara: (t: TelaId) => void; abrirMenu(): void }) {
  const sessao = useSessao();
  const { servidorOk, observacao, controle, tomarControle } = useDados();
  const executar = useAcao();
  const celular = modoCelular();
  const outroControla = !!controle?.dono && !controle.voce;
  const [confirmarDesligar, setConfirmarDesligar] = useState(false);
  const [apoiado, setApoiado] = useState(false);
  const ativos = [...sessao.ativos.keys()];
  const restantes = ativos.map((m) => sessao.restante(m)).filter((x): x is number => x !== null);
  const desligaveis = MEMBROS.filter((m) => sessao.podeDesligar(m));
  const t = observacao?.timing;
  const retomada = sessao.retomada;
  return (
    <>
      <header className="barra" aria-label="Estado e parada da sessão">
        <button className="fantasma-botao icone-botao so-celular" aria-label="Abrir menu" onClick={abrirMenu}><Icone nome="menu" tamanho={20} /></button>
        <div className="barra-estado">
          {!servidorOk && <span className="estado estado-falha"><span aria-hidden="true"><Icone nome="erro" tamanho={13} strokeWidth={2.4} /></span>Servidor sem resposta</span>}
          {retomada
            ? <span className="chip-retomada" role="status"><Icone nome="atualizar" tamanho={14} className="girando" />RETOMANDO · {sessao.restanteRetomada()} s</span>
            : sessao.emGrupo
              ? <span className="chip-real" title="Comandos reais estão sendo enviados ao robô">CONTROLE REAL<span className="chip-membros"> · {ativos.map((m) => NOME_MEMBRO[m]).join(", ")}</span></span>
              : <span className="chip-livre">Sem sessão liberada</span>}
          {outroControla && <span className="chip-celular" role="status"><Icone nome={controle!.dono === "pc" ? "servidor" : "celular"} tamanho={14} />
            {controle!.dono === "pc" ? "PC NO CONTROLE" : "CELULAR NO CONTROLE · " + (controle!.nome || "")}</span>}
          <span className="pequeno muted prazo" aria-live="polite">
            {restantes.length ? <><Icone nome="relogio" tamanho={14} /> {Math.min(...restantes)} s</> : sessao.emGrupo ? "Prazo suspenso" : ""}
          </span>
        </div>
        <Canais irPara={irPara} />
        <div className="barra-acoes">
          {!celular && outroControla && controle!.dono === "celular" && (
            <button className="primario" onClick={() => executar(tomarControle, "Controle com o PC. O celular pausa na próxima rodada; libere no Início.")}
              title="O celular deixa de comandar; o PC passa a controlar"><Icone nome="seguranca" /><span>Tomar controle</span></button>)}
          <button className="parar" disabled={!sessao.emGrupo && !retomada}
            onClick={() => executar(() => retomada ? sessao.cancelarRetomada("Retomada cancelada pelo operador.") : sessao.parar())}
            title="Mantém a posição com sinal. Não é parada de emergência."><Icone nome="pausar" /><span>Pausar</span></button>
          {!celular && <button className="desligar" disabled={!desligaveis.length || sessao.gerenciando}
            onClick={() => { setApoiado(false); setConfirmarDesligar(true); }} title="Cancela o PWM: os servos perdem a força"><Icone nome="energia" /><span>Desligar sinais</span></button>}
        </div>
      </header>
      {retomada && (
        <div className="faixa faixa-retomada" role="alert">
          <Icone nome="wifi" tamanho={18} />
          <span><strong>Queda de comunicação.</strong> Reconectando e conferindo a mesma sessão de cada placa. Retoma na posição em que pausou, ou desiste em {sessao.restanteRetomada()} s.</span>
          <button className="compacto" onClick={() => sessao.cancelarRetomada("Retomada cancelada pelo operador.")}>Cancelar retomada</button>
        </div>
      )}
      {celular && controle?.tomado_pelo_pc && !sessao.emGrupo && (
        <div className="faixa" role="status"><Icone nome="servidor" tamanho={18} /><span><strong>O PC tomou o controle.</strong> Este celular só acompanha até o PC pausar e a trava ficar livre.</span></div>
      )}
      {t?.suspended && (
        <div className="faixa faixa-tempo" role="alert">
          <Icone nome="alerta" tamanho={18} />
          <span><strong>Limite de tempo suspenso:</strong> {[!t.connection_timeout && "perda de contato", !t.pwm_timeout && "prazo de habilitação"].filter(Boolean).join(" e ")}. Supervisão presencial obrigatória.</span>
          <button className="compacto" onClick={() => irPara("seguranca")}>Abrir Segurança</button>
        </div>
      )}
      <Confirmar aberto={confirmarDesligar} titulo="Desligar sinais?" confirmar="Desligar sinais" perigo="desligar" podeConfirmar={apoiado}
        aoCancelar={() => setConfirmarDesligar(false)}
        aoConfirmar={() => { setConfirmarDesligar(false); executar(() => sessao.desligar(desligaveis, true)); }}>
        <p>Cancela o PWM de: <strong>{desligaveis.map((m) => NOME_MEMBRO[m]).join(", ")}</strong>. Os servos perdem a força e a carga pode cair.
          Os 5 V continuam ligados.</p>
        <p>Isto não é parada de emergência. A parada de emergência é o corte físico de energia.</p>
        <label className="check"><input type="checkbox" checked={apoiado} onChange={(e) => setApoiado(e.target.checked)} />Estrutura e braços apoiados</label>
      </Confirmar>
    </>
  );
}

function MensagemSessao() {
  const sessao = useSessao();
  const ocupado = sessao.gerenciando || sessao.encerrando;
  return (
    <div className="mensagem-sessao" role="status" aria-live="polite">
      {ocupado ? <span className="anel pequeno-anel" aria-hidden="true" /> : <Icone nome="info" tamanho={15} />}
      <span>{sessao.mensagem}</span>
    </div>
  );
}

export function App() {
  const [tela, setTelaEstado] = useState<TelaId>(telaDoEndereco);
  const TELAS = telasVisiveis();
  const [menuAberto, setMenuAberto] = useState(false);
  const { preferencias, definirPreferencia } = useDados();
  const recolhido = preferencias.trilhoRecolhido;
  const setTela = (t: TelaId) => { setTelaEstado(t); setMenuAberto(false); if (location.hash !== "#/" + t) history.replaceState(null, "", "#/" + t); };
  useEffect(() => { document.title = "Robertron Motion Control"; }, []);
  useEffect(() => {
    const aoMudar = () => setTelaEstado(telaDoEndereco());
    window.addEventListener("hashchange", aoMudar);
    return () => window.removeEventListener("hashchange", aoMudar);
  }, []);
  useEffect(() => {
    if (!menuAberto) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setMenuAberto(false); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [menuAberto]);
  useEffect(() => { document.getElementById("conteudo")?.scrollTo?.(0, 0); window.scrollTo(0, 0); }, [tela]);

  const conteudo: Record<TelaId, JSX.Element> = {
    inicio: <Inicio irPara={setTela} />, controle: <Controle />, expressoes: <Expressoes />, programas: <Programas />,
    biblioteca: <Biblioteca />, webcam: <Webcam />, visao: <Visao />, monitoramento: <Monitoramento />, celular: <Celular />, seguranca: <Seguranca />, diagnostico: <Diagnostico />, sobre: <Sobre />,
  };
  return (
    <div className={"moldura" + (recolhido ? " recolhida" : "") + (menuAberto ? " menu-aberto" : "")}>
      <a className="pular" href="#conteudo" onClick={(e) => { e.preventDefault(); document.getElementById("conteudo")?.focus(); }}>Pular para o conteúdo</a>
      <div className="veu" onClick={() => setMenuAberto(false)} aria-hidden="true" />
      <nav className="trilho" aria-label="Telas">
        <div className="marca-app">
          <span className="logo" aria-hidden="true"><span>R</span></span>
          <div className="marca-texto"><strong>ROBERTRON</strong><small>Motion Control</small></div>
          <button className="fantasma-botao icone-botao so-celular" aria-label="Fechar menu" onClick={() => setMenuAberto(false)}><Icone nome="fechar" /></button>
        </div>
        <ul>
          {TELAS.map((t, i) => (
            <li key={t.id}>
              {TELAS[i - 1]?.grupo !== t.grupo && <div className="grupo-nav"><span>{NOME_GRUPO[t.grupo]}</span></div>}
              <button aria-current={tela === t.id ? "page" : undefined} onClick={() => setTela(t.id)} title={recolhido ? t.nome : undefined}>
                <span className="icone-nav"><Icone nome={t.icone} tamanho={18} /></span>
                <span className="rotulo-nav"><span>{t.nome}</span><small>{t.resumo}</small></span>
              </button>
            </li>
          ))}
        </ul>
        <div className="rodape-trilho">
          <p className="nota-trilho"><Icone nome="seguranca" tamanho={15} /><span>{modoCelular() ? "Celular pareado: o PC sempre pode pausar e tomar o controle." : "Comandos só neste PC ou em celular pareado."} A parada de emergência é o corte físico.</span></p>
          <button className="fantasma-botao recolher so-largo" onClick={() => definirPreferencia("trilhoRecolhido", !recolhido)}
            aria-label={recolhido ? "Expandir menu" : "Recolher menu"} title={recolhido ? "Expandir menu" : "Recolher menu"}>
            <Icone nome={recolhido ? "expandir" : "recolher"} /><span className="rotulo-nav">Recolher</span>
          </button>
        </div>
      </nav>
      <div className="area">
        <BarraFixa irPara={setTela} abrirMenu={() => setMenuAberto(true)} />
        <MensagemSessao />
        <main id="conteudo" tabIndex={-1} key={tela}>{conteudo[tela]}</main>
      </div>
      <Avisos />
    </div>
  );
}

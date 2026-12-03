import { useState } from "react";
import type { MembroId } from "../../shared/tipos";
import { MEMBROS, NOME_MEMBRO } from "../../shared/tipos";
import { Confirmar, Deslizante, Estado, Interruptor, Pagina, PainelRobo, useConfirmacao } from "../componentes";
import { useAcao, useDados, useSessao, useTelemetria } from "../contexto";
import { Icone } from "../icones";
import { nivelLatencia, nivelRssi, nivelTensao, type Nivel } from "../telemetria";
import type { NomeIcone } from "../icones";
import type { TelaId } from "../App";
import { modoCelular } from "../api";

const CONFERENCIA = [
  "Espaço em volta do robô livre de pessoas e objetos",
  "Estrutura, braços e tronco apoiados",
  "Corte físico de energia ao alcance de quem supervisiona",
];

/** Métricas rápidas do canal de um membro (detalhes no Monitoramento). */
function Metricas({ m }: { m: MembroId }) {
  const t = useTelemetria();
  const d = t.canais[m].dispositivo, lat = t.latenciaMedia(m, 5000);
  const conectado = d?.state === "connected";
  const rssi = conectado ? d?.rssi : undefined, mv = conectado ? d?.supply?.current_mv : undefined;
  return (
    <div className="membro-metricas">
      <div className={"metrica nivel-" + nivelLatencia(lat)}><small><Icone nome="relogio" tamanho={11} />Atraso</small><strong>{lat !== undefined ? <>{lat}<span className="unidade">ms</span></> : "—"}</strong></div>
      <div className={"metrica nivel-" + nivelRssi(rssi)}><small><Icone nome="wifi" tamanho={11} />Wi-Fi</small><strong>{Number.isFinite(rssi) ? <>{rssi}<span className="unidade">dBm</span></> : "—"}</strong></div>
      <div className={"metrica nivel-" + nivelTensao(mv, d?.supply?.rail)}><small><Icone nome="raio" tamanho={11} />Tensão</small><strong>{Number.isFinite(mv) ? <>{(mv / 1000).toFixed(2)}<span className="unidade">V</span></> : "—"}</strong></div>
    </div>
  );
}

/** Indicador grande do painel de abertura: número em fonte mono, rótulo curto e LED de nível. */
function Kpi({ rotulo, valor, unidade, nivel, icone }: { rotulo: string; valor: React.ReactNode; unidade?: string; nivel: Nivel; icone: NomeIcone }) {
  return (
    <div className={"kpi nivel-" + nivel}>
      <span className="kpi-icone" aria-hidden="true"><Icone nome={icone} tamanho={16} /></span>
      <small>{rotulo}</small>
      <strong>{valor ?? "—"}{valor !== undefined && valor !== null && unidade && <span className="unidade">{unidade}</span>}</strong>
      <i className="kpi-led" aria-hidden="true" />
    </div>
  );
}

/** Abertura do Centro de comando: estado do robô em uma frase e os números que importam, ao vivo. */
function Abertura() {
  const sessao = useSessao();
  const t = useTelemetria();
  const { servidorOk } = useDados();
  const conectado = (m: MembroId) => sessao.placa(m)?.state === "connected" || t.canais[m].dispositivo?.state === "connected";
  const online = MEMBROS.filter(conectado).length;
  const lats = MEMBROS.map((m) => t.latenciaMedia(m, 5000)).filter((x): x is number => Number.isFinite(x));
  const lat = lats.length ? Math.round(lats.reduce((a, b) => a + b, 0) / lats.length) : undefined;
  const rssis = MEMBROS.filter(conectado).map((m) => t.canais[m].dispositivo?.rssi).filter((x): x is number => Number.isFinite(x));
  const pior = rssis.length ? Math.min(...rssis) : undefined;
  const ativos = [...sessao.ativos.keys()];
  const titulo = !servidorOk ? "Servidor sem resposta" : sessao.retomada ? "Reconectando com segurança" : sessao.emGrupo ? "Controle real ativo"
    : online === MEMBROS.length ? "Pronto para liberar" : online ? "Placas conectando" : "Robô desconectado";
  const frase = sessao.emGrupo ? `Comandando ${ativos.map((m) => NOME_MEMBRO[m]).join(", ")}. Pausar mantém a posição com sinal.`
    : online ? `${online} de ${MEMBROS.length} placas respondendo. Conecte, confira o espaço e libere.`
    : "Ligue as placas e conecte para consultar os quatro membros. Conectar não movimenta.";
  return (
    <section className={"abertura-comando" + (sessao.emGrupo ? " ao-vivo" : "")} aria-label="Resumo do robô">
      <div className="abertura-texto">
        <span className="sobretitulo">Robertron · humanoide de 40 articulações</span>
        <h2>{titulo}</h2>
        <p>{frase}</p>
      </div>
      <div className="kpis">
        <Kpi rotulo="Placas" icone="chip" valor={`${online}/${MEMBROS.length}`} nivel={online === MEMBROS.length ? "ok" : online ? "atencao" : "sem_dado"} />
        <Kpi rotulo="Liberados" icone="play" valor={ativos.length} nivel={ativos.length ? "ok" : "sem_dado"} />
        <Kpi rotulo="Atraso" icone="relogio" valor={lat} unidade="ms" nivel={nivelLatencia(lat)} />
        <Kpi rotulo="Pior Wi-Fi" icone="wifi" valor={pior} unidade="dBm" nivel={nivelRssi(pior)} />
      </div>
    </section>
  );
}

export function Inicio({ irPara }: { irPara: (t: TelaId) => void }) {
  const sessao = useSessao();
  const { observacao, preferencias, definirPreferencia } = useDados();
  const executar = useAcao();
  const [conferidos, setConferidos] = useState<boolean[]>(CONFERENCIA.map(() => false));
  const [escolhidos, setEscolhidos] = useState<Set<MembroId>>(new Set(MEMBROS));
  const [duracao, setDuracao] = useState(60);
  const [velocidade, setVelocidade] = useState(10);
  const [confirmar, setConfirmar] = useState(false);
  const [pedir, dialogo] = useConfirmacao();
  const consultado = MEMBROS.some((m) => sessao.placa(m)?.state === "connected");
  const conferido = conferidos.every(Boolean);
  const passo = sessao.emGrupo ? 4 : conferido && consultado ? 3 : consultado ? 2 : 1;
  const minimo = sessao.velocidadeMinima([...escolhidos]);
  const observado = (m: MembroId) => observacao?.members.find((x) => x.id === m);
  const classeEtapa = (n: number) => "cartao etapa" + (passo === n ? " atual" : passo > n ? " feita" : "");
  const numero = (n: number) => <span className="etapa-numero" aria-hidden="true">{passo > n ? <Icone nome="check" tamanho={16} strokeWidth={2.6} /> : n}</span>;

  return (
    <Pagina titulo="Centro de comando" icone="inicio" descricao="Estado dos quatro membros e o caminho seguro até controlar.">
      <Abertura />
      <ol className="passos" aria-label="Fluxo guiado">
        {["Conectar", "Conferir", "Liberar", "Controlar"].map((n, i) => (
          <li key={n} className={passo === i + 1 ? "atual" : passo > i + 1 ? "feito" : ""} aria-current={passo === i + 1 ? "step" : undefined}>
            <span className="numero">{passo > i + 1 ? <Icone nome="check" tamanho={14} strokeWidth={2.6} /> : i + 1}</span>{n}
          </li>
        ))}
      </ol>

      <div className="grade membros">
        {MEMBROS.map((m) => {
          const o = observado(m), s = sessao.placa(m);
          return (
            <article key={m} className={"cartao membro" + (sessao.ativos.has(m) ? " destaque" : "")}>
              <div className="membro-topo"><h3>{NOME_MEMBRO[m]}</h3><Estado e={sessao.estado(m)} /></div>
              <p className="pequeno" style={{ margin: 0 }}>{sessao.motivo(m)}</p>
              <Metricas m={m} />
              <p className="pequeno muted" style={{ margin: 0 }}>
                {s?.firmware || o?.firmware || "Firmware não consultado"}
                {o?.age_s !== null && o?.age_s !== undefined ? ` · lido há ${o.age_s} s` : ""}
                {sessao.restante(m) !== null ? ` · prazo ${sessao.restante(m)} s` : ""}
              </p>
              <div className="linha">
                <button className="parar compacto" disabled={!sessao.ativos.has(m) && sessao.estado(m) !== "liberado"}
                  onClick={() => executar(() => sessao.pausarMembro(m))}><Icone nome="pausar" tamanho={15} />Pausar</button>
                {!modoCelular() && <button className="desligar compacto" disabled={!sessao.podeDesligar(m)}
                  onClick={async () => {
                    if (await pedir({ titulo: `Desligar sinais de ${NOME_MEMBRO[m]}?`, perigo: "desligar", confirmar: "Desligar sinais", checagem: "Estrutura e braços apoiados",
                      texto: "Cancela o PWM deste membro: os servos perdem a força e a carga pode cair. Os 5 V continuam ligados. Não é parada de emergência." }))
                      executar(() => sessao.desligar([m], true));
                  }}>
                  <Icone nome="energia" tamanho={15} />Desligar sinais</button>}
              </div>
            </article>
          );
        })}
      </div>

      <div className="grade inicio">
        <PainelRobo />
        <div className="grade">
          <section className={classeEtapa(1)}>
            <header>{numero(1)}<div><h2>Conectar</h2><p className="muted pequeno" style={{ margin: 0 }}>Só consulta identidade, firmware e estado. Não movimenta nada.</p></div></header>
            <button className={passo === 1 ? "primario" : ""} disabled={sessao.ocupado || sessao.emGrupo}
              onClick={() => executar(() => sessao.conectar())}>
              {sessao.gerenciando ? <span className="anel pequeno-anel" aria-hidden="true" /> : <Icone nome="link" />}Conectar e consultar os quatro membros</button>
          </section>

          <section className={classeEtapa(2)}>
            <header>{numero(2)}<h2>Conferir</h2></header>
            <div>
              {CONFERENCIA.map((c, i) => (
                <label className="check" key={c}>
                  <input type="checkbox" checked={conferidos[i]} onChange={(e) => setConferidos(conferidos.map((x, j) => (j === i ? e.target.checked : x)))} />{c}
                </label>
              ))}
            </div>
          </section>

          <section className={classeEtapa(3)}>
            <header>{numero(3)}<h2>Liberar</h2></header>
            <p className="aviso"><Icone nome="alerta" />Membro pausado retoma onde parou. Placa recém-ligada vai às posições iniciais configuradas.</p>
            <fieldset className="membros-escolha">
              <legend>Membros</legend>
              {MEMBROS.map((m) => (
                <label className="check" key={m}>
                  <input type="checkbox" checked={escolhidos.has(m)} disabled={sessao.emGrupo}
                    onChange={(e) => { const n = new Set(escolhidos); e.target.checked ? n.add(m) : n.delete(m); setEscolhidos(n); }} />
                  <span>{NOME_MEMBRO[m]} <span className="muted pequeno">· {sessao.motivo(m)}</span></span>
                </label>
              ))}
            </fieldset>
            <div className="opcoes-liberar">
              <label className="campo">Tempo de liberação
                <select value={duracao} onChange={(e) => setDuracao(Number(e.target.value))} disabled={sessao.emGrupo}>
                  {[15, 30, 60, 120, 300].map((s) => <option key={s} value={s}>{s < 60 ? s + " s" : s / 60 + " min"}</option>)}
                </select>
              </label>
              <label className="campo">Velocidade: {velocidade === 0 ? "direta, sem rampa" : Math.max(velocidade, minimo) + " °/s"}
                <Deslizante min={minimo} max={180} step={1} value={Math.max(velocidade, minimo)} disabled={sessao.emGrupo}
                  onChange={(e) => setVelocidade(Number(e.target.value))} />
              </label>
            </div>
            <details className="gaveta">
              <summary>Movimento suave e quedas de conexão</summary>
              <Interruptor marcado={preferencias.rampa} aoMudar={(v) => definirPreferencia("rampa", v)}
                descricao="Cada movimento parte devagar, acelera até a velocidade escolhida e desacelera antes de chegar. Evita trancos e servo travando no meio do caminho. Velocidade 0 (direta) fica sem rampa.">
                Rampa de aceleração</Interruptor>
              {preferencias.rampa && (
                <label className="campo">Aceleração: {preferencias.aceleracao} °/s² {preferencias.aceleracao <= 20 ? "(mais suave)" : preferencias.aceleracao >= 60 ? "(mais rápida)" : ""}
                  <Deslizante min={10} max={120} step={5} value={preferencias.aceleracao} onChange={(e) => definirPreferencia("aceleracao", Number(e.target.value))} /></label>
              )}
              <Interruptor marcado={preferencias.autoRetomar} aoMudar={(v) => definirPreferencia("autoRetomar", v)}
                descricao="Se o Wi-Fi cair e a placa pausar sozinha, reconecta e retoma a mesma sessão na posição em que pausou, por até 8 s. Placa que reiniciou nunca é retomada sozinha.">
                Retomada automática após queda de Wi-Fi</Interruptor>
            </details>
            <button className="primario" disabled={!conferido || !consultado || !escolhidos.size || sessao.ocupado || sessao.emGrupo}
              onClick={() => setConfirmar(true)}><Icone nome="play" />Liberar {escolhidos.size} membro(s)…</button>
            {!conferido && <p className="pequeno muted" style={{ margin: 0 }}>Marque a conferência para liberar.</p>}
          </section>

          <section className={classeEtapa(4)}>
            <header>{numero(4)}<h2>Controlar</h2></header>
            <div className="linha">
              <button className={passo === 4 ? "primario" : ""} onClick={() => irPara("controle")}><Icone nome="controle" />Abrir controle</button>
              <button onClick={() => irPara("expressoes")}><Icone nome="expressoes" />Expressões</button>
              <button onClick={() => irPara("programas")}><Icone nome="programas" />Poses e sequências</button>
              <button onClick={() => irPara("webcam")}><Icone nome="webcam" />Webcam</button>
            </div>
          </section>
        </div>
      </div>

      <Confirmar aberto={confirmar} titulo="Liberar os servos?" confirmar="Liberar agora" aoCancelar={() => setConfirmar(false)}
        aoConfirmar={() => { setConfirmar(false); executar(() => sessao.liberar([...escolhidos], { duracao, velocidade: Math.max(velocidade, minimo), confirmado: true })); }}>
        <p>Todos os membros escolhidos juntos. Tempo: {duracao} s. Velocidade: {velocidade === 0 ? "direta" : Math.max(velocidade, minimo) + " °/s"}.</p>
        <ul className="previa-liberacao">
          {sessao.previaLiberacao([...escolhidos]).map((x) => (
            <li key={x.id} className={x.retoma ? "retoma" : "inicial"}>
              <Icone nome={x.retoma ? "check" : "alerta"} tamanho={15} />
              <strong>{NOME_MEMBRO[x.id]}</strong>
              <span>{x.retoma ? "retoma na posição em que pausou" : "vai às posições iniciais configuradas, de uma vez (sem rampa)"}</span>
            </li>
          ))}
        </ul>
        <ul>{CONFERENCIA.map((c) => <li key={c}>{c}</li>)}</ul>
        <p className="pequeno">Retomada automática após queda: <strong>{preferencias.autoRetomar ? "ligada" : "desligada"}</strong>.</p>
      </Confirmar>
      {dialogo}
    </Pagina>
  );
}

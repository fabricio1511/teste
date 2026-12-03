/**
 * Monitoramento por canal de comunicação: servidor e as quatro placas.
 * Mostra latência, falhas, Wi-Fi, tensão de alimentação, reinícios e eventos, e aponta
 * onde está o problema. Só leitura: nada aqui envia comando às placas.
 */
import { useMemo, useState } from "react";
import type { MembroId } from "../../shared/tipos";
import { MEMBROS, NOME_MEMBRO } from "../../shared/tipos";
import { Interruptor, Linha, Pagina, SeloNivel } from "../componentes";
import { useDados, useSessao, useTelemetria } from "../contexto";
import { Icone, type NomeIcone } from "../icones";
import { textoReset } from "../sessao";
import {
  CANAIS, LIMIARES, NOME_CANAL, nivelLatencia, nivelRssi, nivelTensao, piorNivel,
  type CanalId, type Evento, type Nivel, type Telemetria,
} from "../telemetria";

const JANELAS = [{ ms: 60000, nome: "1 min" }, { ms: 180000, nome: "3 min" }, { ms: 600000, nome: "10 min" }];
const hora = (t: number) => new Date(t).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const duracao = (ms: number | null | undefined) => {
  if (!Number.isFinite(ms)) return "—";
  const s = Math.floor(ms! / 1000);
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
};
const volts = (mv: number | null | undefined) => (Number.isFinite(mv) ? (mv! / 1000).toFixed(2) + " V" : "—");

function baixar(nome: string, conteudo: string, tipo: string) {
  const url = URL.createObjectURL(new Blob([conteudo], { type: tipo }));
  const a = Object.assign(document.createElement("a"), { href: url, download: nome });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Problemas ativos agora, com local e causa provável. */
function problemas(t: Telemetria, estadoMembro: (m: MembroId) => string) {
  const lista: { nivel: Nivel; canal: CanalId | "geral"; texto: string }[] = [];
  const agora = Date.now();
  const s = t.canais.servidor;
  if (s.ultimaFalha && (!s.ultimoOk || s.ultimaFalha.t > s.ultimoOk))
    lista.push({ nivel: "critico", canal: "servidor", texto: "Servidor sem resposta. As placas pausam sozinhas sem contato." });
  const quedas: MembroId[] = [];
  for (const m of MEMBROS) {
    const c = t.canais[m], d = c.dispositivo;
    if (d && d.state !== "connected" && d.state !== "not_checked" && d.state !== "not_configured") {
      quedas.push(m);
      lista.push({ nivel: "critico", canal: m, texto: `${NOME_MEMBRO[m]}: placa sem resposta na rede.` });
    }
    if (d?.state === "connected") {
      if (d.pca_fault) lista.push({ nivel: "critico", canal: m, texto: `${NOME_MEMBRO[m]}: falha da PCA registrada pelo firmware (alimentação ou fios I²C).` });
      else if (d.pca_online === false && d.active) lista.push({ nivel: "critico", canal: m, texto: `${NOME_MEMBRO[m]}: PCA fora de linha com controle ativo.` });
      const nr = nivelRssi(d.rssi);
      if (nr !== "ok" && nr !== "sem_dado") lista.push({ nivel: nr, canal: m, texto: `${NOME_MEMBRO[m]}: sinal Wi-Fi ${nr === "critico" ? "muito fraco" : "fraco"} (${d.rssi} dBm). Aproxime o roteador ou a antena.` });
      const nv = nivelTensao(d.supply?.current_mv, d.supply?.rail);
      if (nv !== "ok" && nv !== "sem_dado") lista.push({ nivel: nv, canal: m, texto: `${NOME_MEMBRO[m]}: tensão ${volts(d.supply.current_mv)} na linha ${d.supply.rail}, abaixo do esperado.` });
      else if (nivelTensao(d.supply?.boot_min_mv, d.supply?.rail) === "critico")
        lista.push({ nivel: "atencao", canal: m, texto: `${NOME_MEMBRO[m]}: a tensão já caiu a ${volts(d.supply.boot_min_mv)} desde que a placa ligou (provável pico de corrente dos servos).` });
      if (Number.isFinite(d.uptime_ms) && d.uptime_ms < 60000 && Number.isInteger(d.reset_reason) && d.reset_reason !== 1)
        lista.push({ nivel: "atencao", canal: m, texto: `${NOME_MEMBRO[m]}: reiniciou há ${duracao(d.uptime_ms)} — ${textoReset(d.reset_reason)}.` });
    }
    const nl = nivelLatencia(t.latenciaMedia(m, 5000));
    if (nl === "critico") lista.push({ nivel: "atencao", canal: m, texto: `${NOME_MEMBRO[m]}: resposta lenta (${t.latenciaMedia(m, 5000)} ms). Perto do limite em que a placa pausa sozinha.` });
    if (estadoMembro(m) === "incerto") lista.push({ nivel: "atencao", canal: m, texto: `${NOME_MEMBRO[m]}: último comando sem confirmação. Consulte de novo e confira o robô.` });
  }
  if (quedas.length >= 2) lista.unshift({ nivel: "critico", canal: "geral", texto: `${quedas.map((m) => NOME_MEMBRO[m]).join(", ")} sem resposta ao mesmo tempo: provável problema comum (roteador/Wi-Fi ou alimentação compartilhada).` });
  const recentes = t.eventos.filter((e) => e.tipo === "reinicio_simultaneo" && agora - e.t < 120000).at(-1);
  if (recentes) lista.unshift({ nivel: "critico", canal: "geral", texto: recentes.texto });
  return lista;
}

function CartaoCanal({ c, janela, agora }: { c: CanalId; janela: number; agora: number }) {
  const t = useTelemetria();
  const sessao = useSessao();
  const e = t.canais[c], d = e.dispositivo, conectado = d?.state === "connected";
  const nivel = c !== "servidor" && sessao.estado(c) === "falha" ? "critico" : t.nivel(c);
  const latAtual = t.latenciaAtual(c), latMedia = t.latenciaMedia(c);
  const rail = d?.supply?.rail ?? d?.last_supply?.rail;
  const lim = rail ? LIMIARES.tensao[rail] : undefined;
  const icone: NomeIcone = c === "servidor" ? "servidor" : "chip";
  const ultimoAlerta = t.eventos.filter((x) => x.canal === c && x.nivel === "critico").at(-1);
  return (
    <article className={"cartao canal-cartao nivel-" + nivel} aria-label={NOME_CANAL[c]}>
      <div className="canal-topo">
        <h3><Icone nome={icone} tamanho={18} />{NOME_CANAL[c]}</h3>
        <SeloNivel nivel={nivel} />
      </div>
      {ultimoAlerta && agora - ultimoAlerta.t < 60000 && (
        <p className="canal-alerta"><Icone nome="alerta" tamanho={15} /><span>{hora(ultimoAlerta.t)} · {ultimoAlerta.texto}</span></p>
      )}
      <div className="membro-metricas">
        <div className={"metrica nivel-" + nivelLatencia(latMedia)}><small>Atraso</small><strong>{latAtual !== undefined ? <>{latAtual}<span className="unidade">ms</span></> : "—"}</strong></div>
        <div className="metrica"><small>Média 10 s</small><strong>{latMedia !== undefined ? <>{latMedia}<span className="unidade">ms</span></> : "—"}</strong></div>
        <div className={"metrica nivel-" + (e.semResposta ? "atencao" : "ok")}><small>Falhas</small><strong>{e.falhas}<span className="muted pequeno"> / {e.pedidos + e.falhas}</span></strong></div>
        {c !== "servidor" && <>
          <div className={"metrica nivel-" + (conectado ? nivelRssi(d.rssi) : "sem_dado")}><small>Wi-Fi</small><strong>{conectado && Number.isFinite(d.rssi) ? <>{d.rssi}<span className="unidade">dBm</span></> : "—"}</strong></div>
          <div className={"metrica nivel-" + (conectado ? nivelTensao(d.supply?.current_mv, rail) : "sem_dado")}><small>Tensão {rail ?? ""}</small><strong>{conectado ? volts(d.supply?.current_mv) : "—"}</strong></div>
          <div className={"metrica nivel-" + (conectado ? nivelTensao(d.supply?.boot_min_mv, rail) : "sem_dado")}><small>Mín. no boot</small><strong>{conectado ? volts(d.supply?.boot_min_mv) : volts(d?.last_supply?.boot_min_mv)}</strong></div>
        </>}
      </div>
      <div className="graficos-canal">
        <div>
          <div className="grafico-rotulo"><span>ATRASO (ms)</span><span>{latAtual ?? "—"}</span></div>
          <Linha pontos={e.latencia} janelaMs={janela} agora={agora} min={0} vaoMinimo={100} rotulo={"Atraso de " + NOME_CANAL[c]} unidade=" ms"
            faixas={[{ de: LIMIARES.latencia.atencao, ate: LIMIARES.latencia.critico, nivel: "atencao" }, { de: LIMIARES.latencia.critico, ate: 1e6, nivel: "critico" }]} />
        </div>
        {c !== "servidor" && <>
          <div>
            <div className="grafico-rotulo"><span>SINAL WI-FI (dBm)</span><span>{conectado && Number.isFinite(d.rssi) ? d.rssi : "—"}</span></div>
            <Linha pontos={e.rssi} janelaMs={janela} agora={agora} min={-95} max={-30} rotulo={"Wi-Fi de " + NOME_CANAL[c]} unidade=" dBm"
              faixas={[{ de: LIMIARES.rssi.critico, ate: LIMIARES.rssi.atencao, nivel: "atencao" }, { de: -200, ate: LIMIARES.rssi.critico, nivel: "critico" }]} />
          </div>
          <div>
            <div className="grafico-rotulo"><span>TENSÃO (mV)</span><span>{conectado && Number.isFinite(d.supply?.current_mv) ? d.supply.current_mv : "—"}</span></div>
            <Linha pontos={e.tensao} janelaMs={janela} agora={agora} vaoMinimo={400} rotulo={"Tensão de " + NOME_CANAL[c]} unidade=" mV"
              faixas={lim ? [{ de: lim.critico, ate: lim.atencao, nivel: "atencao" }, { de: 0, ate: lim.critico, nivel: "critico" }] : undefined} />
          </div>
        </>}
      </div>
      {c !== "servidor" && (
        <ul className="lista pequeno">
          <li><span className="muted">Placa:</span> {d ? (conectado ? "respondendo" : d.state === "unavailable" ? "sem resposta" : d.state) : "não consultada"}
            {d?.firmware ? <span className="muted"> · {d.firmware}</span> : null}</li>
          <li><span className="muted">Ligada há:</span> {conectado ? duracao(d.uptime_ms) : "—"}
            {conectado && Number.isInteger(d.reset_reason) ? <span className="muted"> · último reinício: {textoReset(d.reset_reason)}</span> : null}</li>
          <li><span className="muted">PCA:</span> {!conectado ? "—" : d.pca_fault ? "falha registrada" : d.pca_online === true ? "online" : d.pca_online === false ? "desligada" : "sem informação"}
            <span className="muted"> · controle:</span> {!conectado ? "—" : d.active ? "ativo" : d.paused ? "pausado" + (d.reason && d.reason !== "nenhum" ? ` (${String(d.reason).replaceAll("_", " ")})` : "") : "parado"}</li>
          {d?.previous_boot_supply && <li><span className="muted">Antes do último reinício:</span> mínima {volts(d.previous_boot_supply.boot_min_mv)} ({d.previous_boot_supply.rail})</li>}
          {!conectado || !Number.isFinite(d?.supply?.current_mv) ? <li className="muted">Tensão só aparece em firmwares que enviam a medição de alimentação.</li> : null}
        </ul>
      )}
      {e.ultimaFalha && <p className="pequeno muted" style={{ margin: 0 }}>Última falha: {hora(e.ultimaFalha.t)} · {e.ultimaFalha.texto}</p>}
    </article>
  );
}

export function Monitoramento() {
  const t = useTelemetria();
  const sessao = useSessao();
  const { preferencias, definirPreferencia } = useDados();
  const [janela, setJanela] = useState(180000);
  const [filtroCanal, setFiltroCanal] = useState<CanalId | "geral" | "todos">("todos");
  const [soCriticos, setSoCriticos] = useState(false);
  const agora = Date.now();
  const ativos = useMemo(() => problemas(t, (m) => sessao.estado(m)), [t, t.versao, sessao, sessao.versao]); // eslint-disable-line react-hooks/exhaustive-deps
  const eventos = t.eventos.filter((e) => (filtroCanal === "todos" || e.canal === filtroCanal) && (!soCriticos || e.nivel === "critico")).slice(-150).reverse();
  const conectadas = MEMBROS.filter((m) => t.canais[m].dispositivo?.state === "connected").length;
  const criticos10 = t.eventos.filter((e) => e.nivel === "critico" && agora - e.t < 600000).length;
  const tensoes = MEMBROS.map((m) => ({ m, d: t.canais[m].dispositivo })).filter((x) => x.d?.state === "connected" && Number.isFinite(x.d?.supply?.boot_min_mv));
  const menor = tensoes.sort((a, b) => a.d.supply.boot_min_mv - b.d.supply.boot_min_mv)[0];
  const latServ = t.latenciaMedia("servidor", 10000);
  const nivelGeral = piorNivel(...CANAIS.map((c) => t.nivel(c)));

  const resumo: { icone: NomeIcone; titulo: string; valor: string; nivel: Nivel }[] = [
    { icone: "monitor", titulo: "Situação geral", valor: ativos.length ? `${ativos.length} alerta(s)` : "Sem alertas", nivel: ativos.some((a) => a.nivel === "critico") ? "critico" : ativos.length ? "atencao" : nivelGeral === "sem_dado" ? "sem_dado" : "ok" },
    { icone: "servidor", titulo: "Servidor", valor: latServ !== undefined ? latServ + " ms" : "—", nivel: t.nivel("servidor") },
    { icone: "chip", titulo: "Placas respondendo", valor: `${conectadas} de 4`, nivel: conectadas === 4 ? "ok" : conectadas ? "atencao" : t.monitorOk === null ? "sem_dado" : "critico" },
    { icone: "raio", titulo: "Menor tensão desde o boot", valor: menor ? `${volts(menor.d.supply.boot_min_mv)} · ${NOME_MEMBRO[menor.m as MembroId]}` : "sem medição", nivel: menor ? nivelTensao(menor.d.supply.boot_min_mv, menor.d.supply.rail) : "sem_dado" },
    { icone: "alerta", titulo: "Eventos críticos (10 min)", valor: String(criticos10), nivel: criticos10 ? "critico" : "ok" },
  ];

  return (
    <Pagina titulo="Monitoramento" icone="monitor"
      descricao="Cada canal de comunicação ao vivo: atraso, falhas, Wi-Fi, tensão e reinícios. Só leitura; nada aqui comanda o robô."
      acoes={<>
        <div className="segmentado" role="group" aria-label="Janela dos gráficos">
          {JANELAS.map((j) => <button key={j.ms} aria-pressed={janela === j.ms} onClick={() => setJanela(j.ms)}>{j.nome}</button>)}
        </div>
        <button onClick={() => baixar(`robertron-monitoramento-${new Date().toISOString().slice(0, 19).replaceAll(":", "-")}.csv`, t.exportarCsv(), "text/csv;charset=utf-8")}>
          <Icone nome="baixar" />Eventos (CSV)</button>
        <button onClick={() => baixar(`robertron-monitoramento-${new Date().toISOString().slice(0, 19).replaceAll(":", "-")}.json`, t.exportarJson(), "application/json")}>
          <Icone nome="baixar" />Tudo (JSON)</button>
      </>}>

      <div className="monitor-resumo">
        {resumo.map((r) => (
          <div key={r.titulo} className={"cartao resumo nivel-" + r.nivel}>
            <span className="resumo-icone" aria-hidden="true"><Icone nome={r.icone} tamanho={20} /></span>
            <div><small>{r.titulo}</small><strong>{r.valor}</strong></div>
          </div>
        ))}
      </div>

      {ativos.length > 0 && (
        <section className="cartao" aria-label="Alertas ativos">
          <h2>Alertas agora</h2>
          <ul className="lista">
            {ativos.map((a, i) => (
              <li key={i} className="linha" style={{ flexWrap: "nowrap", alignItems: "flex-start" }}>
                <SeloNivel nivel={a.nivel} texto={a.canal === "geral" ? "Geral" : NOME_CANAL[a.canal]} /><span>{a.texto}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {t.monitorOk === false && <p className="aviso"><Icone nome="alerta" />O servidor não respondeu ao monitor de dispositivos. Wi-Fi, tensão e reinícios ficam sem atualização.</p>}

      <div className="grade canais-monitor">
        {CANAIS.map((c) => <CartaoCanal key={c} c={c} janela={janela} agora={agora} />)}
      </div>

      <div className="grade duas">
        <section className="cartao" aria-label="Linha do tempo">
          <div className="linha entre">
            <h2 style={{ margin: 0 }}>Linha do tempo</h2>
            <div className="filtros">
              <select aria-label="Filtrar por canal" value={filtroCanal} onChange={(e) => setFiltroCanal(e.target.value as any)}>
                <option value="todos">Todos os canais</option>
                {CANAIS.map((c) => <option key={c} value={c}>{NOME_CANAL[c]}</option>)}
                <option value="geral">Geral</option>
              </select>
              <label className="check pequeno"><input type="checkbox" checked={soCriticos} onChange={(e) => setSoCriticos(e.target.checked)} />Só críticos</label>
            </div>
          </div>
          {eventos.length ? (
            <ol className="linha-do-tempo">
              {eventos.map((e: Evento, i) => (
                <li key={e.t + ":" + i} className={"nivel-" + e.nivel}>
                  <time dateTime={new Date(e.t).toISOString()}>{hora(e.t)}</time>
                  <i className="marca" aria-hidden="true" />
                  <span>{e.texto} <span className="origem">· {e.canal === "geral" ? "geral" : NOME_CANAL[e.canal]} · {e.origem === "placa" ? "placa/servidor" : "app"}</span></span>
                </li>
              ))}
            </ol>
          ) : <p className="vazio">Nenhum evento ainda. Quedas, retomadas, reinícios e quedas de tensão aparecem aqui.</p>}
        </section>

        <section className="cartao" aria-label="Configuração">
          <h2>Comportamento em quedas</h2>
          <Interruptor marcado={preferencias.autoRetomar} aoMudar={(v) => definirPreferencia("autoRetomar", v)}
            descricao="Wi-Fi caiu e a placa pausou sozinha: reconecta e retoma a mesma sessão, na posição em que pausou, por até 8 s. Placa que reiniciou nunca é retomada sozinha.">
            Retomada automática após queda de Wi-Fi</Interruptor>
          <Interruptor marcado={preferencias.monitorContinuo} aoMudar={(v) => definirPreferencia("monitorContinuo", v)}
            descricao="Consulta o monitor do servidor a cada 2 s, também fora desta tela, para não perder eventos. Desligado, Wi-Fi e tensão param de atualizar.">
            Monitoramento contínuo</Interruptor>
          <h3 style={{ marginTop: 16 }}>Limiares de destaque</h3>
          <ul className="lista pequeno">
            <li>Atraso: atenção a partir de {LIMIARES.latencia.atencao} ms, crítico a partir de {LIMIARES.latencia.critico} ms (a placa pausa sozinha com cerca de 1 s sem contato).</li>
            <li>Wi-Fi: atenção abaixo de {LIMIARES.rssi.atencao} dBm, crítico abaixo de {LIMIARES.rssi.critico} dBm.</li>
            <li>Tensão 5 V: atenção abaixo de {volts(LIMIARES.tensao["5v"].atencao)}, crítica abaixo de {volts(LIMIARES.tensao["5v"].critico)}. Linha 3,3 V: {volts(LIMIARES.tensao["3v3"].atencao)} e {volts(LIMIARES.tensao["3v3"].critico)}.</li>
            <li className="muted">Os limiares só destacam na tela; não liberam nem bloqueiam movimento. A tensão é medida uma vez por placa, não por servo.</li>
          </ul>
        </section>
      </div>
    </Pagina>
  );
}

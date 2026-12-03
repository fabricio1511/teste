import { useEffect, useState } from "react";
import type { Faixa } from "../../shared/tipos";
import { api, post } from "../api";
import { Pagina, useConfirmacao } from "../componentes";
import { Icone } from "../icones";
import { useAcao, useDados } from "../contexto";

interface Limites { revision: number; members: { id: string; name: string; joints: { id: string; name: string; channel: string; min: number; max: number; rest: number; initial: number; configured: boolean; original_min: number; original_max: number }[] }[] }

export function Seguranca() {
  const { recarregarCatalogo, porId, observacao } = useDados();
  const executar = useAcao();
  const [pedir, dialogo] = useConfirmacao();
  const [autenticado, setAutenticado] = useState(false);
  const [senha, setSenha] = useState("");
  const [tempos, setTempos] = useState<any>(null);
  const [desejo, setDesejo] = useState({ connection_timeout: true, pwm_timeout: true });
  const [supervisao, setSupervisao] = useState(false);
  const [limites, setLimites] = useState<Limites | null>(null);
  const [calib, setCalib] = useState<{ revision: number; joints: Record<string, Faixa> } | null>(null);
  const [edicaoLim, setEdicaoLim] = useState<Record<string, { min?: number; max?: number }>>({});
  const [edicaoCal, setEdicaoCal] = useState<Record<string, Partial<Faixa>>>({});

  const ler = async () => {
    const t = await api("/safety/global");
    setTempos(t); setDesejo({ connection_timeout: t.connection_timeout, pwm_timeout: t.pwm_timeout });
    setLimites(await api("/safety/limits")); setCalib(await api("/calibration")); setAutenticado(true);
  };
  useEffect(() => { ler().catch(() => setAutenticado(false)); }, []);

  const entrar = (e: React.FormEvent) => { e.preventDefault(); executar(async () => {
    try { await post("/calibration/login", { password: senha }); } finally { setSenha(""); }
    await ler();
  }, "Acesso liberado por 10 minutos."); };
  const sair = () => executar(async () => { await post("/calibration/logout"); setAutenticado(false); setTempos(null); setLimites(null); setCalib(null); });
  const aplicarTempos = (restaurar: boolean) => executar(async () => {
    if (!restaurar && !supervisao) throw new Error("Confirme supervisão presencial e corte físico.");
    if (!restaurar && !(await pedir({ titulo: "Aplicar a configuração de tempos?", perigo: "parar", confirmar: "Aplicar em todos",
      texto: "Vale para todos os membros integrados. Desligar limites permite manter o controle sem contato. Não habilita nem retoma movimentos." }))) return;
    const r = await post("/safety/global", { connection_timeout: restaurar || desejo.connection_timeout, pwm_timeout: restaurar || desejo.pwm_timeout, revision: tempos.revision, confirmed: true });
    const pend = Object.entries(r.application || {}).filter(([, v]) => v !== "confirmed");
    await ler();
    if (pend.length) throw new Error("Configuração salva; pendências: " + pend.map(([k, v]) => k + ": " + v).join("; "));
  }, "Configuração de tempos aplicada.");
  const salvarLimites = (membro: string) => executar(async () => {
    const m = limites!.members.find((x) => x.id === membro)!, mud: Record<string, any> = {};
    for (const j of m.joints) for (const k of ["min", "max"] as const) {
      const v = edicaoLim[j.id]?.[k];
      if (v === undefined || v === j[k]) continue;
      if (!Number.isInteger(v) || v < 0 || v > 180) throw new Error("Use ângulos inteiros entre 0 e 180.");
      (mud[j.id] ??= {})[k] = v;
    }
    if (!Object.keys(mud).length) throw new Error("Nenhum limite alterado.");
    setLimites(await api("/safety/limits", { method: "PUT", body: { revision: limites!.revision, joints: mud } }));
    setEdicaoLim({}); await recarregarCatalogo(); setCalib(await api("/calibration"));
  }, "Limites salvos. Nenhum comando enviado; valem na próxima liberação.");
  const salvarCalibracao = () => executar(async () => {
    const mud: Record<string, any> = {};
    for (const [j, campos] of Object.entries(edicaoCal)) for (const [k, v] of Object.entries(campos)) {
      if (v !== (calib!.joints[j] as any)[k]) (mud[j] ??= {})[k] = v;
    }
    if (!Object.keys(mud).length) throw new Error("Nenhum valor alterado.");
    setCalib(await api("/calibration", { method: "PUT", body: { revision: calib!.revision, joints: mud } }));
    setEdicaoCal({}); await recarregarCatalogo();
  }, "Calibração versionada. Nenhum movimento enviado; vale na próxima liberação.");

  const t = observacao?.timing;
  return (
    <Pagina titulo="Segurança" icone="seguranca" descricao="Limites, calibração e tempos. Protegido por senha (10 minutos). Salvar nunca envia comandos ao robô.">
      {t?.suspended && <p className="aviso" role="alert"><Icone nome="alerta" />Há limite de tempo suspenso agora. Restaure quando terminar a supervisão.</p>}
      {!autenticado ? (
        <form className="cartao estreito" onSubmit={entrar}>
          <h2>Área restrita</h2>
          <label className="campo">Senha<input type="password" autoComplete="current-password" maxLength={128} value={senha} onChange={(e) => setSenha(e.target.value)} /></label>
          <button className="primario" disabled={!senha}>Desbloquear por 10 minutos</button>
          <p className="pequeno muted">Cinco tentativas a cada 5 minutos.</p>
        </form>
      ) : (
        <div className="grade">
          <div className="linha"><button onClick={() => executar(ler)}>Recarregar</button><button onClick={sair}>Bloquear acesso</button></div>
          {tempos && (
            <section className="cartao">
              <h2>Tempos gerais (R{tempos.revision})</h2>
              <label className="check"><input type="checkbox" checked={desejo.connection_timeout} onChange={(e) => setDesejo({ ...desejo, connection_timeout: e.target.checked })} />Usar limite por falta de comunicação (contato e Wi-Fi)</label>
              <label className="check"><input type="checkbox" checked={desejo.pwm_timeout} onChange={(e) => setDesejo({ ...desejo, pwm_timeout: e.target.checked })} />Usar prazo de habilitação dos servos</label>
              <label className="check"><input type="checkbox" checked={supervisao} onChange={(e) => setSupervisao(e.target.checked)} />Supervisão presencial e corte físico acessível</label>
              <div className="linha">
                <button className="parar" onClick={() => aplicarTempos(false)}>Aplicar em todos os membros</button>
                <button className="primario" onClick={() => aplicarTempos(true)}>Restaurar todos os tempos</button>
              </div>
              <ul className="lista pequeno">
                {Object.entries(tempos.members || {}).map(([id, m]: [string, any]) => (
                  <li key={id}>{id}: {m.confirmed ? "confirmado" : m.state === "not_integrated" ? "sem controle físico integrado" : "pendente"}{m.firmware ? " · " + m.firmware : ""}</li>
                ))}
              </ul>
            </section>
          )}
          {limites && (
            <section className="cartao">
              <h2>Limites dos servos (R{limites.revision})</h2>
              <p className="pequeno muted">Mínimo e máximo de 0 a 180°. Neutro e inicial ficam iguais e precisam caber na faixa. Valem na próxima liberação.</p>
              {limites.members.map((m) => (
                <details key={m.id} className="gaveta">
                  <summary>{m.name} · {m.joints.length} servos</summary>
                  <div className="rolagem-tabela"><table className="tabela">
                    <thead><tr><th>Articulação</th><th>Canal</th><th>Mín.</th><th>Máx.</th><th>Neutro</th><th>Inicial</th><th>Original</th></tr></thead>
                    <tbody>{m.joints.map((j) => (
                      <tr key={j.id}><td>{j.name}</td><td>{j.channel}</td>
                        {(["min", "max"] as const).map((k) => <td key={k}><input type="number" min={0} max={180} step={1} disabled={!j.configured} aria-label={`${k === "min" ? "Mínimo" : "Máximo"} de ${j.name}`}
                          value={edicaoLim[j.id]?.[k] ?? j[k]} onChange={(e) => setEdicaoLim({ ...edicaoLim, [j.id]: { ...edicaoLim[j.id], [k]: Number(e.target.value) } })} /></td>)}
                        <td>{j.rest}</td><td>{j.initial}</td><td className="muted">{j.original_min}–{j.original_max}</td></tr>
                    ))}</tbody>
                  </table></div>
                  <button className="primario" onClick={() => salvarLimites(m.id)}>Salvar limites de {m.name}</button>
                </details>
              ))}
            </section>
          )}
          {calib && (
            <section className="cartao">
              <h2>Calibração (revisão {calib.revision})</h2>
              <p className="pequeno muted">Pinagem fixa. Para ampliar além da cerca, use os limites acima. Exige o membro com sinais desligados.</p>
              <details className="gaveta">
                <summary>Editar mínimo, máximo, neutro e inicial</summary>
                <div className="rolagem-tabela"><table className="tabela">
                  <thead><tr><th>Articulação</th><th>Mín.</th><th>Máx.</th><th>Neutro</th><th>Inicial</th></tr></thead>
                  <tbody>{Object.entries(calib.joints).map(([j, f]) => (
                    <tr key={j}><td>{porId[j]?.name || j} <span className="muted pequeno">{j.split(".")[0]}</span></td>
                      {(["min", "max", "rest", "initial"] as const).map((k) => <td key={k}><input type="number" min={0} max={180} step={1} aria-label={`${k} de ${porId[j]?.name || j}`}
                        value={(edicaoCal[j]?.[k] ?? f[k]) as number} onChange={(e) => setEdicaoCal({ ...edicaoCal, [j]: { ...edicaoCal[j], [k]: Number(e.target.value) } })} /></td>)}</tr>
                  ))}</tbody>
                </table></div>
                <button className="primario" onClick={salvarCalibracao}>Salvar revisão de calibração</button>
              </details>
            </section>
          )}
        </div>
      )}
      {dialogo}
    </Pagina>
  );
}

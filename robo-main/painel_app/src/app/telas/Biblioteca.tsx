import { useCallback, useEffect, useRef, useState } from "react";
import type { Keyframe, MembroId, Movimento, RegistroMovimento } from "../../shared/tipos";
import { foraDoLimite, MEMBROS, NOME_MEMBRO, poseNoTempo } from "../../shared/tipos";
import { RoboVista } from "../../shared/RoboVista";
import { api, post } from "../api";
import { Deslizante, graus, Pagina } from "../componentes";
import { Icone } from "../icones";
import { useAcao, useDados, useSessao } from "../contexto";

interface Rascunho {
  id: string | null; revision: number | null; name: string; description: string; profile: "smooth" | "linear";
  frames: Keyframe[]; selecionadas: string[];
}
const novo = (): Rascunho => ({ id: null, revision: null, name: "Novo movimento", description: "", profile: "smooth", frames: [], selecionadas: ["cabeca.olho_d_h", "cabeca.olho_e_h"] });

export function Biblioteca() {
  const sessao = useSessao();
  const { porId, juntas, revisaoCalibracao } = useDados();
  const executar = useAcao();
  const [registros, setRegistros] = useState<RegistroMovimento[]>([]);
  const [r, setR] = useState<Rascunho | null>(null);
  const [pose, setPose] = useState<Record<string, number>>({});
  const [tempo, setTempo] = useState(0);
  const [membro, setMembro] = useState<MembroId>("cabeca");
  const [relatorio, setRelatorio] = useState("");
  const [revisoes, setRevisoes] = useState<Record<string, RegistroMovimento[]>>({});
  const [sim, setSim] = useState<{ id: string; inicio: number; duracao: number } | null>(null);
  const [simPose, setSimPose] = useState<Record<string, number> | null>(null);
  const quadro = useRef(0);
  const faixas = sessao.catalogo?.joints || {};

  const carregar = useCallback(() => executar(async () => setRegistros(await api("/movements"))), [executar]);
  useEffect(() => { carregar(); }, [carregar]);
  const neutro = () => Object.fromEntries(Object.entries(faixas).map(([j, f]) => [j, f.rest]));

  const movimento = (x: Rascunho): Movimento => ({ name: x.name, description: x.description, profile: x.profile, calibration_revision: revisaoCalibracao, keyframes: x.frames });
  const abrir = (reg: RegistroMovimento) => {
    const m = reg.movement;
    setR({ id: reg.id, revision: reg.revision, name: m.name, description: m.description, profile: m.profile, frames: m.keyframes, selecionadas: Object.keys(m.keyframes[0].targets) });
    setPose({ ...neutro(), ...m.keyframes[0].targets }); setTempo(m.keyframes.at(-1)!.time_ms + 1000); setRelatorio("");
  };
  const capturar = () => executar(() => {
    if (!r) return;
    if (!Number.isInteger(tempo) || tempo < 0 || tempo > 120000) throw new Error("Tempo inteiro entre 0 e 120000 ms.");
    if (!r.selecionadas.length) throw new Error("Marque pelo menos uma articulação.");
    const alvos = Object.fromEntries(r.selecionadas.map((j) => [j, pose[j]]));
    const frames = [...r.frames.filter((f) => f.time_ms !== tempo), { time_ms: tempo, targets: alvos }].sort((a, b) => a.time_ms - b.time_ms);
    setR({ ...r, frames }); setTempo(Math.min(120000, tempo + 1000));
  });
  const validar = () => executar(async () => {
    const rel = await post("/simulations/validate", { movement: movimento(r!) });
    const pico = Math.max(...Object.values(rel.peaks as Record<string, any>).map((p) => p.velocity_deg_s));
    setRelatorio(`${(rel.duration_ms / 1000).toFixed(1)} s · pico de velocidade ${pico.toFixed(1)} °/s · ${rel.warnings.join(" ")}`);
  });
  const simular = () => executar(async () => {
    const m = movimento(r!);
    await post("/simulations/validate", { movement: m });
    const run = await post("/simulations", { execution: "simulation", movement: m });
    setSim({ id: run.id, inicio: performance.now(), duracao: run.duration_ms });
  });
  useEffect(() => {
    if (!sim || !r) return;
    const m = movimento(r);
    const passo = () => {
      const t = performance.now() - sim.inicio;
      setSimPose({ ...pose, ...poseNoTempo(m, t) });
      if (t < sim.duracao) quadro.current = requestAnimationFrame(passo); else setSim(null);
    };
    quadro.current = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sim]);
  const pararSim = () => executar(async () => { if (sim) await post(`/simulations/${sim.id}/cancel`); setSim(null); });
  const salvar = () => executar(async () => {
    if (r!.id?.startsWith("historico-v56-")) throw new Error("Expressões são editadas na tela Expressões.");
    const reg = await api<RegistroMovimento>(r!.id ? "/movements/" + r!.id : "/movements",
      { method: r!.id ? "PUT" : "POST", body: { movement: movimento(r!), expected_revision: r!.revision } });
    setR({ ...r!, id: reg.id, revision: reg.revision }); await carregar();
  }, "Revisão salva. Salvar nunca executa o movimento.");
  const importar = (arquivo?: File) => arquivo && executar(async () => {
    if (arquivo.size > 262144) throw new Error("Arquivo acima de 256 KiB.");
    await post("/import", JSON.parse(await arquivo.text())); await carregar();
  }, "Importado como movimento novo. Nada foi executado.");
  const verRevisoes = (id: string) => executar(async () => setRevisoes({ ...revisoes, [id]: await api(`/movements/${id}/revisions`) }));
  const carregarRevisao = (id: string, rev: number) => executar(async () => abrir(await api(`/movements/${id}?revision=${rev}`)));

  const foras = (r?.frames || []).flatMap((f, i) => Object.entries(f.targets).flatMap(([j, v]) => {
    const x = foraDoLimite(v, faixas[j]); return x ? [{ i, j, ...x }] : [];
  }));

  return (
    <Pagina titulo="Biblioteca" icone="biblioteca" descricao="Movimentos, linha do tempo, simulação e revisões. Salvar, importar e simular nunca enviam comandos ao robô."
      acoes={<>
        <label className="botao"><Icone nome="enviar" />Importar JSON<input className="sr" type="file" accept="application/json,.json" onChange={(e) => { importar(e.target.files?.[0]); e.target.value = ""; }} /></label>
        <button onClick={carregar}><Icone nome="atualizar" />Atualizar</button>
        <button className="primario" onClick={() => { setR(novo()); setPose(neutro()); setTempo(0); }}><Icone nome="play" />Novo movimento</button>
      </>}>
      {r && (
        <section className="cartao destaque editor-mov">
          <p className="faixa-simulacao">SIMULAÇÃO · nada é enviado ao robô</p>
          <div className="grade editor">
            <div className="palco pequeno-palco">
              <RoboVista faixas={faixas} comandada={simPose || pose} rotulo="Prévia simulada do movimento" />
            </div>
            <div className="grade">
              <div className="linha">
                <label className="campo cresce">Nome<input type="text" maxLength={100} value={r.name} onChange={(e) => setR({ ...r, name: e.target.value })} /></label>
                <label className="campo">Interpolação
                  <select value={r.profile} onChange={(e) => setR({ ...r, profile: e.target.value as Rascunho["profile"] })}>
                    <option value="smooth">Suave</option><option value="linear">Linear</option></select></label>
              </div>
              <label className="campo">Descrição<textarea maxLength={2000} rows={2} value={r.description} onChange={(e) => setR({ ...r, description: e.target.value })} /></label>
              <div className="abas" role="tablist">
                {MEMBROS.map((m) => <button key={m} role="tab" aria-selected={membro === m} onClick={() => setMembro(m)}>{NOME_MEMBRO[m]}</button>)}
              </div>
              <div className="lista-juntas curta">
                {juntas.filter((j) => j.device === membro && j.simulation_enabled).map((j) => {
                  const f = faixas[j.id], marcada = r.selecionadas.includes(j.id);
                  return (
                    <div key={j.id} className="junta-linha">
                      <label className="check"><input type="checkbox" checked={marcada} disabled={r.frames.length > 0}
                        onChange={(e) => setR({ ...r, selecionadas: e.target.checked ? [...r.selecionadas, j.id] : r.selecionadas.filter((x) => x !== j.id) })} />
                        {j.name}<output className="valor">{graus(pose[j.id])}</output></label>
                      <Deslizante aria-label={"Prévia de " + j.name} min={f?.min ?? 0} max={f?.max ?? 180} step={1} value={pose[j.id] ?? f?.rest ?? 90}
                        onChange={(e) => setPose({ ...pose, [j.id]: Number(e.target.value) })} />
                    </div>
                  );
                })}
              </div>
              <div className="linha">
                <label className="campo">Tempo do keyframe (ms)<input type="number" min={0} max={120000} step={100} value={tempo} onChange={(e) => setTempo(Number(e.target.value))} /></label>
                <button onClick={capturar}>＋ Capturar keyframe</button>
              </div>
            </div>
          </div>
          <div className="linha-tempo" aria-label="Linha do tempo">
            {r.frames.map((f, i) => (
              <div key={f.time_ms} className="keyframe">
                <button onClick={() => { setPose({ ...pose, ...f.targets }); setTempo(f.time_ms); }}>{String(i + 1).padStart(2, "0")} · {f.time_ms} ms</button>
                <button className="fantasma-botao" aria-label={"Remover keyframe " + (i + 1)} onClick={() => setR({ ...r, frames: r.frames.filter((_, k) => k !== i) })}>✕</button>
              </div>
            ))}
            {!r.frames.length && <p className="vazio">Comece capturando uma pose em 0 ms.</p>}
          </div>
          {foras.length > 0 && (
            <div className="aviso" role="note">
              <div><strong>Valores fora do limite salvo (dado preservado):</strong>
                <ul>{foras.map((x, k) => <li key={k}>Keyframe {x.i + 1} · {porId[x.j]?.name || x.j}: original {graus(x.original)}, efetivo {graus(x.efetivo)}{r.id?.startsWith("historico-v56-") ? " (a execução limita)" : ""}</li>)}</ul>
              </div>
            </div>
          )}
          <div className="linha">
            <button disabled={r.frames.length < 2} onClick={validar}>Verificar trajetória</button>
            <button className="primario" disabled={r.frames.length < 2 || !!sim} onClick={simular}>▶ Simular</button>
            <button disabled={!sim} onClick={pararSim}>■ Parar simulação</button>
            <button className="primario" disabled={r.frames.length < 2} onClick={salvar}>Salvar revisão</button>
            <button onClick={() => { setR(null); setSimPose(null); }}>Fechar</button>
          </div>
          {relatorio && <p className="muted">{relatorio}</p>}
        </section>
      )}
      <div className="grade cartoes">
        {registros.map((reg) => {
          const m = reg.movement, exp = reg.id.startsWith("historico-v56-");
          return (
            <article key={reg.id} className="cartao">
              <span className="tag">{exp ? "EXPRESSÃO · POSE ATUAL" : "SIMULAÇÃO · R" + reg.revision}</span>
              <h3>{m.name}</h3>
              <p className="pequeno muted">{m.keyframes.length} keyframes · {(m.keyframes.at(-1)!.time_ms / 1000).toFixed(1)} s · {Object.keys(m.keyframes[0].targets).length} articulações</p>
              <div className="linha">
                <button onClick={() => abrir(reg)}>Abrir</button>
                <button onClick={() => executar(async () => { await post(`/movements/${reg.id}/duplicate`); await carregar(); }, "Cópia criada.")}>Duplicar</button>
                <a className="botao" href={`/painel/api/v1/movements/${encodeURIComponent(reg.id)}/export`} download="movimento.json">Exportar JSON</a>
                {!exp && <button onClick={() => verRevisoes(reg.id)}>Revisões</button>}
              </div>
              {revisoes[reg.id] && (
                <select aria-label={"Revisão de " + m.name} defaultValue="" onChange={(e) => e.target.value && carregarRevisao(reg.id, Number(e.target.value))}>
                  <option value="">Carregar revisão…</option>
                  {revisoes[reg.id].map((x) => <option key={x.revision} value={x.revision}>R{x.revision} · {x.created_at}</option>)}
                </select>
              )}
            </article>
          );
        })}
        {!registros.length && <p className="vazio">Biblioteca vazia.</p>}
      </div>
    </Pagina>
  );
}

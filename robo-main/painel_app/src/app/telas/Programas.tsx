import { useState } from "react";
import type { Programa } from "../../shared/tipos";
import { api, modoCelular, post } from "../api";
import { graus, nomeJunta, Pagina, useConfirmacao } from "../componentes";
import { Icone } from "../icones";
import { useAcao, useDados, useSessao } from "../contexto";

export function Programas() {
  const sessao = useSessao();
  const { programas, recarregarProgramas, porId } = useDados();
  const executar = useAcao();
  const [pedir, dialogo] = useConfirmacao();
  const [nomePose, setNomePose] = useState("");
  const [editPose, setEditPose] = useState<string | null>(null);
  const [seq, setSeq] = useState<{ id: string | null; nome: string; passos: string[]; espera: number }>({ id: null, nome: "", passos: [], espera: 500 });
  const [escolha, setEscolha] = useState("");
  const [nomeCaptura, setNomeCaptura] = useState("");
  const poses = programas.filter((p) => p.kind === "pose");
  const sequencias = programas.filter((p) => p.kind === "sequence");
  const pode = sessao.emGrupo && !sessao.execucao && !sessao.camera;
  const nome = (id: string) => poses.find((p) => p.id === id)?.name || "Pose indisponível";

  const salvarPose = () => executar(async () => {
    const alvos = sessao.capturarPose();
    await api("/robot-programs/poses" + (editPose ? "/" + editPose : ""), { method: editPose ? "PUT" : "POST", body: { name: nomePose, targets: alvos } });
    setNomePose(""); setEditPose(null); await recarregarProgramas();
  }, "Pose salva com a posição comandada atual.");
  const capturarPasso = () => executar(async () => {
    if (seq.passos.length >= 100) throw new Error("A sequência já tem 100 passos.");
    const p = await post<Programa>("/robot-programs/poses", { name: nomeCaptura, targets: sessao.capturarPose() });
    setSeq((s) => ({ ...s, passos: [...s.passos, p.id] })); setNomeCaptura(""); await recarregarProgramas();
  });
  const salvarSeq = () => executar(async () => {
    await api("/robot-programs/sequences" + (seq.id ? "/" + seq.id : ""), { method: seq.id ? "PUT" : "POST",
      body: { name: seq.nome, steps: seq.passos, settle_ms: seq.espera } });
    setSeq({ id: null, nome: "", passos: [], espera: 500 }); await recarregarProgramas();
  }, "Sequência salva.");
  /** Antes de mover: mostra quantas articulações andam e os maiores deslocamentos, e pede confirmação. */
  const confirmarExecucao = async (p: Programa) => {
    const primeira = p.kind === "pose" ? p : programas.find((q) => q.id === p.steps?.[0] && q.kind === "pose");
    const mov = primeira ? sessao.previaMovimento(primeira.targets || {}) : [];
    const ok = await pedir({
      titulo: `Executar ${p.kind === "pose" ? "a pose" : "a sequência"} "${p.name}"?`, confirmar: "Executar",
      texto: <>
        <p>{mov.length ? `${mov.length} articulação(ões) vão se mover${p.kind === "sequence" ? " no 1º passo" : ""}. Maiores deslocamentos:`
          : "Nenhuma articulação precisa se mover" + (p.kind === "sequence" ? " no 1º passo." : ".")}</p>
        {mov.length > 0 && <ul>{mov.slice(0, 5).map((m) => (
          <li key={m.junta}>{nomeJunta(m.junta, porId)}: {graus(m.de)} → <strong>{graus(m.para)}</strong>{Number.isNaN(m.delta) ? " (posição atual desconhecida)" : ""}</li>))}</ul>}
        {p.kind === "sequence" && <p className="pequeno">{p.steps?.length || 0} passos, {p.settle_ms ?? 500} ms de pausa após cada pose.</p>}
        <p className="pequeno muted">Todas as articulações saem juntas. Use Pausar no topo para interromper.</p>
      </>,
    });
    if (ok) executar(() => sessao.executarPrograma(p, programas));
  };
  const excluir = async (p: Programa) => {
    if (!(await pedir({ titulo: `Excluir ${p.kind === "pose" ? "a pose" : "a sequência"}?`, perigo: "desligar", confirmar: "Excluir",
      texto: `"${p.name}" será excluída do banco. Não dá para desfazer. Nenhum movimento é enviado.` }))) return;
    executar(async () => {
      await api(`/robot-programs/${p.kind === "pose" ? "poses" : "sequences"}/${encodeURIComponent(p.id)}?confirmed=true`, { method: "DELETE" });
      await recarregarProgramas();
    }, "Excluído.");
  };
  const mover = (i: number, d: number) => setSeq((s) => { const n = [...s.passos]; [n[i], n[i + d]] = [n[i + d], n[i]]; return { ...s, passos: n }; });

  if (modoCelular()) {
    const linha = (p: Programa, detalhe: string) => (
      <li key={p.id} className="linha entre">
        <span><strong>{p.name}</strong> <span className="muted pequeno">· {detalhe}</span></span>
        <button className="primario compacto" disabled={!pode} onClick={() => confirmarExecucao(p)}>
          <Icone nome="play" tamanho={16} />Executar</button>
      </li>
    );
    return (
      <Pagina titulo="Poses e sequências" icone="programas" descricao="Executar as poses e sequências salvas no PC. Cada passo espera os ângulos confirmados pelo firmware. Todas as articulações da pose saem juntas.">
        {!sessao.emGrupo && <p className="aviso info"><Icone nome="info" />Libere os membros no Início para executar.</p>}
        <section className="cartao"><h2>Poses</h2>
          <ul className="lista">{poses.map((p) => linha(p, Object.keys(p.targets || {}).length + " articulações"))}
            {!poses.length && <li className="vazio">Nenhuma pose salva no PC.</li>}</ul></section>
        <section className="cartao"><h2>Sequências</h2>
          <ul className="lista">{sequencias.map((p) => linha(p, (p.steps?.length || 0) + " passos"))}
            {!sequencias.length && <li className="vazio">Nenhuma sequência salva no PC.</li>}</ul></section>
        {sessao.execucao && <p className="aviso" role="status">Executando {sessao.execucao.indice + 1}/{sessao.execucao.poses.length}. Use Pausar no topo para interromper.</p>}
        {dialogo}
      </Pagina>
    );
  }

  return (
    <Pagina titulo="Poses e sequências" icone="programas" descricao="Salvar a posição comandada, ordenar e executar. Cada passo espera os ângulos comandados confirmados pelo firmware. Todas as articulações da pose saem juntas.">
      {!sessao.emGrupo && <p className="aviso info">Executar e capturar exigem membros liberados. Editar e excluir funcionam sem liberar.</p>}
      <div className="grade duas">
        <section className="cartao">
          <h2>Poses</h2>
          <div className="linha">
            <label className="campo cresce">Nome da pose<input type="text" maxLength={100} value={nomePose} onChange={(e) => setNomePose(e.target.value)} /></label>
            <button className="primario" disabled={!pode || !nomePose.trim()} onClick={salvarPose}>{editPose ? "Substituir pela posição atual" : "Salvar posição atual"}</button>
            {editPose && <button onClick={() => { setEditPose(null); setNomePose(""); }}>Nova pose</button>}
          </div>
          <ul className="lista">
            {poses.map((p) => (
              <li key={p.id} className="linha entre">
                <span><strong>{p.name}</strong> <span className="muted pequeno">{Object.keys(p.targets || {}).length} alvos</span></span>
                <span className="linha">
                  <button disabled={!pode} onClick={() => confirmarExecucao(p)}>Executar</button>
                  <button onClick={() => { setEditPose(p.id); setNomePose(p.name); }}>Editar</button>
                  <button className="fantasma-botao" onClick={() => excluir(p)} aria-label={"Excluir " + p.name}>Excluir</button>
                </span>
              </li>
            ))}
            {!poses.length && <li className="vazio">Nenhuma pose salva neste banco.</li>}
          </ul>
        </section>

        <section className="cartao">
          <h2>{seq.id ? "Editar sequência" : "Nova sequência"}</h2>
          <div className="linha">
            <label className="campo cresce">Nome<input type="text" maxLength={100} value={seq.nome} onChange={(e) => setSeq({ ...seq, nome: e.target.value })} /></label>
            <label className="campo">Pausa após cada pose (ms)
              <input type="number" min={0} max={5000} step={100} value={seq.espera} onChange={(e) => setSeq({ ...seq, espera: Math.max(0, Math.min(5000, Number(e.target.value))) })} /></label>
          </div>
          <div className="linha">
            <select aria-label="Pose existente" value={escolha} onChange={(e) => setEscolha(e.target.value)}>
              <option value="">Escolha uma pose…</option>
              {poses.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <button disabled={!escolha || seq.passos.length >= 100} onClick={() => setSeq({ ...seq, passos: [...seq.passos, escolha] })}>Adicionar pose</button>
          </div>
          <div className="linha">
            <input type="text" aria-label="Nome da nova pose capturada" placeholder="Nome da nova pose" maxLength={100} value={nomeCaptura} onChange={(e) => setNomeCaptura(e.target.value)} />
            <button disabled={!pode || !nomeCaptura.trim()} onClick={capturarPasso}>Capturar posição e adicionar</button>
          </div>
          <ol className="lista passos-seq">
            {seq.passos.map((id, i) => (
              <li key={i} className="linha entre">
                <span>{i + 1}. {nome(id)}</span>
                <span className="linha">
                  <button className="icone-botao compacto" aria-label="Mover para cima" title="Mover para cima" disabled={i === 0} onClick={() => mover(i, -1)}><Icone nome="cima" tamanho={16} /></button>
                  <button className="icone-botao compacto" aria-label="Mover para baixo" title="Mover para baixo" disabled={i === seq.passos.length - 1} onClick={() => mover(i, 1)}><Icone nome="baixo" tamanho={16} /></button>
                  <button className="icone-botao compacto fantasma-botao" aria-label="Remover passo" title="Remover passo" onClick={() => setSeq({ ...seq, passos: seq.passos.filter((_, j) => j !== i) })}><Icone nome="lixeira" tamanho={16} /></button>
                </span>
              </li>
            ))}
          </ol>
          <div className="linha">
            <button className="primario" disabled={!seq.nome.trim() || !seq.passos.length} onClick={salvarSeq}>Salvar sequência</button>
            <button onClick={() => setSeq({ id: null, nome: "", passos: [], espera: 500 })}>Nova sequência</button>
          </div>
          <h3>Sequências salvas</h3>
          <ul className="lista">
            {sequencias.map((p) => (
              <li key={p.id} className="linha entre">
                <span><strong>{p.name}</strong> <span className="muted pequeno">{p.steps?.length} passos · {p.settle_ms} ms</span></span>
                <span className="linha">
                  <button disabled={!pode} onClick={() => confirmarExecucao(p)}>Executar</button>
                  <button onClick={() => setSeq({ id: p.id, nome: p.name, passos: [...(p.steps || [])], espera: p.settle_ms ?? 500 })}>Editar</button>
                  <button className="fantasma-botao" onClick={() => excluir(p)} aria-label={"Excluir " + p.name}>Excluir</button>
                </span>
              </li>
            ))}
            {!sequencias.length && <li className="vazio">Nenhuma sequência salva neste banco.</li>}
          </ul>
        </section>
      </div>
      {sessao.execucao && (
        <p className="aviso" role="status">Executando {sessao.execucao.indice + 1}/{sessao.execucao.poses.length}. Use Pausar na barra para interromper.</p>
      )}
      {dialogo}
    </Pagina>
  );
}

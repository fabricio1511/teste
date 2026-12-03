import { useState } from "react";
import type { Expressao } from "../../shared/tipos";
import { api, modoCelular } from "../api";
import { Deslizante, graus, Pagina } from "../componentes";
import { Icone } from "../icones";
import { useAcao, useDados, useSessao } from "../contexto";

export function Expressoes() {
  const sessao = useSessao();
  const { expressoes, porId, recarregarExpressoes, avisar } = useDados();
  const executar = useAcao();
  const [editando, setEditando] = useState<Expressao | null>(null);
  const [alvos, setAlvos] = useState<Record<string, number>>({});
  const [testar, setTestar] = useState(false);
  const cabeca = sessao.ativos.has("cabeca") && !sessao.encerrando;

  const abrir = async (e: Expressao) => {
    await recarregarExpressoes();
    setEditando(e); setAlvos({ ...e.targets }); setTestar(false);
  };
  const mudar = (j: string, v: number) => {
    setAlvos((a) => ({ ...a, [j]: v }));
    if (testar && cabeca) executar(() => sessao.pedir(j, v));
  };
  const salvar = () => executar(async () => {
    await api("/presets/" + editando!.id, { method: "PUT", body: { targets: alvos, checksum: editando!.checksum } });
    await recarregarExpressoes();
    setEditando(null);
  }, "Expressão salva. Nenhum movimento enviado.");

  return (
    <Pagina titulo="Expressões" icone="expressoes" descricao="As 16 expressões da cabeça. Executar exige a cabeça liberada; salvar nunca move o robô.">
      {!cabeca && <p className="aviso info"><Icone nome="info" />Cabeça não liberada: os botões Executar ficam indisponíveis. Use o Início para liberar.</p>}
      <div className="grade cartoes">
        {expressoes.map((e) => (
          <article key={e.id} className="cartao expressao">
            <h3>{e.name}</h3>
            <p className="pequeno muted">{Object.keys(e.targets).length} articulações</p>
            {Object.keys(e.limited).length > 0 && (
              <ul className="limites">
                {Object.entries(e.limited).map(([j, l]) => (
                  <li key={j} className="pequeno"><Icone nome="alerta" tamanho={13} /> {porId[j]?.name || j}: salvo {graus(l.original)}, executa {graus(l.effective)}</li>
                ))}
              </ul>
            )}
            <div className="linha">
              <button className="primario" disabled={!cabeca || !!sessao.execucao} onClick={() => executar(() => sessao.executarExpressao(e.id))}><Icone nome="play" tamanho={16} />Executar</button>
              {!modoCelular() && <button onClick={() => abrir(e)}><Icone nome="editar" tamanho={16} />Editar</button>}
            </div>
          </article>
        ))}
        {!expressoes.length && <p className="vazio">Carregando expressões…</p>}
      </div>

      {editando && (
        <section className="cartao destaque editor-expressao" aria-label={"Editar " + editando.name}>
          <div className="linha entre">
            <h2>Editar: {editando.name}</h2>
            <label className="check"><input type="checkbox" checked={testar} disabled={!cabeca} onChange={(e) => setTestar(e.target.checked)} />
              Testar ajustes no robô (cabeça liberada)</label>
          </div>
          <p className={testar ? "aviso" : "faixa-simulacao"}>{testar ? "Cada ajuste é enviado ao robô." : "PRÉVIA · nada é enviado ao robô"}</p>
          <div className="grade duas">
            {Object.keys(alvos).map((j) => {
              const f = sessao.faixaCatalogo(j);
              return (
                <label key={j} className="campo">{porId[j]?.name || j}: <output>{graus(alvos[j])}</output>
                  <Deslizante min={f?.min ?? 0} max={f?.max ?? 180} step={1} value={alvos[j]} onChange={(e) => mudar(j, Number(e.target.value))}
                    saltoMaximo={testar ? 8 : undefined} aoIgnorar={() => avisar("Salto ignorado no teste: arraste o marcador para mover a cabeça.")} />
                  <span className="pequeno muted">mín {graus(f?.min)} · neutro {graus(f?.rest)} · máx {graus(f?.max)}</span>
                </label>
              );
            })}
          </div>
          <div className="linha">
            <button className="primario" onClick={salvar}>Salvar expressão</button>
            <button onClick={() => setEditando(null)}>Cancelar</button>
          </div>
        </section>
      )}
    </Pagina>
  );
}

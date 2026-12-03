import { useEffect, useRef, useState } from "react";
import type { MembroId } from "../../shared/tipos";
import { MEMBROS, NOME_MEMBRO } from "../../shared/tipos";
import { SENTIDOS_A_CONFIRMAR } from "../../shared/RoboVista";
import { membroDe } from "../sessao";
import { Deslizante, Estado, graus, Pagina, PainelRobo } from "../componentes";
import { useAcao, useDados, useSessao } from "../contexto";
import { Icone } from "../icones";

/** Toque na trilha mais longe que isso do valor atual não move o robô (salto sem querer). */
const SALTO_MAXIMO_TOQUE = 8;

export function Controle() {
  const sessao = useSessao();
  const { juntas, avisar } = useDados();
  const executar = useAcao();
  const [membro, setMembro] = useState<MembroId>("cabeca");
  const [foco, setFoco] = useState<string | null>(null);
  /** Valor sob o dedo enquanto arrasta: a faixa responde na hora, sem esperar a placa. */
  const [arrasto, setArrasto] = useState<Record<string, number>>({});
  const lista = useRef<HTMLDivElement>(null);
  const vivo = sessao.ativos.has(membro) && !sessao.encerrando;
  const bloqueado = !vivo || !!sessao.execucao || !!sessao.camera;

  useEffect(() => {
    if (!foco) return;
    lista.current?.querySelector<HTMLElement>(`[data-linha="${CSS.escape(foco)}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [foco, membro]);
  useEffect(() => { if (bloqueado) setArrasto({}); }, [bloqueado]);

  const selecionar = (j: string) => { setMembro(membroDe(j)); setFoco(j); };
  const doMembro = juntas.filter((j) => j.device === membro && j.simulation_enabled);
  const minimo = sessao.velocidadeMinima();
  const avisoSalto = () => avisar("Salto ignorado: arraste o marcador (tocar na trilha ou Home/End/PageUp/PageDown não movem o robô).");
  const soltar = (id: string) => setArrasto((a) => { const n = { ...a }; delete n[id]; return n; });

  return (
    <Pagina titulo="Controle" icone="controle" descricao="Toque numa articulação do robô ou escolha o membro ao lado. Valores são comandados, não medidos.">
      <div className="grade controle">
        <PainelRobo selecionada={foco} aoSelecionar={selecionar} zoomInicial={null} />
        <section className="cartao lateral" aria-label="Controles do membro">
          <div className="abas" role="tablist" aria-label="Membro">
            {MEMBROS.map((m) => (
              <button key={m} role="tab" aria-selected={membro === m} onClick={() => { setMembro(m); setFoco(null); }}>
                {NOME_MEMBRO[m]}
              </button>
            ))}
          </div>
          <div className="linha entre">
            <Estado e={sessao.estado(membro)} />
            {vivo ? <span className="chip-real">CONTROLE REAL</span>
              : <span className="pequeno muted">{sessao.retomada ? "Retomando após queda de conexão…" : "Libere este membro no Início para mover."}</span>}
          </div>
          {(sessao.execucao || sessao.camera) && vivo && (
            <p className="aviso info pequeno"><Icone nome="info" tamanho={16} />{sessao.camera ? "Controle por câmera ativo: as faixas ficam bloqueadas." : "Executando pose/sequência: aguarde terminar."}</p>
          )}
          <label className="campo">Velocidade geral: {sessao.velocidade === 0 ? "direta, sem rampa (0)" : sessao.velocidade + " °/s"}
            <Deslizante min={minimo} max={180} step={1} value={sessao.velocidade}
              onChange={(e) => executar(() => sessao.definirVelocidade(Number(e.target.value)))} />
          </label>
          <div className="lista-juntas" ref={lista}>
            {doMembro.map((j) => {
              const v = sessao.valores(j.id), f = sessao.faixaCatalogo(j.id);
              const pedido = sessao.pedidos[j.id];
              const valor = arrasto[j.id] ?? pedido ?? v.comandado ?? f?.rest ?? 90;
              const min = v.min ?? f?.min ?? 0, max = v.max ?? f?.max ?? 180;
              const pendente = vivo && Number.isInteger(pedido) && pedido !== v.comandado;
              return (
                <div key={j.id} data-linha={j.id} className={"junta-linha" + (foco === j.id ? " focada" : "")} onClick={() => setFoco(j.id)}>
                  <div className="linha entre">
                    <label htmlFor={"j-" + j.id}><strong>{j.name}</strong> <span className="muted pequeno">{j.physical_channel || j.channel}</span></label>
                    <output className={"valor" + (pendente ? " pendente" : "")} title={pendente ? "Enviado; aguardando a placa confirmar" : "Confirmado pela placa"}>{graus(valor)}</output>
                  </div>
                  <Deslizante id={"j-" + j.id} min={min} max={max} step={1} value={Math.min(max, Math.max(min, valor))} disabled={bloqueado}
                    aria-describedby={"d-" + j.id} saltoMaximo={SALTO_MAXIMO_TOQUE} aoIgnorar={avisoSalto}
                    onFocus={() => setFoco(j.id)}
                    onPointerUp={() => soltar(j.id)} onBlur={() => soltar(j.id)} onKeyUp={() => soltar(j.id)}
                    onChange={(e) => {
                      const n = Number(e.target.value);
                      setArrasto((a) => ({ ...a, [j.id]: n }));
                      executar(() => sessao.pedir(j.id, n));
                    }} />
                  <div id={"d-" + j.id} className="numeros pequeno">
                    <span>mín <b>{graus(min)}</b></span><span>neutro <b>{graus(f?.rest)}</b></span><span>máx <b>{graus(max)}</b></span>
                    <span>comandado <b>{graus(v.comandado)}</b></span><span>alvo <b>{graus(v.alvo)}</b></span>
                    {SENTIDOS_A_CONFIRMAR.has(j.id) && <span className="tag">sentido na ilustração a confirmar</span>}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </Pagina>
  );
}

/**
 * Celular (só no PC): aprova o pareamento de celulares, mostra quem controla o robô e revoga aparelhos.
 * O servidor é quem garante as regras: um controlador por vez, "parar" sempre aceito, o PC toma o
 * controle quando quiser e o celular nunca desliga sinais nem edita.
 */
import { useEffect, useState } from "react";
import { api, post } from "../api";
import { Pagina, SeloNivel, useConfirmacao } from "../componentes";
import { useAcao, useDados } from "../contexto";
import { Icone } from "../icones";

interface Pedido { pedido: string; nome: string; ip: string; restante_s: number }
interface Aparelho { aparelho: string; nome: string; criado: number; expira: number; controlando: boolean }
const hora = (s: number) => new Date(s * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export function Celular() {
  const { controle, tomarControle } = useDados();
  const executar = useAcao();
  const [pedir, dialogo] = useConfirmacao();
  const [pedidos, setPedidos] = useState<Pedido[]>([]);
  const [aparelhos, setAparelhos] = useState<Aparelho[]>([]);
  const [codigos, setCodigos] = useState<Record<string, string>>({});

  const ler = async () => {
    const [p, a] = await Promise.all([api<Pedido[]>("/remote/pair/pending"), api<Aparelho[]>("/remote/devices")]);
    setPedidos(p); setAparelhos(a);
  };
  useEffect(() => { ler().catch(() => {}); const t = setInterval(() => ler().catch(() => {}), 1500); return () => clearInterval(t); }, []);

  const aprovar = (p: Pedido) => executar(async () => {
    await post("/remote/pair/approve", { pedido: p.pedido, codigo: (codigos[p.pedido] || "").trim() });
    setCodigos((c) => ({ ...c, [p.pedido]: "" })); await ler();
  }, `${p.nome} pareado por 8 horas.`);
  const negar = (p: Pedido) => executar(async () => { await post("/remote/pair/deny", { pedido: p.pedido }); await ler(); });
  const revogar = async (a: Aparelho) => {
    if (!(await pedir({ titulo: `Revogar ${a.nome}?`, perigo: "desligar", confirmar: "Revogar",
      texto: "O aparelho perde o acesso na hora; para voltar, precisa parear de novo. Se estiver controlando, os comandos dele param de ser aceitos e as placas pausam sozinhas sem contato." }))) return;
    executar(async () => { await post(`/remote/devices/${encodeURIComponent(a.aparelho)}/revoke`, {}); await ler(); }, "Aparelho revogado.");
  };

  const celularControla = controle?.dono === "celular";
  return (
    <Pagina titulo="Celular" icone="celular" descricao="Parear celulares para controlar pela câmera frontal, expressões e poses. Um controlador por vez; o PC sempre pode pausar e tomar o controle.">
      <div className="grade duas">
        <section className="cartao grade" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>Quem controla agora</h2>
          <div className="linha entre">
            <SeloNivel nivel={controle?.dono ? (celularControla ? "atencao" : "ok") : "sem_dado"}
              texto={controle?.dono ? (celularControla ? `Celular · ${controle.nome}` : "PC do robô") : "Ninguém (livre)"} />
            <button className="primario" disabled={!celularControla} onClick={() => executar(tomarControle, "Controle com o PC. O celular pausa na próxima rodada; libere no Início.")}>
              <Icone nome="seguranca" />Tomar controle</button>
          </div>
          <ul className="lista pequeno">
            <li>Quem manda um comando assume o controle; ele fica livre 4 s depois do último comando.</li>
            <li>Enquanto um controla, o outro só acompanha. "Pausar" é aceito de qualquer um.</li>
            <li>O celular não desliga sinais, não muda segurança e não edita poses ou expressões.</li>
          </ul>
        </section>

        <section className="cartao grade" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>Pedidos de pareamento</h2>
          {!pedidos.length && <p className="vazio">Nenhum pedido. No celular, abra o app Robertron, toque em <strong>Controlar</strong> e peça o pareamento.</p>}
          {pedidos.map((p) => (
            <div key={p.pedido} className="pedido-pareamento">
              <div className="linha entre"><strong>{p.nome}</strong><span className="pequeno muted">{p.ip} · expira em {p.restante_s} s</span></div>
              <label className="campo">Código mostrado no celular
                <input type="text" inputMode="numeric" maxLength={6} autoComplete="off" placeholder="000000" className="codigo-pareamento"
                  value={codigos[p.pedido] || ""} onChange={(e) => setCodigos({ ...codigos, [p.pedido]: e.target.value.replace(/\D/g, "") })} /></label>
              <div className="linha">
                <button className="primario" disabled={(codigos[p.pedido] || "").length !== 6} onClick={() => aprovar(p)}><Icone nome="check" />Aprovar</button>
                <button className="fantasma-botao" onClick={() => negar(p)}>Negar</button>
              </div>
            </div>
          ))}
        </section>
      </div>

      <section className="cartao">
        <h2>Aparelhos pareados</h2>
        {!aparelhos.length ? <p className="vazio">Nenhum aparelho pareado.</p> : (
          <div className="rolagem-tabela"><table className="tabela">
            <thead><tr><th>Aparelho</th><th>Pareado em</th><th>Expira</th><th>Estado</th><th /></tr></thead>
            <tbody>{aparelhos.map((a) => (
              <tr key={a.aparelho}>
                <td><strong>{a.nome}</strong></td><td>{hora(a.criado)}</td><td>{hora(a.expira)}</td>
                <td>{a.controlando ? <SeloNivel nivel="atencao" texto="Controlando" /> : <span className="muted">Acompanhando</span>}</td>
                <td><button className="fantasma-botao compacto" onClick={() => revogar(a)}><Icone nome="lixeira" tamanho={16} />Revogar</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </section>
      {dialogo}
    </Pagina>
  );
}

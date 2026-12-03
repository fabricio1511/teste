import { useEffect, useRef, useState } from "react";
import { MEMBROS, NOME_MEMBRO } from "../../shared/tipos";
import { api, post } from "../api";
import { Estado, Pagina, useConfirmacao } from "../componentes";
import { useAcao, useDados, useSessao } from "../contexto";

export function Diagnostico() {
  const sessao = useSessao();
  const { observacao } = useDados();
  const executar = useAcao();
  const [pedir, dialogo] = useConfirmacao();
  const [status, setStatus] = useState<any>(null);
  const [mic, setMic] = useState<any>(null);
  const [eventos, setEventos] = useState("");
  const [camera, setCamera] = useState(false);
  const [imagem, setImagem] = useState<string | null>(null);
  const [potenciaOff, setPotenciaOff] = useState(false);
  const url = useRef<string | null>(null);

  useEffect(() => {
    const ler = () => { api("/status").then(setStatus).catch(() => {}); api("/microphone/status").then(setMic).catch(() => {}); };
    ler(); const t = setInterval(ler, 2000); return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (!camera) return;
    let vivo = true, ocupado = false;
    const t = setInterval(async () => {
      if (ocupado || document.hidden) return;
      ocupado = true;
      try {
        const r = await fetch("/monitor/camera/esquerda?yolo=1", { cache: "no-store" });
        if (!r.ok) throw new Error();
        const u = URL.createObjectURL(await r.blob());
        if (vivo) { if (url.current) URL.revokeObjectURL(url.current); url.current = u; setImagem(u); }
      } catch { if (vivo) setImagem(null); } finally { ocupado = false; }
    }, 350);
    return () => { vivo = false; clearInterval(t); };
  }, [camera]);

  const h = status?.observed?.health || {}, c = observacao?.cameras?.esquerda;
  const m = mic?.microphone || {}, d = mic?.diagnostic || {};
  const comandoMic = async (acao: string, texto: string) => {
    if (!(await pedir({ titulo: "Microfone da cabeça", texto, confirmar: acao === "parar" ? "Parar" : "Confirmar", perigo: acao === "parar" ? "parar" : undefined }))) return;
    executar(async () => setMic(await post("/microphone/control", { action: acao, boot: m.boot_id, confirmed: true })));
  };
  const cab = sessao.placa("cabeca"), u = cab?.unificado || {};
  return (
    <Pagina titulo="Diagnóstico e manutenção" icone="diagnostico" descricao="Separado do uso comum. Leituras de software, não posição física. Wi-Fi, tensão e reinícios ficam no Monitoramento.">
      <div className="grade duas">
        <section className="cartao">
          <h2>Membros e firmware</h2>
          <div className="rolagem-tabela"><table className="tabela">
            <thead><tr><th>Membro</th><th>Estado</th><th>Firmware</th><th>Última leitura</th></tr></thead>
            <tbody>{MEMBROS.map((id) => {
              const o = observacao?.members.find((x) => x.id === id);
              return <tr key={id}><td>{NOME_MEMBRO[id]}</td><td><Estado e={sessao.estado(id)} /></td><td>{sessao.placa(id)?.firmware || o?.firmware || "—"}</td>
                <td>{o?.age_s !== null && o?.age_s !== undefined ? `há ${o.age_s} s` : "—"}{o?.reason ? ` · ${o.reason}` : ""}</td></tr>;
            })}</tbody>
          </table></div>
          <p className="pequeno muted">Cabeça: Wi-Fi {u.rssi_dbm ?? "—"} dBm · maior ciclo {u.ciclo_max_us === undefined ? "—" : (u.ciclo_max_us / 1000).toFixed(1) + " ms"} · próxima pose {u.proxima_pose_pendente ? "pendente" : "sem pendência"}.</p>
          <button onClick={() => executar(async () => setEventos(JSON.stringify(await api("/hardware/head/events"), null, 2)))}>Consultar histórico da cabeça</button>
          {eventos && <pre className="registro">{eventos}</pre>}
        </section>
        <section className="cartao">
          <h2>Servidor</h2>
          <ul className="lista pequeno">
            <li>FastAPI: {h.status === "ok" ? "respondendo" : "sem observação"}{h.uptime_s !== undefined ? ` · ${Math.floor(h.uptime_s)} s ligado` : ""}</li>
            <li>Qwen/Ollama: {status?.observed?.qwen_busy ? "processando" : "sem inferência"} · {status?.observed?.model || "não sondado"}</li>
            <li>YOLO: {h.yolo_worker_running ? "trabalhando" : "inativo"} · Whisper: {status?.observed?.whisper_loaded ? "carregado" : "não observado"} · Piper: {status?.observed?.piper_loaded ? "carregado" : "não observado"}</li>
            <li>Câmera esquerda: {c?.connected ? `quadro recente (${c.age_s} s)` : "sem quadro recente"}</li>
          </ul>
          <h3>Prévia da câmera</h3>
          <button onClick={() => setCamera(!camera)}>{camera ? "Pausar prévia" : "Abrir prévia"}</button>
          <div className="previa-camera">
            {camera && imagem ? <img src={imagem} alt="Câmera esquerda com recorte do YOLO" /> : <p className="vazio">{camera ? "Sem quadro recente. Imagem antiga não é mostrada como ao vivo." : "Prévia pausada."}</p>}
          </div>
        </section>
        <section className="cartao">
          <h2>Microfone INMP441 da cabeça</h2>
          <p className="pequeno">{m.state !== "connected" ? "Microfone não confirmado. Requer firmware de áudio e consulta." : m.ativo ? "CAPTANDO: " + (m.modo === "diagnostico" ? "teste local sem conversa." : "conversa com Whisper e Qwen.") : `Parado · SCK ${m.bclk_gpio}, WS ${m.ws_gpio}, SD ${m.sd_gpio}.`}</p>
          <meter min={0} max={32768} value={m.ativo ? (d.posts ? d.rms : m.rms || 0) : 0} aria-label="Nível RMS do microfone" />
          <div className="linha">
            <button onClick={() => executar(async () => setMic(await post("/microphone/connect")))}>Consultar microfone</button>
            <button disabled={m.state !== "connected"} onClick={() => comandoMic("diagnostico", "Iniciar teste de captação local? Últimos 10 s só na memória; sem Qwen nem servos.")}>Testar captação</button>
            <button disabled={m.state !== "connected"} onClick={() => comandoMic("conversa", "Enviar o microfone ao fluxo de conversa (Whisper/Qwen/voz no PC)?")}>Ativar conversa</button>
            <button className="parar" disabled={!m.ativo} onClick={() => comandoMic("parar", "Parar a captação?")}>Parar microfone</button>
          </div>
          {d.buffer_bytes > 0 && <audio controls src={"/painel/api/v1/microphone/sample.wav?t=" + d.posts} />}
        </section>
        <section className="cartao">
          <h2>Manutenção da cabeça</h2>
          <p className="aviso">Só com a PCA inteira e todos os servos sem energia. Não conecte USB junto com a fonte.</p>
          <label className="check"><input type="checkbox" checked={potenciaOff} onChange={(e) => setPotenciaOff(e.target.checked)} />PCA inteira e servos sem energia</label>
          <button disabled={!potenciaOff || cab?.state !== "connected"} onClick={async () => { if (await pedir({ titulo: "Preparar manutenção da cabeça?", perigo: "desligar", confirmar: "Preparar manutenção", checagem: "PCA inteira e servos sem energia", texto: "A cabeça entra em manutenção com a potência desligada. Não conecte USB junto com a fonte." })) executar(() => sessao.manutencaoCabeca(true)); }}>
            Preparar manutenção com potência desligada</button>
        </section>
      </div>
      {dialogo}
    </Pagina>
  );
}

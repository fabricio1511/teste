import { Pagina } from "../componentes";

export const VERSAO = "1.0.0";

export function Sobre() {
  return (
    <Pagina titulo="Sobre" icone="sobre">
      <section className="cartao estreito sobre">
        <span className="logo grande" aria-hidden="true">R</span>
        <h2>Robertron Motion Control</h2>
        <p>Controle de movimentos do robô Robertron.</p>
        <p className="muted">Versão {VERSAO}</p>
        <p>Robô humanoide de meio corpo, impresso em 3D, com 40 articulações: cabeça (18), tronco (6), braço esquerdo (8) e braço direito (8).</p>
        <p>Trabalho de Conclusão de Curso da equipe HeadTech · SENAI Roberto Simonsen.</p>
        <h3>Segurança</h3>
        <ul>
          <li>Os valores mostrados são a posição comandada pelo firmware, não a posição medida.</li>
          <li>Pausar mantém a posição com sinal. Desligar sinais cancela o PWM e a carga pode cair.</li>
          <li>Nenhum botão do software é parada de emergência: use o corte físico.</li>
          <li>O painel anterior continua em <a href="/painel">/painel</a>.</li>
        </ul>
      </section>
    </Pagina>
  );
}

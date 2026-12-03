"use strict";
// Casca do app no celular. Não tem comandos: o controle vem do servidor do robô a cada abertura
// (atualiza sozinho quando o PC é atualizado) e roda nesta página local, onde a câmera é permitida.
const servidor = window.ROBERTRON_SERVIDOR;
const estado = document.getElementById("estado");
const tentar = document.getElementById("tentar");
const acoes = document.getElementById("acoes");
document.getElementById("endereco").textContent = "Servidor: " + servidor;

async function procurar() {
  tentar.hidden = true; acoes.hidden = true;
  estado.textContent = "Procurando o servidor na rede local…";
  const c = new AbortController();
  const prazo = setTimeout(() => c.abort(), 5000);
  try {
    const r = await fetch(servidor + "/painel/api/v1/remote/status", { cache: "no-store", credentials: "omit", signal: c.signal });
    if (!r.ok || typeof (await r.json()).autorizado !== "boolean") throw new Error("Servidor incompatível");
    estado.textContent = "Servidor encontrado.";
    acoes.hidden = false;
  } catch {
    estado.textContent = "Servidor não encontrado. Confira se o celular está no Wi-Fi do robô (sem dados móveis) e se o servidor está ligado.";
    tentar.hidden = false;
  } finally { clearTimeout(prazo); }
}

async function controlar() {
  acoes.hidden = true; tentar.hidden = true;
  const adicionados = [];
  const controle = new AbortController();
  const prazo = setTimeout(() => controle.abort(), 10000);
  estado.textContent = "Carregando o controle do servidor…";
  try {
    const base = servidor + "/painel/celular/";
    const r = await fetch(base, { cache: "no-store", credentials: "omit", signal: controle.signal });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    const css = [...doc.querySelectorAll('link[rel="stylesheet"]')].map((l) => new URL(l.getAttribute("href"), base).href);
    const js = [...doc.querySelectorAll('script[type="module"]')].map((s) => new URL(s.getAttribute("src"), base).href);
    // Só arquivos do próprio servidor do robô.
    if (!js.length || [...css, ...js].some((u) => !u.startsWith(servidor + "/painel/celular/assets/"))) throw new Error("conteúdo inesperado");
    for (const href of css) {
      const l = document.createElement("link"); l.rel = "stylesheet"; l.crossOrigin = "anonymous"; l.href = href;
      adicionados.push(l); document.head.appendChild(l);
    }
    for (const src of js) {
      await new Promise((resolve, reject) => {
        const s = document.createElement("script"); s.type = "module"; s.crossOrigin = "anonymous"; s.src = src;
        s.onload = resolve; s.onerror = () => reject(new Error("falha no módulo do painel"));
        adicionados.push(s); document.body.appendChild(s);
      });
    }
    document.getElementById("casca").remove();
    document.body.className = "app";
  } catch (e) {
    for (const el of adicionados) el.remove();
    estado.textContent = "Não foi possível carregar o controle (" + e.message + "). Confira se o PC está atualizado.";
    tentar.hidden = false;
  } finally { clearTimeout(prazo); }
}

tentar.addEventListener("click", procurar);
document.getElementById("controlar").addEventListener("click", controlar);
document.getElementById("acompanhar").addEventListener("click", () => location.replace(servidor + "/painel/acompanhar"));
procurar();

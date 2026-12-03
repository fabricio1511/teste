"use strict";
/**
 * Regras puras do app Windows (testáveis sem Electron).
 * O endereço é só de rede local: http, IPv4 privado ou localhost, sem caminho, usuário ou consulta.
 */
const fs = require("node:fs");
const path = require("node:path");

const PORTA_PADRAO = 3000;

function privado(ip) {
  const p = ip.split(".").map(Number);
  if (p.length !== 4 || p.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return false;
  if (p[3] === 0 || p[3] === 255) return false;
  return p[0] === 10 || p[0] === 127 || (p[0] === 192 && p[1] === 168) || (p[0] === 172 && p[1] >= 16 && p[1] <= 31);
}

/** Devolve a origem normalizada ("http://ip:porta") ou lança um erro explicando o motivo. */
function validarEndereco(texto) {
  let bruto = String(texto || "").trim();
  if (!bruto) throw new Error("Informe o endereço do servidor do robô.");
  if (!/^[a-z]+:\/\//i.test(bruto)) bruto = "http://" + bruto;
  let u;
  try { u = new URL(bruto); } catch { throw new Error("Endereço inválido. Exemplo: 192.168.3.10:3000"); }
  if (u.protocol !== "http:") throw new Error("Use http na rede local do robô.");
  if (u.username || u.password || u.search || u.hash || (u.pathname && u.pathname !== "/" && !/^\/painel(\/app)?\/?$/.test(u.pathname)))
    throw new Error("Informe só o IP e a porta, sem caminho.");
  const host = u.hostname === "localhost" ? "127.0.0.1" : u.hostname;
  if (!privado(host)) throw new Error("O servidor precisa estar na rede local (IP privado) ou neste PC.");
  const porta = u.port ? Number(u.port) : PORTA_PADRAO;
  if (!Number.isInteger(porta) || porta < 1 || porta > 65535) throw new Error("Porta inválida.");
  return `http://${host}:${porta}`;
}

/** Só a própria origem e só o painel; o resto é bloqueado. */
function navegacaoPermitida(origem, destino) {
  try {
    const d = new URL(destino);
    return d.origin === origem && (d.pathname === "/painel" || d.pathname.startsWith("/painel/") || d.pathname.startsWith("/monitor"));
  } catch { return false; }
}

/** Câmera só para o servidor configurado e só vídeo. Microfone, localização etc. negados. */
function permissaoPermitida(origem, permissao, detalhes = {}) {
  if (permissao !== "media") return false;
  const deOnde = detalhes.requestingUrl || detalhes.securityOrigin || "";
  let o;
  try { o = new URL(deOnde).origin; } catch { return false; }
  const tipos = detalhes.mediaTypes || [];
  return o === origem && tipos.length > 0 && tipos.every((t) => t === "video");
}

function lerConfiguracao(pasta) {
  try {
    const dados = JSON.parse(fs.readFileSync(path.join(pasta, "configuracao.json"), "utf8"));
    return { servidor: validarEndereco(dados.servidor) };
  } catch { return null; }
}

function salvarConfiguracao(pasta, servidor) {
  const origem = validarEndereco(servidor);
  fs.mkdirSync(pasta, { recursive: true });
  fs.writeFileSync(path.join(pasta, "configuracao.json"), JSON.stringify({ servidor: origem }, null, 2), "utf8");
  return origem;
}

/** Confere que é o servidor do Robertron (rota de leitura, sem efeito no robô). */
async function testarServidor(origem, buscar = fetch, prazoMs = 4000) {
  const controle = new AbortController();
  const t = setTimeout(() => controle.abort(), prazoMs);
  try {
    const r = await buscar(origem + "/painel/api/v1/observe", { signal: controle.signal, cache: "no-store" });
    if (!r.ok) return { ok: false, mensagem: `O servidor respondeu HTTP ${r.status}. Ele tem a versão nova do painel?` };
    const d = await r.json();
    if (!Array.isArray(d.members) || d.members.length !== 4 || typeof d.timing !== "object")
      return { ok: false, mensagem: "Respondeu, mas não parece o servidor do Robertron." };
    const app = await buscar(origem + "/painel/app", { signal: controle.signal, cache: "no-store" });
    if (!app.ok) return { ok: false, mensagem: "O servidor não tem o Robertron Motion Control compilado (/painel/app)." };
    return { ok: true, mensagem: "Servidor do Robertron encontrado. " + d.members.map((m) => `${m.name}: ${m.state}`).join(" · ") };
  } catch (e) {
    return { ok: false, mensagem: e.name === "AbortError" ? "Sem resposta em 4 s. Confira o IP, a porta e se o servidor está ligado." : "Não foi possível conectar: " + e.message };
  } finally { clearTimeout(t); }
}

module.exports = { validarEndereco, navegacaoPermitida, permissaoPermitida, lerConfiguracao, salvarConfiguracao, testarServidor, PORTA_PADRAO };

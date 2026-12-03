"use strict";
const test = require("node:test");
const assert = require("node:assert");
const os = require("node:os");
const fs = require("node:fs");
const path = require("node:path");
const c = require("../configuracao.cjs");

test("endereço: só rede local, http, sem caminho", () => {
  assert.equal(c.validarEndereco("192.168.3.10"), "http://192.168.3.10:3000");
  assert.equal(c.validarEndereco("http://192.168.3.10:3000/painel/app"), "http://192.168.3.10:3000");
  assert.equal(c.validarEndereco("localhost:3100"), "http://127.0.0.1:3100");
  for (const ruim of ["", "8.8.8.8", "https://192.168.3.10", "http://exemplo.com", "192.168.3.10/admin", "http://u:p@192.168.3.10",
    "192.168.3.255", "192.168.3.10:99999", "file:///c:/x", "javascript:alert(1)", "192.168.3.10?x=1"])
    assert.throws(() => c.validarEndereco(ruim), undefined, ruim);
});

test("navegação: só o painel do servidor configurado", () => {
  const o = "http://192.168.3.10:3000";
  assert.ok(c.navegacaoPermitida(o, o + "/painel/app"));
  assert.ok(c.navegacaoPermitida(o, o + "/painel"));
  for (const ruim of ["http://192.168.3.11:3000/painel/app", o + "/docs", o + "/limpar_memoria", "https://exemplo.com", "file:///c:/x", "not a url"])
    assert.equal(c.navegacaoPermitida(o, ruim), false, ruim);
});

test("permissões: só câmera de vídeo do servidor", () => {
  const o = "http://192.168.3.10:3000";
  assert.ok(c.permissaoPermitida(o, "media", { requestingUrl: o + "/painel/app", mediaTypes: ["video"] }));
  assert.equal(c.permissaoPermitida(o, "media", { requestingUrl: o + "/painel/app", mediaTypes: ["audio"] }), false);
  assert.equal(c.permissaoPermitida(o, "media", { requestingUrl: o + "/painel/app", mediaTypes: ["video", "audio"] }), false);
  assert.equal(c.permissaoPermitida(o, "media", { requestingUrl: "http://192.168.3.66:3000/x", mediaTypes: ["video"] }), false);
  for (const p of ["geolocation", "notifications", "clipboard-read", "openExternal", "serial"])
    assert.equal(c.permissaoPermitida(o, p, { requestingUrl: o }), false, p);
});

test("configuração salva e relida; arquivo inválido é ignorado", () => {
  const pasta = fs.mkdtempSync(path.join(os.tmpdir(), "rmc-"));
  assert.equal(c.lerConfiguracao(pasta), null);
  c.salvarConfiguracao(pasta, "192.168.3.10:3000");
  assert.deepEqual(c.lerConfiguracao(pasta), { servidor: "http://192.168.3.10:3000" });
  fs.writeFileSync(path.join(pasta, "configuracao.json"), '{"servidor":"http://8.8.8.8"}');
  assert.equal(c.lerConfiguracao(pasta), null);
});

test("teste de conexão reconhece o servidor do Robertron e explica falhas", async () => {
  const resp = (ok, corpo, status = 200) => ({ ok, status, json: async () => corpo });
  const bom = async (url) => url.endsWith("/observe")
    ? resp(true, { timing: {}, members: [1, 2, 3, 4].map((i) => ({ name: "M" + i, state: "desconectado" })) }) : resp(true, {});
  assert.equal((await c.testarServidor("http://127.0.0.1:3000", bom)).ok, true);
  assert.equal((await c.testarServidor("http://127.0.0.1:3000", async () => resp(false, {}, 404))).ok, false);
  assert.equal((await c.testarServidor("http://127.0.0.1:3000", async () => resp(true, { foo: 1 }))).ok, false);
  const lento = (_u, o) => new Promise((_, rej) => o.signal.addEventListener("abort", () => rej(Object.assign(new Error("x"), { name: "AbortError" }))));
  assert.match((await c.testarServidor("http://127.0.0.1:3000", lento, 50)).mensagem, /Sem resposta/);
});

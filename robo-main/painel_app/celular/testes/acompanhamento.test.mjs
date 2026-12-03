import test from "node:test";
import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { validar, seguranca, configCapacitor } from "../gerar_apk.mjs";

const AQUI = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

test("endereço do APK: só IP privado da rede local", () => {
  assert.equal(validar("192.168.3.10:3000").origem, "http://192.168.3.10:3000");
  assert.equal(validar("10.0.0.5").origem, "http://10.0.0.5:3000");
  for (const ruim of ["8.8.8.8:3000", "exemplo.com", "192.168.3.255", "192.168.3.10:70000", "", "http://192.168.3.10"])
    assert.throws(() => validar(ruim), undefined, ruim);
});

test("HTTP sem criptografia liberado só para o servidor", () => {
  const xml = seguranca("192.168.3.10");
  assert.match(xml, /<base-config cleartextTrafficPermitted="false"/);
  assert.equal((xml.match(/<domain /g) || []).length, 1);
  assert.match(xml, /includeSubdomains="false">192\.168\.3\.10</);
  const c = configCapacitor("192.168.3.10");
  assert.deepEqual(c.server.allowNavigation, ["192.168.3.10"]);
  assert.equal(c.android.allowMixedContent, false);
  // Página inicial em http: senão o fetch para http://IP:3000 é bloqueado como conteúdo misto.
  assert.equal(c.server.androidScheme, "http");
  assert.equal(c.android.webContentsDebuggingEnabled, false);
});

test("a casca do app não tem comandos (o controle vem do servidor, com pareamento)", () => {
  const arquivos = ["www/index.html", "www/inicio.js", "www/config.js"].filter((f) => fs.existsSync(path.join(AQUI, f)));
  const texto = arquivos.map((f) => fs.readFileSync(path.join(AQUI, f), "utf8")).join("\n");
  for (const proibido of [/method\s*:\s*["'](POST|PUT|DELETE)/i, /X-Painel-CSRF/, /habilitar|desabilitar_pwm|\/control|\/unified|\/execute|\/session/])
    assert.doesNotMatch(texto, proibido);
  assert.match(texto, /\/painel\/acompanhar/);
});

test("manifesto gerado pede só INTERNET e CAMERA e aponta a configuração de rede", { skip: !fs.existsSync(path.join(AQUI, "android")) }, () => {
  const m = fs.readFileSync(path.join(AQUI, "android/app/src/main/AndroidManifest.xml"), "utf8");
  assert.match(m, /networkSecurityConfig="@xml\/network_security_config"/);
  assert.match(m, /usesCleartextTraffic="false"/);
  const permissoes = [...m.matchAll(/uses-permission android:name="([^"]+)"/g)].map((x) => x[1]);
  assert.deepEqual(permissoes.sort(), ["android.permission.CAMERA", "android.permission.INTERNET"]);
});

test("a casca só aceita código e dados do servidor do robô", () => {
  const html = fs.readFileSync(path.join(AQUI, "www/index.html"), "utf8");
  const csp = /Content-Security-Policy" content="([^"]+)"/.exec(html)[1];
  const origens = new Set(csp.match(/https?:\/\/[^ ;']+/g));
  assert.deepEqual([...origens], ["http://192.168.3.10:3000"]);
  assert.match(csp, /object-src 'none'/);
  const js = fs.readFileSync(path.join(AQUI, "www/inicio.js"), "utf8");
  assert.match(js, /startsWith\(servidor \+ "\/painel\/celular\/assets\/"\)/);
});

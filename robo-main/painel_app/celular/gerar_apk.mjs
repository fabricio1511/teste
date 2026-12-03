/**
 * Gera o APK de controle e acompanhamento para UM endereço de servidor.
 * O Android só libera HTTP sem criptografia para os endereços listados no APK; por isso o
 * endereço entra na compilação. Se o IP do PC mudar, gere de novo:
 *
 *   node gerar_apk.mjs 192.168.3.10:3000
 *
 * Usa o JDK e o Android SDK portáteis em C:\Robertron\ferramentas (ou JAVA_HOME/ANDROID_HOME).
 */
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const FERRAMENTAS = "C:\\Robertron\\ferramentas";
const PADRAO = "192.168.3.10:3000";  // mesmo IP padrão de painel_robertao/controlador.py

export function validar(texto) {
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?::(\d{1,5}))?$/.exec(String(texto).trim());
  if (!m) throw new Error("Use IP:porta, por exemplo 192.168.3.10:3000");
  const p = m.slice(1, 5).map(Number), porta = Number(m[5] || 3000);
  if (p.some((n) => n > 255) || p[3] === 0 || p[3] === 255) throw new Error("IP inválido.");
  const privado = p[0] === 10 || (p[0] === 192 && p[1] === 168) || (p[0] === 172 && p[1] >= 16 && p[1] <= 31);
  if (!privado) throw new Error("O servidor do robô fica na rede local (IP privado).");
  if (porta < 1 || porta > 65535) throw new Error("Porta inválida.");
  return { ip: p.join("."), porta, origem: `http://${p.join(".")}:${porta}` };
}

/** HTTP liberado só para o IP do servidor; todo o resto exige HTTPS. */
export function seguranca(ip) {
  return `<?xml version="1.0" encoding="utf-8"?>
<!-- Gerado por gerar_apk.mjs: texto sem criptografia SÓ para o servidor do robô na rede local. -->
<network-security-config>
    <base-config cleartextTrafficPermitted="false" />
    <domain-config cleartextTrafficPermitted="true">
        <domain includeSubdomains="false">${ip}</domain>
    </domain-config>
</network-security-config>
`;
}

export function configCapacitor(ip) {
  return {
    appId: "br.senai.headtech.robertron.acompanhamento",
    appName: "Robertron Motion Control",
    webDir: "www",
    // "http": a página inicial (http://localhost) testa o servidor com fetch em http://IP:3000.
    // Com "https" o Android bloqueia esse pedido como conteúdo misto e o app sempre dizia
    // "Servidor não encontrado". O texto sem criptografia segue liberado só para o IP do robô.
    server: { androidScheme: "http", allowNavigation: [ip] },
    android: { allowMixedContent: false, captureInput: false, webContentsDebuggingEnabled: false },
  };
}

function executar(cmd, args, opcoes = {}) {
  execFileSync(cmd, args, { stdio: "inherit", cwd: AQUI, shell: process.platform === "win32", ...opcoes });
}

function principal() {
  const { ip, origem } = validar(process.argv[2] || PADRAO);
  const env = { ...process.env,
    JAVA_HOME: process.env.JAVA_HOME || path.join(FERRAMENTAS, "jdk21"),
    ANDROID_HOME: process.env.ANDROID_HOME || path.join(FERRAMENTAS, "android-sdk") };
  env.ANDROID_SDK_ROOT = env.ANDROID_HOME;

  fs.writeFileSync(path.join(AQUI, "www", "config.js"), `"use strict";\nwindow.ROBERTRON_SERVIDOR = ${JSON.stringify(origem)};\n`);
  // A política de conteúdo da casca só aceita código e dados do servidor do robô.
  const indice = path.join(AQUI, "www", "index.html");
  fs.writeFileSync(indice, fs.readFileSync(indice, "utf8").replace(/http:\/\/\d{1,3}(?:\.\d{1,3}){3}:\d{1,5}/g, origem));
  fs.writeFileSync(path.join(AQUI, "capacitor.config.json"), JSON.stringify(configCapacitor(ip), null, 2) + "\n");
  if (!fs.existsSync(path.join(AQUI, "android"))) executar("npx", ["cap", "add", "android"], { env });
  executar("npx", ["cap", "sync", "android"], { env });

  const app = path.join(AQUI, "android", "app");
  const xml = path.join(app, "src", "main", "res", "xml");
  fs.mkdirSync(xml, { recursive: true });
  fs.writeFileSync(path.join(xml, "network_security_config.xml"), seguranca(ip));
  const manifesto = path.join(app, "src", "main", "AndroidManifest.xml");
  let m = fs.readFileSync(manifesto, "utf8");
  if (!m.includes("networkSecurityConfig")) m = m.replace("<application", '<application\n        android:networkSecurityConfig="@xml/network_security_config"\n        android:usesCleartextTraffic="false"');
  // Permissões: INTERNET (rede local) e CAMERA (controle pela câmera frontal). Nenhuma outra.
  m = m.replace(/\s*<uses-permission android:name="(?!android\.permission\.(?:INTERNET|CAMERA)")[^"]+"\s*\/>/g, "");
  if (!m.includes("android.permission.CAMERA"))
    m = m.replace('<uses-permission android:name="android.permission.INTERNET" />',
      '<uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.CAMERA" />\n    <uses-feature android:name="android.hardware.camera.front" android:required="false" />');
  fs.writeFileSync(manifesto, m);
  fs.writeFileSync(path.join(AQUI, "android", "local.properties"), `sdk.dir=${env.ANDROID_HOME.replace(/\\/g, "\\\\")}\n`);

  // Chave de assinatura SÓ para teste, criada uma vez e guardada fora do Git.
  const pasta = path.join(AQUI, "assinatura-teste");
  const chave = path.join(pasta, "robertron-teste.jks"), props = path.join(pasta, "keystore.properties");
  if (!fs.existsSync(chave)) {
    fs.mkdirSync(pasta, { recursive: true });
    const senha = randomBytes(18).toString("base64url");
    executar(path.join(env.JAVA_HOME, "bin", "keytool"), ["-genkeypair", "-keystore", chave, "-alias", "robertron-teste",
      "-keyalg", "RSA", "-keysize", "3072", "-validity", "3650", "-storepass", senha, "-keypass", senha,
      "-dname", "CN=Robertron Motion Control (teste), O=Equipe HeadTech, C=BR"], { env, stdio: "ignore", shell: false });
    fs.writeFileSync(props, `storeFile=${chave.replace(/\\/g, "/")}\nstorePassword=${senha}\nkeyAlias=robertron-teste\nkeyPassword=${senha}\n`);
  }
  const gradle = path.join(app, "build.gradle");
  let g = fs.readFileSync(gradle, "utf8");
  // Caminho relativo (android/app -> celular/assinatura-teste): funciona em qualquer PC.
  // Também corrige um build.gradle antigo que guardava o caminho absoluto de outro computador.
  const relativo = 'def arquivoTeste = file("../../assinatura-teste/keystore.properties")';
  if (g.includes("assinaturaTeste")) { g = g.replace(/def arquivoTeste = file\("[^"]*"\)/, relativo); fs.writeFileSync(gradle, g); }
  if (!g.includes("assinaturaTeste")) {
    g = g.replace(/android\s*\{/, `android {
    def propsTeste = new Properties()
    ${relativo}
    if (arquivoTeste.exists()) { arquivoTeste.withInputStream { propsTeste.load(it) } }
    signingConfigs {
        assinaturaTeste {
            storeFile file(propsTeste['storeFile'] ?: 'ausente.jks')
            storePassword propsTeste['storePassword']
            keyAlias propsTeste['keyAlias']
            keyPassword propsTeste['keyPassword']
        }
    }`);
    g = g.replace(/(buildTypes\s*\{\s*release\s*\{)/, "$1\n            signingConfig signingConfigs.assinaturaTeste");
    fs.writeFileSync(gradle, g);
  }
  const android = path.join(AQUI, "android");
  executar(path.join(android, process.platform === "win32" ? "gradlew.bat" : "gradlew"), ["assembleRelease", "--no-daemon", "-q"], { cwd: android, env });
  const saida = path.join(AQUI, "dist");
  fs.mkdirSync(saida, { recursive: true });
  const destino = path.join(saida, `Robertron-Mobile-${ip.replace(/\./g, "-")}.apk`);
  fs.copyFileSync(path.join(app, "build", "outputs", "apk", "release", "app-release.apk"), destino);
  console.log("APK de teste: " + destino);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) principal();

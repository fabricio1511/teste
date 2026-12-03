"use strict";
/**
 * Robertron Motion Control · app Windows.
 * Carrega o painel novo do servidor configurado (mesma origem, mesmo cookie e mesmo CSRF).
 * Não fala com as placas: todo comando passa pelo servidor, que só aceita este PC.
 */
const { app, BrowserWindow, Menu, dialog, ipcMain, powerMonitor, session } = require("electron");
const path = require("node:path");
const cfg = require("./configuracao.cjs");

// Pasta de dados separada só para testes automatizados; o uso normal fica em %APPDATA%.
if (process.env.ROBERTRON_DADOS && !app.isPackaged) app.setPath("userData", process.env.ROBERTRON_DADOS);
const PASTA = app.getPath("userData");
let configuracao = cfg.lerConfiguracao(PASTA);
let janela = null;
let podeFechar = false;

// A câmera exige origem segura. Libera só o endereço do servidor configurado (rede local),
// sem afrouxar CORS, CSRF nem a verificação de origem do servidor.
if (configuracao) app.commandLine.appendSwitch("unsafely-treat-insecure-origin-as-secure", configuracao.servidor);

if (!app.requestSingleInstanceLock()) { app.quit(); }
app.on("second-instance", () => { if (janela) { if (janela.isMinimized()) janela.restore(); janela.focus(); } });

function preferencias(preload) {
  return { contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true,
    allowRunningInsecureContent: false, spellcheck: false, preload: preload ? path.join(__dirname, "preload.cjs") : undefined };
}

function protegerConteudo(wc) {
  const origem = configuracao?.servidor;
  wc.on("will-navigate", (e, url) => {
    const local = url.startsWith("file:") && url.includes("/inicio/");
    if (!local && !(origem && cfg.navegacaoPermitida(origem, url))) e.preventDefault();
  });
  wc.on("will-redirect", (e, url) => { if (!(origem && cfg.navegacaoPermitida(origem, url))) e.preventDefault(); });
  wc.setWindowOpenHandler(({ url }) => {
    if (origem && cfg.navegacaoPermitida(origem, url)) { wc.loadURL(url); }
    return { action: "deny" };
  });
  wc.on("will-attach-webview", (e) => e.preventDefault());
  // A janela já pediu confirmação no "close"; o aviso do navegador não deve travar o fechamento.
  wc.on("will-prevent-unload", (e) => { if (podeFechar) e.preventDefault(); });
}

async function sessaoAtiva() {
  try { return await janela.webContents.executeJavaScript("Boolean(window.robertronSessaoAtiva && window.robertronSessaoAtiva())", true); }
  catch { return false; }
}
async function pausarSessao(motivo) {
  try { await janela.webContents.executeJavaScript(`window.robertronPausar ? window.robertronPausar(${JSON.stringify(motivo)}) : null`, true); }
  catch { /* a placa pausa sozinha sem contato em 1 s */ }
}

function abrirConfiguracao() {
  podeFechar = false;
  janela.loadFile(path.join(__dirname, "inicio", "configurar.html"), { query: { atual: configuracao?.servidor || "" } });
}

function abrirPainel() {
  janela.loadURL(configuracao.servidor + "/painel/app").catch(() => {});
}

function criarJanela() {
  janela = new BrowserWindow({
    width: 1440, height: 920, minWidth: 1024, minHeight: 680, backgroundColor: "#05070D", show: false,
    title: "Robertron Motion Control", icon: path.join(__dirname, "recursos", "icone.png"),
    webPreferences: preferencias(true),
  });
  protegerConteudo(janela.webContents);
  janela.once("ready-to-show", () => janela.show());
  janela.webContents.on("did-fail-load", (_e, codigo, descricao, url) => {
    if (configuracao && url.startsWith(configuracao.servidor))
      janela.loadFile(path.join(__dirname, "inicio", "sem-servidor.html"), { query: { servidor: configuracao.servidor, erro: descricao || String(codigo) } });
  });
  janela.on("close", async (e) => {
    if (podeFechar) return;
    e.preventDefault();
    if (await sessaoAtiva()) {
      const r = await dialog.showMessageBox(janela, {
        type: "warning", buttons: ["Cancelar", "Pausar e fechar"], defaultId: 0, cancelId: 0, noLink: true,
        title: "Sessão ativa", message: "Há membros liberados.",
        detail: "Fechar envia Pausar (mantém a posição com sinal). Não é parada de emergência: use o corte físico se precisar.",
      });
      if (r.response !== 1) return;
      await pausarSessao("App fechado.");
    }
    podeFechar = true;
    janela.close();
  });
  if (configuracao) abrirPainel(); else abrirConfiguracao();
}

function menu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "Robertron", submenu: [
      { label: "Abrir painel", click: () => configuracao && abrirPainel() },
      { label: "Configurar servidor…", click: async () => { if (await sessaoAtiva()) await pausarSessao("Configuração do servidor aberta."); abrirConfiguracao(); } },
      { type: "separator" },
      { label: "Abrir painel anterior (/painel)", click: () => configuracao && janela.loadURL(configuracao.servidor + "/painel") },
      { type: "separator" },
      { role: "quit", label: "Sair" },
    ] },
    { label: "Exibir", submenu: [
      { role: "reload", label: "Recarregar" }, { role: "togglefullscreen", label: "Tela cheia" },
      { role: "resetZoom", label: "Tamanho normal" }, { role: "zoomIn", label: "Aumentar" }, { role: "zoomOut", label: "Diminuir" },
      ...(app.isPackaged ? [] : [{ role: "toggleDevTools", label: "Ferramentas" }]),
    ] },
    { label: "Ajuda", submenu: [{ label: "Sobre", click: () => dialog.showMessageBox(janela, {
      type: "info", title: "Sobre", message: "Robertron Motion Control", buttons: ["OK"],
      detail: `Controle de movimentos do robô Robertron\nVersão ${app.getVersion()}\nEquipe HeadTech · SENAI Roberto Simonsen\nServidor: ${configuracao?.servidor || "não configurado"}`,
    }) }] },
  ]));
}

ipcMain.handle("robertron:testar", async (_e, texto) => {
  let origem;
  try { origem = cfg.validarEndereco(texto); } catch (e) { return { ok: false, mensagem: e.message }; }
  const r = await cfg.testarServidor(origem);
  return { ...r, origem };
});
ipcMain.handle("robertron:salvar", async (_e, texto) => {
  const origem = cfg.salvarConfiguracao(PASTA, texto);
  const mudou = origem !== configuracao?.servidor;
  configuracao = { servidor: origem };
  // A liberação da câmera vale por processo: reinicia para aplicá-la ao novo endereço.
  if (mudou) { podeFechar = true; app.relaunch(); app.exit(0); return { reiniciando: true }; }
  abrirPainel();
  return { reiniciando: false };
});
ipcMain.handle("robertron:configurar", () => abrirConfiguracao());

app.whenReady().then(() => {
  const origem = configuracao?.servidor;
  session.defaultSession.setPermissionRequestHandler((_wc, permissao, responder, detalhes) =>
    responder(!!origem && cfg.permissaoPermitida(origem, permissao, detalhes)));
  session.defaultSession.setPermissionCheckHandler((_wc, permissao, origemPedido, detalhes) =>
    !!origem && permissao === "media" && origemPedido === origem && (!detalhes?.mediaType || detalhes.mediaType === "video"));
  session.defaultSession.setDevicePermissionHandler(() => false);
  app.on("web-contents-created", (_e, wc) => protegerConteudo(wc));
  // Suspensão ou bloqueio do PC pausam a sessão, como janela oculta; nada retoma sozinho.
  powerMonitor.on("suspend", () => pausarSessao("PC entrando em suspensão."));
  powerMonitor.on("lock-screen", () => pausarSessao("Tela do PC bloqueada."));
  menu();
  criarJanela();
});
app.on("window-all-closed", () => app.quit());

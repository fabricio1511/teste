"use strict";
// Ponte mínima, só para as telas locais de configuração. Nenhuma função de comando ao robô.
const { contextBridge, ipcRenderer } = require("electron");

if (location.protocol === "file:") {
  contextBridge.exposeInMainWorld("robertronDesktop", {
    testar: (endereco) => ipcRenderer.invoke("robertron:testar", String(endereco)),
    salvar: (endereco) => ipcRenderer.invoke("robertron:salvar", String(endereco)),
    configurar: () => ipcRenderer.invoke("robertron:configurar"),
  });
}

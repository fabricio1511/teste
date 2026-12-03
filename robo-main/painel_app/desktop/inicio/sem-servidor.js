"use strict";
const p = new URLSearchParams(location.search);
const servidor = p.get("servidor") || "";
document.getElementById("detalhe").textContent = `Não foi possível abrir ${servidor} (${p.get("erro") || "erro de rede"}).`;
document.getElementById("tentar").addEventListener("click", () => { if (/^http:\/\/[\d.]+:\d+$/.test(servidor)) location.href = servidor + "/painel/app"; });
document.getElementById("configurar").addEventListener("click", () => window.robertronDesktop.configurar());

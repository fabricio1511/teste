"use strict";
const campo = document.getElementById("endereco");
const estado = document.getElementById("estado");
const salvar = document.getElementById("salvar");
const testar = document.getElementById("testar");
let testado = null;

campo.value = new URLSearchParams(location.search).get("atual") || "";
campo.addEventListener("input", () => { testado = null; salvar.disabled = true; estado.textContent = ""; estado.className = ""; });

testar.addEventListener("click", async () => {
  testar.disabled = true; estado.className = ""; estado.textContent = "Testando…";
  try {
    const r = await window.robertronDesktop.testar(campo.value);
    estado.textContent = (r.ok ? "✓ " : "✕ ") + r.mensagem;
    estado.className = r.ok ? "ok" : "erro";
    testado = r.ok ? r.origem : null;
    salvar.disabled = !r.ok;
    if (r.ok) campo.value = r.origem.replace("http://", "");
  } finally { testar.disabled = false; }
});

document.getElementById("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!testado) return;
  salvar.disabled = true; estado.className = ""; estado.textContent = "Salvando…";
  const r = await window.robertronDesktop.salvar(testado);
  if (r && r.reiniciando) estado.textContent = "Reiniciando o app para aplicar o novo endereço…";
});
campo.focus();

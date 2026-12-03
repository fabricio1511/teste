import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

// Três compilações separadas: a de acompanhamento nunca recebe o código de controle.
// "celular" usa endereços relativos: a casca do APK (http://localhost) carrega o módulo do
// servidor do robô, e os demais arquivos se resolvem a partir do endereço do próprio módulo.
const destinos = {
  app: { base: "/painel/app/", entrada: "index.html", saida: "../painel_robertao/web_app" },
  acompanhar: { base: "/painel/acompanhar/", entrada: "acompanhar.html", saida: "../painel_robertao/web_acompanhar" },
  celular: { base: "./", entrada: "celular.html", saida: "../painel_robertao/web_celular" },
} as const;

export default defineConfig(({ mode }) => {
  const d = destinos[(mode in destinos ? mode : "app") as keyof typeof destinos];
  return {
    base: d.base,
    plugins: [react()],
    build: {
      outDir: resolve(__dirname, d.saida),
      emptyOutDir: true,
      assetsInlineLimit: 0,
      rollupOptions: { input: resolve(__dirname, d.entrada) },
    },
    server: { proxy: { "/painel/api": "http://127.0.0.1:3100", "/painel/vision": "http://127.0.0.1:3100" } },
    test: { environment: "jsdom", include: ["tests/**/*.test.ts"] },
  };
});

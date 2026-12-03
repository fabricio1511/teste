import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Webcam } from "../src/app/telas/Webcam";

const motor = vi.hoisted(() => ({ criar: vi.fn(), analisar: vi.fn(), pararCamera: vi.fn() }));

vi.mock("../src/app/api", () => ({
  api: vi.fn(async () => ({ revision: 1, axes: {}, blocked: {} })),
}));
vi.mock("../src/app/contexto", () => ({
  useAcao: () => vi.fn(),
  useDados: () => ({ porId: {} }),
  useSessao: () => ({ ativos: new Set(), pararCamera: motor.pararCamera }),
}));
vi.mock("../src/app/motorVisao", () => ({
  MODELOS: {},
  MotorVisao: class {
    ativo = true;
    criar = motor.criar;
    async analisar() {
      this.ativo = false;
      return motor.analisar();
    }
    encerrar() { this.ativo = false; }
  },
}));

const getUserMedia = vi.fn();
const mediaDevicesOriginal = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
let container: HTMLDivElement;
let root: ReturnType<typeof createRoot> | null;

beforeEach(async () => {
  motor.criar.mockReset().mockImplementation(async (...args) => args[4] ? "CPU" : "GPU");
  motor.analisar.mockReset();
  motor.pararCamera.mockClear();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => root?.render(createElement(Webcam)));
});

afterEach(async () => {
  await act(async () => root?.unmount());
  container.remove();
  if (mediaDevicesOriginal) Object.defineProperty(navigator, "mediaDevices", mediaDevicesOriginal);
  else Reflect.deleteProperty(navigator, "mediaDevices");
  getUserMedia.mockReset();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function aguardarCamera() {
  const stop = vi.fn();
  let liberar!: () => void;
  getUserMedia.mockReturnValueOnce(new Promise((resolve) => {
    liberar = () => resolve({ getTracks: () => [{ stop }] });
  }));
  return { liberar, stop };
}

function botao(texto: string) {
  const encontrado = Array.from(container.querySelectorAll("button")).find((b) => b.textContent?.includes(texto));
  if (!encontrado) throw new Error("Botão ausente: " + texto);
  return encontrado;
}

it("bloqueia cliques concorrentes durante a permissão e encerra a captura cancelada", async () => {
  const { liberar, stop } = aguardarCamera();
  const ligar = botao("Ligar câmera");
  await act(async () => { ligar.click(); ligar.click(); });
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  expect(ligar.disabled).toBe(true);
  await act(async () => botao("Parar câmera").click());
  await act(async () => liberar());
  expect(stop).toHaveBeenCalledTimes(1);
  expect(ligar.disabled).toBe(false);
});

it("encerra a captura concedida depois de sair da tela", async () => {
  const { liberar, stop } = aguardarCamera();
  await act(async () => botao("Ligar câmera").click());
  await act(async () => root?.unmount());
  root = null;
  await act(async () => liberar());
  expect(stop).toHaveBeenCalledTimes(1);
});

it("pausa o controle e tenta a CPU uma vez se o motor de visão expirar", async () => {
  const video = container.querySelector("video")!;
  let quadro!: () => void;
  Object.defineProperties(video, {
    readyState: { value: 2 },
    videoWidth: { value: 640 },
    videoHeight: { value: 480 },
    requestVideoFrameCallback: { value: (cb: () => void) => { quadro = cb; return 1; } },
    cancelVideoFrameCallback: { value: vi.fn() },
  });
  vi.spyOn(video, "play").mockResolvedValue(undefined);
  const stop = vi.fn();
  getUserMedia.mockResolvedValue({ getTracks: () => [{ stop }], getVideoTracks: () => [] });
  vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ close: vi.fn() })));
  motor.analisar.mockRejectedValue(new Error("Tempo esgotado no motor de visão"));
  vi.spyOn(console, "error").mockImplementation(() => {});

  await act(async () => botao("Ligar câmera").click());
  await act(async () => quadro());
  expect(motor.pararCamera).toHaveBeenCalledTimes(1);
  expect(motor.criar.mock.calls.map((args) => args[4])).toEqual([false, true]);
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  expect(stop).not.toHaveBeenCalled();

  video.currentTime = 1;
  await act(async () => quadro());
  expect(motor.analisar).toHaveBeenCalledTimes(2);
  expect(motor.criar).toHaveBeenCalledTimes(2);
});

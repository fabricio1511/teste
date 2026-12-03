#pragma once

// Mesma validacao usada na rota; janela de bancada, nao nova calibracao.
constexpr bool alvoBancadaHValido(int centro, int limiteA, int limiteB,
                                 int atual, int alvoPendente, int novo) {
  return atual == alvoPendente &&
    novo >= (limiteA < limiteB ? limiteA : limiteB) &&
    novo <= (limiteA > limiteB ? limiteA : limiteB) &&
    novo >= centro - 2 && novo <= centro + 2 &&
    (novo == atual - 1 || novo == atual + 1);
}
static_assert(alvoBancadaHValido(85,67,103,85,85,86), "Passo positivo");
static_assert(alvoBancadaHValido(85,67,103,85,85,84), "Passo negativo");
static_assert(alvoBancadaHValido(70,50,101,71,71,72), "Limite E");
static_assert(!alvoBancadaHValido(85,67,103,85,85,87), "Sem salto de dois graus");
static_assert(!alvoBancadaHValido(85,67,103,87,87,88), "Envelope maximo");
static_assert(!alvoBancadaHValido(85,67,103,83,83,82), "Envelope minimo");
static_assert(!alvoBancadaHValido(85,67,103,85,86,86), "Sem fila de alvos");
static_assert(!alvoBancadaHValido(85,67,103,85,85,85), "Sem comando redundante");


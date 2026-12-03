#pragma once

// O passo dos olhos em tracking nao depende do ciclo dos outros canais.
constexpr bool movimentoServoPermitido(bool olhoEmTracking, bool ehPalpebra,
                                       bool moverTracking, bool moverRosto,
                                       bool moverPalpebras) {
  return olhoEmTracking ? moverTracking : (ehPalpebra ? moverPalpebras : moverRosto);
}

// Regressao executada pelo compilador sobre a mesma funcao usada no loop.
static_assert(movimentoServoPermitido(true, false, true, false, false), "Tracking independente do rosto");
static_assert(movimentoServoPermitido(true, false, true, false, true), "Palpebras nao bloqueiam tracking");
static_assert(!movimentoServoPermitido(true, false, false, true, true), "Rosto nao acelera tracking");
static_assert(!movimentoServoPermitido(true, false, false, false, false), "Sem passo fora do periodo");
static_assert(movimentoServoPermitido(false, false, false, true, false), "Rosto preservado");
static_assert(!movimentoServoPermitido(false, false, true, false, true), "Tracking nao acelera rosto");
static_assert(movimentoServoPermitido(false, true, false, false, true), "Palpebras preservadas");
static_assert(!movimentoServoPermitido(false, true, true, true, false), "Tracking nao acelera palpebras");

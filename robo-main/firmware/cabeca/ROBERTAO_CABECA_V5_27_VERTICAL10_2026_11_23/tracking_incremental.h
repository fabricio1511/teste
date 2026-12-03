#pragma once
#include <math.h>
#include <string.h>

// Ganho e acumulacao da central antiga; destinos usam a calibracao da cabeca.
constexpr float TRACKING_GRAUS_POR_PIXEL = 0.035f;
constexpr float TRACKING_ZONA_MORTA_PX = 35.0f;

inline float acumularTrackingHorizontal(float atual, int centro, int limiteA, int limiteB,
                                       int direita, int esquerda, int janela,
                                       const char* comando, float erro) {
  if (strcmp(comando, "manter") == 0 || fabsf(erro) <= TRACKING_ZONA_MORTA_PX)
    return atual; // Manter nao significa voltar ao centro.
  int extremo = strcmp(comando, "direita") == 0 ? direita : esquerda;
  float ajuste = fabsf(erro) * TRACKING_GRAUS_POR_PIXEL;
  float novo = atual + (extremo < centro ? -ajuste : ajuste);
  int minimo = limiteA < limiteB ? limiteA : limiteB;
  int maximo = limiteA > limiteB ? limiteA : limiteB;
  int extremoMin = direita < esquerda ? direita : esquerda;
  int extremoMax = direita > esquerda ? direita : esquerda;
  if (minimo < extremoMin) minimo = extremoMin;
  if (maximo > extremoMax) maximo = extremoMax;
  if (minimo < centro - janela) minimo = centro - janela;
  if (maximo > centro + janela) maximo = centro + janela;
  return novo < minimo ? float(minimo) : (novo > maximo ? float(maximo) : novo);
}

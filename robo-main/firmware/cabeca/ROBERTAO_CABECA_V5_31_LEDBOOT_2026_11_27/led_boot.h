#pragma once
// Diagnostico de reinicio (27/11/2026): pisca o LED da placa por 10 s contados a partir do boot.
// Nao bloqueia: um temporizador do sistema (esp_timer) alterna o LED em segundo plano, fora do
// loop, do Wi-Fi, do OTA e dos servos. Aos 10 s o LED apaga e o temporizador para sozinho.
// Se o LED piscar com a placa ja em uso, ela reiniciou (queda de tensao, watchdog, etc.).
#include <Arduino.h>
#include <esp_timer.h>
#include <driver/gpio.h>

#ifndef LED_BOOT_PINO
#define LED_BOOT_PINO 2            // LED azul das placas ESP32 DevKit (pino livre neste firmware)
#endif
#ifndef LED_BOOT_ACESO
#define LED_BOOT_ACESO 1           // 1 = acende em nivel alto; 0 = acende em nivel baixo
#endif

namespace led_boot {
constexpr int64_t DURACAO_US = 10LL * 1000 * 1000;   // 10 s desde o boot
constexpr uint64_t MEIO_PERIODO_US = 125ULL * 1000;  // 4 piscadas por segundo
inline esp_timer_handle_t temporizador = nullptr;
inline bool aceso = false;
inline void escrever(bool ligar) {
  gpio_set_level((gpio_num_t)LED_BOOT_PINO, ligar ? LED_BOOT_ACESO : !LED_BOOT_ACESO);
}
inline void alternar(void*) {
  if (esp_timer_get_time() >= DURACAO_US) { escrever(false); esp_timer_stop(temporizador); return; }
  aceso = !aceso;
  escrever(aceso);
}
}  // namespace led_boot

inline void iniciarLedBoot() {
  using namespace led_boot;
  if (temporizador) return;
  gpio_reset_pin((gpio_num_t)LED_BOOT_PINO);
  gpio_set_direction((gpio_num_t)LED_BOOT_PINO, GPIO_MODE_OUTPUT);
  aceso = true;
  escrever(true);
  const esp_timer_create_args_t args = {
    .callback = &alternar, .arg = nullptr, .dispatch_method = ESP_TIMER_TASK,
    .name = "led_boot", .skip_unhandled_events = true};
  if (esp_timer_create(&args, &temporizador) == ESP_OK) esp_timer_start_periodic(temporizador, MEIO_PERIODO_US);
}

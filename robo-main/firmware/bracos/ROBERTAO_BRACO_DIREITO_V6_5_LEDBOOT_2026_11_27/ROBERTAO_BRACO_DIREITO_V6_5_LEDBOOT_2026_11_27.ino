#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <ArduinoOTA.h>
#include <WebServer.h>
#include <Adafruit_PWMServoDriver.h>
#include <esp_ota_ops.h>
#include "config_local.h"
#include "led_boot.h"
#include "executor_braco.h"

void setup(){iniciarLedBoot();iniciarBraco();}  // LED: pisca 10 s no boot, sem bloquear
void loop(){cicloBraco();}

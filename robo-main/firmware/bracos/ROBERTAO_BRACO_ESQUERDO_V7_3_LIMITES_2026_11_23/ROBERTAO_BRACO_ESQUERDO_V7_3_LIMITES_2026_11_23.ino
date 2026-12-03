#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <ArduinoOTA.h>
#include <WebServer.h>
#include <Adafruit_PWMServoDriver.h>
#include <esp_ota_ops.h>
#include "config_local.h"
#include "executor_braco.h"

void setup(){iniciarBraco();}
void loop(){cicloBraco();}

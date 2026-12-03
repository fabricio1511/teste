#pragma once
uint8_t aplicarFullOffPca() {
  Wire.setTimeOut(20);
  Wire.beginTransmission(uint8_t(0x40));
  Wire.write(uint8_t(0xFD));
  Wire.write(uint8_t(0x10));
  const bool escrita = Wire.endTransmission() == 0;
  uint8_t confirmados=0;
  for(uint8_t canal=0;canal<16;++canal){
    Wire.beginTransmission(uint8_t(0x40));
    Wire.write(uint8_t(0x09+4*canal));
    if(Wire.endTransmission(false)!=0)continue;
    if(Wire.requestFrom(uint8_t(0x40),uint8_t(1))!=1)continue;
    if((Wire.read()&0x10)&&escrita)++confirmados;
  }
  return confirmados;
}

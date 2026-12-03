#pragma once
struct EventoBancada { uint32_t ms; const char* codigo; int indice; int alvo; uint32_t comando; };
EventoBancada eventosBancada[32];
uint8_t eventosBancadaProximo=0, eventosBancadaQuantidade=0;
void registrarEventoBancada(const char* codigo, int indice=-1, int alvo=-1, uint32_t comando=0) {
  eventosBancada[eventosBancadaProximo] = {millis(), codigo, indice, alvo, comando};
  eventosBancadaProximo=(eventosBancadaProximo+1)%32;
  if(eventosBancadaQuantidade<32) ++eventosBancadaQuantidade;
}
void responderEventosBancada() {
  if(!autorizarTrackingHttp())return;
  String json=String("{\"firmware\":\"")+TRACKING_FIRMWARE+"\",\"reset_reason\":"+int(esp_reset_reason())+",\"eventos\":[";
  for(uint8_t n=0;n<eventosBancadaQuantidade;++n){
    const EventoBancada &e=eventosBancada[(eventosBancadaProximo+32-eventosBancadaQuantidade+n)%32];
    if(n)json+=",";
    json+=String("{\"ms\":")+e.ms+",\"evento\":\""+e.codigo+"\",\"eixo\":\""+nomeBancadaPca(e.indice)+
      "\",\"alvo\":"+e.alvo+",\"comando_id\":"+e.comando+"}";
  }
  json+="]}";
  servidorControle.sendHeader("Cache-Control","no-store");
  servidorControle.send(200,"application/json",json);
}

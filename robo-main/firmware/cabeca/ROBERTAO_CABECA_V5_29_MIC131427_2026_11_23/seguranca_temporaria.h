#pragma once
bool segSemPrazo=false,segExcecao=false,segContato=true,segWifi=true,segPrazo=true;
uint32_t segInicio=0,segDuracao=0;
constexpr bool segExpirou(uint32_t agora,uint32_t inicio,uint32_t duracao){return uint32_t(agora-inicio)>=duracao;}
static_assert(!segExpirou(29999,0,30000) && segExpirou(30000,0,30000),"Expiracao local independente do PC");
static_assert(segExpirou(10,UINT32_MAX-9,20),"Wrap do relogio");
void restaurarSeguranca(){segSemPrazo=false;segExcecao=false;segContato=true;segWifi=true;segPrazo=true;segDuracao=0;}
void atualizarSeguranca(uint32_t agora){if(segExcecao && !segSemPrazo && segExpirou(agora,segInicio,segDuracao))restaurarSeguranca();}
void statusSeguranca(String &json){
 const uint32_t agora=millis();atualizarSeguranca(agora);
 json+=String(",\"seguranca\":{\"api\":2,\"excecao_ativa\":")+(segExcecao?"true":"false")+",\"contato\":"+(segContato?"true":"false")+",\"wifi\":"+(segWifi?"true":"false")+",\"prazo\":"+(segPrazo?"true":"false")+",\"restante_ms\":"+(segExcecao&&!segSemPrazo?segDuracao-uint32_t(agora-segInicio):0)+",\"sem_prazo\":"+(segSemPrazo?"true":"false")+",\"limites_sempre_ativos\":true,\"parada_manual_sempre_ativa\":true}";
}

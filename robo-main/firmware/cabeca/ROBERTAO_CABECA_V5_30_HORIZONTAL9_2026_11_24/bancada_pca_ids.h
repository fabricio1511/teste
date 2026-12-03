#pragma once
constexpr const char* BANCADA_PCA_IDS[] = {
  "bochecha_e", "bochecha_d", "sobrancelha_e", "sobrancelha_d", "testa_e", "testa_d",
  "olho_d_h", "olho_d_v", "olho_e_h", "olho_e_v", "labio",
  "palpebra_sup_e", "palpebra_inf_e", "palpebra_sup_d", "palpebra_inf_d"
};
static_assert(sizeof(BANCADA_PCA_IDS)/sizeof(BANCADA_PCA_IDS[0]) == TOTAL_SERVOS, "Mapa completo da PCA");
const char* nomeBancadaPca(int indice) {
  return indice >= 0 && indice < TOTAL_SERVOS ? BANCADA_PCA_IDS[indice] : "nenhum";
}
int indiceBancadaPca(const String &nome) {
  for (int i=0; i<TOTAL_SERVOS; ++i) if (nome == BANCADA_PCA_IDS[i]) return i;
  return -1;
}

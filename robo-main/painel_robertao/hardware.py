"""Diagnostico e MVP PWM da cabeca; escrita exige liberacao local explicita."""
import json
from pathlib import Path
import time
import threading
from rastreamento_olhos import consultar_cabeca
from .unificado import VERTICAL_VERSIONS,head_mapping


class HardwareDiagnostic:
    def __init__(self, config_path, transport=consultar_cabeca):
        self.config_path = Path(config_path)
        self.transport = transport
        self.observation = {"state": "not_checked", "observed_at": None}
        self.control_lock = threading.Lock()

    def locally_approved(self, flag="liberar_pwm_cabeca"):
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8-sig")).get(flag) is True
        except Exception:
            return False

    def snapshot(self):
        observation = dict(self.observation)
        timestamp = observation.get("observed_at")
        observation["age_s"] = round(time.time() - timestamp, 1) if timestamp else None
        ready = (observation.get("state") == "connected" and
                 observation.get("firmware") in {"V5.11-PWM-2026-11-16", "V5.12-BANCADA-H-2026-11-16", "V5.13-BANCADA-PCA-2026-11-16", "V5.14-SLIDER-PCA-2026-11-16", "V5.15-EDITOR-60S-2026-11-16", "V5.16-MANUAL-TEMPO-2026-11-16", "V5.17-PROTECAO-2026-11-16", "V5.18-PCA13-2026-11-17", "V5.19-UNIFICADO-2026-11-17", "V5.20-EXPRESSOES-2026-11-17", "V5.21-TESTA25-VERTICAL9-2026-11-17", "V5.22-FILA-TEMPORARIA-2026-11-17", "V5.23-MANUTENCAO25-2026-11-18", "V5.24-SEGURANCA-TEMP-2026-11-18", "V5.25-FLUXO-SIMPLES-2026-11-18","V5.26-TEMPOS-GLOBAIS-2026-11-19","V5.27-VERTICAL10-2026-11-23","V5.28-INMP441-2026-11-23","V5.29-MIC131427-2026-11-23","V5.30-HORIZONTAL9-2026-11-24"} and
                 (observation.get("pwm_api") == (2 if observation.get("firmware") in {"V5.16-MANUAL-TEMPO-2026-11-16","V5.17-PROTECAO-2026-11-16", "V5.18-PCA13-2026-11-17", "V5.19-UNIFICADO-2026-11-17", "V5.20-EXPRESSOES-2026-11-17", "V5.21-TESTA25-VERTICAL9-2026-11-17", "V5.22-FILA-TEMPORARIA-2026-11-17", "V5.23-MANUTENCAO25-2026-11-18", "V5.24-SEGURANCA-TEMP-2026-11-18", "V5.25-FLUXO-SIMPLES-2026-11-18","V5.26-TEMPOS-GLOBAIS-2026-11-19","V5.27-VERTICAL10-2026-11-23","V5.28-INMP441-2026-11-23","V5.29-MIC131427-2026-11-23","V5.30-HORIZONTAL9-2026-11-24"} else 1)) and observation["age_s"] <= 5 and self.locally_approved())
        if self.locally_approved('bloqueio_migracao_pca13') and observation.get('firmware') not in {'V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'}:ready=False
        if self.locally_approved('bloqueio_migracao_testa_gpio25') and observation.get('firmware') not in {'V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'}:ready=False
        corrected = ((observation.get('firmware'),observation.get('manual_api')) in {('V5.13-BANCADA-PCA-2026-11-16',2),('V5.14-SLIDER-PCA-2026-11-16',3),('V5.15-EDITOR-60S-2026-11-16',4),('V5.16-MANUAL-TEMPO-2026-11-16',5),('V5.17-PROTECAO-2026-11-16',5),('V5.18-PCA13-2026-11-17',5),('V5.19-UNIFICADO-2026-11-17',5),('V5.20-EXPRESSOES-2026-11-17',5),('V5.21-TESTA25-VERTICAL9-2026-11-17',5),('V5.22-FILA-TEMPORARIA-2026-11-17',5),('V5.23-MANUTENCAO25-2026-11-18',5),('V5.24-SEGURANCA-TEMP-2026-11-18',5),('V5.25-FLUXO-SIMPLES-2026-11-18',5),('V5.26-TEMPOS-GLOBAIS-2026-11-19',5),('V5.27-VERTICAL10-2026-11-23',5),('V5.28-INMP441-2026-11-23',5),('V5.29-MIC131427-2026-11-23',5),('V5.30-HORIZONTAL9-2026-11-24',5)} and observation.get('mandibula_bloqueada') is True)
        try:
            incident=json.loads(self.config_path.read_text(encoding='utf-8-sig')).get('bloqueio_incidente_mandibula',False)
        except Exception:
            incident=True
        if observation.get('firmware') in {'V5.13-BANCADA-PCA-2026-11-16','V5.14-SLIDER-PCA-2026-11-16','V5.15-EDITOR-60S-2026-11-16','V5.16-MANUAL-TEMPO-2026-11-16','V5.17-PROTECAO-2026-11-16','V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'} and not corrected:ready=False
        if incident and not corrected:ready=False
        unified_ready=bool(ready and observation.get('firmware') in {'V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'} and (observation.get('unificado') or {}).get('fila_temporaria_api')==1 and (observation.get('unificado') or {}).get('mapa')==head_mapping(observation.get('firmware')) and (observation.get('firmware'),(observation.get('unificado') or {}).get('api')) in {('V5.23-MANUTENCAO25-2026-11-18',3),('V5.24-SEGURANCA-TEMP-2026-11-18',4),('V5.25-FLUXO-SIMPLES-2026-11-18',5),('V5.26-TEMPOS-GLOBAIS-2026-11-19',6),('V5.27-VERTICAL10-2026-11-23',7),('V5.28-INMP441-2026-11-23',7),('V5.29-MIC131427-2026-11-23',7),('V5.30-HORIZONTAL9-2026-11-24',7)} and self.locally_approved('liberar_controle_unificado'))
        if self.locally_approved('bloqueio_migracao_vertical_ch10') and observation.get('firmware') not in VERTICAL_VERSIONS:unified_ready=False
        external_ready=bool(ready and corrected and (observation.get('firmware'),observation.get('externos_manual_api')) in {('V5.16-MANUAL-TEMPO-2026-11-16',1),('V5.17-PROTECAO-2026-11-16',2),('V5.18-PCA13-2026-11-17',3)} and self.locally_approved('liberar_externos_bancada'))
        if self.locally_approved('bloqueio_incidente_timeout_mandibula') and observation.get('firmware') not in {'V5.17-PROTECAO-2026-11-16','V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'}:external_ready=False
        ready=ready and observation.get('externo_manual','nenhum') in {'nenhum',None}
        duration_ready=(observation.get('firmware') in {'V5.16-MANUAL-TEMPO-2026-11-16','V5.17-PROTECAO-2026-11-16','V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'} and observation.get('slider_api')==3 and observation.get('duracoes_permitidas_s')==[15,30,60,120,300] and observation.get('sessao_max_ms') in {15000,30000,60000,120000,300000})
        velocity_ready=(((observation.get('firmware')=='V5.15-EDITOR-60S-2026-11-16' and observation.get('slider_api')==2 and observation.get('sessao_max_ms')==60000) or duration_ready) and ((observation.get('velocidade_min'),observation.get('velocidade_max'))==((0,180) if observation.get('firmware')=='V5.18-PCA13-2026-11-17' else (1,10))))
        return {"head": observation, "head_mapping_pending":self.locally_approved('bloqueio_migracao_vertical_ch10') and observation.get('firmware') not in VERTICAL_VERSIONS, "can_control_head_unified":unified_ready, "can_control_head_pwm": ready, "can_control_head_externals":external_ready,
                "can_control_head_manual_pca":bool(ready and corrected and
                    observation.get('atuadores_habilitados') is True and observation.get('armado') is False and
                    self.locally_approved('liberar_bancada_cabeca')),
                "can_control_head_slider":bool(ready and corrected and ((observation.get('firmware'),observation.get('slider_api'))==('V5.14-SLIDER-PCA-2026-11-16',1) or velocity_ready) and observation.get('atuadores_habilitados') is True and
                    observation.get('armado') is False and self.locally_approved('liberar_slider_cabeca')),
                "can_control_head_editor":bool(ready and corrected and velocity_ready and
                    observation.get('atuadores_habilitados') is True and observation.get('armado') is False and
                    self.locally_approved('liberar_slider_cabeca') and self.locally_approved('liberar_editor_direto')),
                "can_control_head_manual_h": bool(ready and observation.get("manual_api") == 1 and
                    observation.get("firmware") == "V5.12-BANCADA-H-2026-11-16" and
                    observation.get("atuadores_habilitados") is True and observation.get("armado") is False and
                    self.locally_approved("liberar_bancada_olhos_h")),
                "can_enable_all": unified_ready, "can_disable_all_pwm": bool(unified_ready and observation.get("firmware") in {"V5.25-FLUXO-SIMPLES-2026-11-18","V5.26-TEMPOS-GLOBAIS-2026-11-19","V5.27-VERTICAL10-2026-11-23","V5.28-INMP441-2026-11-23","V5.29-MIC131427-2026-11-23","V5.30-HORIZONTAL9-2026-11-24"} and (observation.get("unificado") or {}).get("cancelamento_pwm_api")==1),
                "can_cut_power": False,
                "reason": "Bancada PCA com limites do codigo. Editor direto e velocidade1..10 graus/s exigem V5.15, sessao60s e liberacao propria. Mandibula/pescoco bloqueados; sem corte de5V.",
                "power_state": "unknown", "physical_execution_enabled": False}

    def refresh(self):
        try:
            config = json.loads(self.config_path.read_text(encoding="utf-8-sig"))
            # Nao aceitar URL, credencial ou comandos do navegador.
            if config.get("url") != "http://192.168.3.107" or len(config.get("token", "")) < 24:
                raise ValueError("Configuracao local invalida")
            result = self.transport(config, "/api/manutencao/status")
            if (result.get("mac", "").upper() != "F4:2D:C9:71:87:5C" or
                    result.get("firmware") not in {"V5.10-DIAGNOSTICO-2026-11-16", "V5.11-PWM-2026-11-16", "V5.12-BANCADA-H-2026-11-16", "V5.13-BANCADA-PCA-2026-11-16", "V5.14-SLIDER-PCA-2026-11-16", "V5.15-EDITOR-60S-2026-11-16", "V5.16-MANUAL-TEMPO-2026-11-16", "V5.17-PROTECAO-2026-11-16", "V5.18-PCA13-2026-11-17", "V5.19-UNIFICADO-2026-11-17", "V5.20-EXPRESSOES-2026-11-17", "V5.21-TESTA25-VERTICAL9-2026-11-17", "V5.22-FILA-TEMPORARIA-2026-11-17", "V5.23-MANUTENCAO25-2026-11-18", "V5.24-SEGURANCA-TEMP-2026-11-18", "V5.25-FLUXO-SIMPLES-2026-11-18","V5.26-TEMPOS-GLOBAIS-2026-11-19","V5.27-VERTICAL10-2026-11-23","V5.28-INMP441-2026-11-23","V5.29-MIC131427-2026-11-23","V5.30-HORIZONTAL9-2026-11-24"}):
                self.observation = {"state": "identity_mismatch", "observed_at": time.time()}
                return self.snapshot()
            else:
                # Monta a leitura completa antes de publicar: nada de estado pela metade.
                observation = {"state": "connected", "observed_at": time.time(),
                                    **{k: result.get(k) for k in ["firmware", "mac", "manutencao",
                                       "atuadores_habilitados", "pca_inicializada", "armado", "uptime_ms", "reset_reason"]}}
                if result.get("firmware") in {"V5.11-PWM-2026-11-16", "V5.12-BANCADA-H-2026-11-16", "V5.13-BANCADA-PCA-2026-11-16", "V5.14-SLIDER-PCA-2026-11-16", "V5.15-EDITOR-60S-2026-11-16", "V5.16-MANUAL-TEMPO-2026-11-16", "V5.17-PROTECAO-2026-11-16", "V5.18-PCA13-2026-11-17", "V5.19-UNIFICADO-2026-11-17", "V5.20-EXPRESSOES-2026-11-17", "V5.21-TESTA25-VERTICAL9-2026-11-17", "V5.22-FILA-TEMPORARIA-2026-11-17", "V5.23-MANUTENCAO25-2026-11-18", "V5.24-SEGURANCA-TEMP-2026-11-18", "V5.25-FLUXO-SIMPLES-2026-11-18","V5.26-TEMPOS-GLOBAIS-2026-11-19","V5.27-VERTICAL10-2026-11-23","V5.28-INMP441-2026-11-23","V5.29-MIC131427-2026-11-23","V5.30-HORIZONTAL9-2026-11-24"}:
                    pwm = self.transport(config, "/api/servos/status")
                    if pwm.get("firmware") != result["firmware"] or pwm.get("mac", "").upper() != result["mac"].upper():
                        raise ValueError("Identidade PWM diferente")
                    observation["alimentacao"] = pwm.get("alimentacao")
                    observation.update({k: pwm.get(k) for k in ["pwm_api", "boot_id", "ultimo_comando",
                                             "estado_pwm", "canais_off_ultima_conferencia", "sessao_max_ms",
                                             "manual_api", "sessao_pwm", "manual_eixo", "posicoes_comandadas", "alvos", "mandibula_bloqueada", "slider_api", "slider_ativo", "slider_passo_ms", "slider_watchdog_ms", "limites_pca", "velocidade_min", "velocidade_max", "duracoes_permitidas_s", "externos_manual_api", "externo_manual", "externos", "mandibula_protecao", "unificado", "seguranca"]})
                self.observation = observation
        except Exception:
            # Nao devolver mensagens que possam conter token/configuracao privada.
            self.observation = {"state": "unavailable", "observed_at": time.time(),
                                "incerto": self.observation.get("incerto", False)}
        return self.snapshot()

    def read_events(self):
        with self.control_lock:
            status=self.refresh()
            if status['head'].get('firmware') not in {'V5.13-BANCADA-PCA-2026-11-16','V5.14-SLIDER-PCA-2026-11-16','V5.15-EDITOR-60S-2026-11-16','V5.16-MANUAL-TEMPO-2026-11-16','V5.17-PROTECAO-2026-11-16','V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'}:
                raise ValueError('Historico disponivel apenas na V5.13.')
            cfg=json.loads(self.config_path.read_text(encoding='utf-8-sig'))
            try:return self.transport(cfg,'/api/bancada/eventos')
            except Exception:raise ValueError('Historico indisponivel; nenhuma atuacao enviada.') from None

    def observe_unified_ack(self,ack):
        # Chamado sob control_lock, apos validacao de identidade/boot/seq/sessao.
        enabled=ack['atuadores_habilitados'] is True
        meta=({'reset_reason':self.observation.get('reset_reason')}
              if self.observation.get('boot_id')==ack.get('boot_id') else {})
        self.observation={**meta,**ack,'state':'connected','observed_at':time.time(),
                          'manutencao':not enabled,'pca_inicializada':enabled,'armado':False}
        return self.snapshot()

    def control_head(self, action, confirmation, duration_s=60):
        if type(duration_s) is not int or duration_s not in {15,30,60,120,300}:raise ValueError("Duracao invalida.")
        with self.control_lock:
            if not self.locally_approved():
                raise ValueError("Liberacao fisica de bancada ainda nao concedida neste backend.")
            if action not in {"habilitar", "desabilitar_pwm"} or confirmation != "PCA_E_MANDIBULA_CONFERIDAS":
                raise ValueError("Acao ou confirmacao invalida.")
            result = self.refresh()
            if not result["can_control_head_pwm"]:
                raise ValueError("Cabeca sem identidade/capacidade PWM confirmada.")
            config = json.loads(self.config_path.read_text(encoding="utf-8-sig"))
            head = result["head"]
            if type(head.get("boot_id")) is not int or type(head.get("ultimo_comando")) is not int:
                raise ValueError("Sessao PWM invalida.")
            selectable=head.get('firmware') in {'V5.16-MANUAL-TEMPO-2026-11-16','V5.17-PROTECAO-2026-11-16','V5.18-PCA13-2026-11-17','V5.19-UNIFICADO-2026-11-17','V5.20-EXPRESSOES-2026-11-17','V5.21-TESTA25-VERTICAL9-2026-11-17','V5.22-FILA-TEMPORARIA-2026-11-17','V5.23-MANUTENCAO25-2026-11-18','V5.24-SEGURANCA-TEMP-2026-11-18','V5.25-FLUXO-SIMPLES-2026-11-18','V5.26-TEMPOS-GLOBAIS-2026-11-19','V5.27-VERTICAL10-2026-11-23','V5.28-INMP441-2026-11-23','V5.29-MIC131427-2026-11-23','V5.30-HORIZONTAL9-2026-11-24'} and head.get('pwm_api')==2
            if action=='habilitar' and duration_s!=60 and not selectable:raise ValueError('Seletor de tempo exige V5.16.')
            # Exatamente uma tentativa. Timeout pode significar comando aplicado;
            # nao repetir habilitacao nem mandar neutros automaticamente.
            command={"acao":action,"confirmacao":confirmation,"boot_id":head["boot_id"],"comando_id":head["ultimo_comando"]+1}
            if selectable and action=='habilitar':command['duracao_s']=duration_s
            try:
                self.transport(config, "/api/servos/controle", command)
            except Exception:
                self.observation = {"state": "unavailable", "observed_at": time.time()}
                raise ValueError("Sem confirmacao do comando. Nao houve repeticao; confira a cabeca e o prazo local informado no painel.") from None
            return self.refresh()

"""Inspecao offline da V5.11. Nao comprova sinais eletricos ou movimento."""
from pathlib import Path
import re
import unittest

BASE=Path(__file__).resolve().parents[1]/'firmware/cabeca'
OLD=BASE/'ROBERTAO_CABECA_V5_10_DIAGNOSTICO_2026_11_16'
NEW=BASE/'ROBERTAO_CABECA_V5_11_PWM_2026_11_16'


class FirmwarePWM(unittest.TestCase):
    def test_calibrations_and_existing_handlers_preserved(self):
        old=(OLD/(OLD.name+'.ino')).read_text(encoding='utf-8')
        new=(NEW/(NEW.name+'.ino')).read_text(encoding='utf-8')
        constants=re.findall(r'^constexpr (?:uint\d+_t|int\d+_t|float|bool)\s+\w+\s*=\s*[^;]+;',old,re.M)
        self.assertGreater(len(constants),50)
        for line in constants: self.assertIn(line,new)
        for pattern in [r'const ServoConfig servos\[TOTAL_SERVOS\] = \{.*?\n\};',
                        r'ServoExterno externos\[TOTAL_EXTERNOS\] = \{.*?\n\};',
                        r'void executarComando\(uint8_t comando\) \{.*?\n\}']:
            self.assertEqual(re.search(pattern,old,re.S).group(),re.search(pattern,new,re.S).group())

    def test_boot_stays_without_pca(self):
        source=(NEW/(NEW.name+'.ino')).read_text(encoding='utf-8')
        boot=source.split('void setup() {')[1].split('void loop() {')[0]
        for action in ['Wire.begin','desabilitarPwmCabeca(','.attach(', 'ativarAtuadoresConferidos(']:
            self.assertNotIn(action,boot)

    def test_full_off_checks_each_channel_and_reports_uncertainty(self):
        source=(NEW/'servos_pwm.h').read_text(encoding='utf-8')
        disable=source.split('bool desabilitarPwmCabeca(bool tentarBarramento) {')[1].split('void cuidarSessaoPwm')[0]
        self.assertIn('0xFD',disable)
        self.assertIn('0x09 + 4 * canal',disable)
        self.assertIn('canal < 16',disable)
        self.assertIn('pwmCanaisOff == 16',disable)
        self.assertIn('falha_pca_desconhecida',disable)
        self.assertNotIn('pwm.begin',disable)
        self.assertNotIn('.attach(',disable)
        self.assertLess(disable.index('atuadoresHabilitados = false'),disable.index('Wire.beginTransmission'))

    def test_deadline_nonce_and_authentication_are_local(self):
        source=(NEW/'servos_pwm.h').read_text(encoding='utf-8')
        for guard in ['PWM_SESSAO_MAX_MS = 20000','WiFi.status() != WL_CONNECTED',
                      'boot != pwmBootId','comando <= pwmUltimoComando','autorizarTrackingHttp()']:
            self.assertIn(guard,source)
        main=(NEW/(NEW.name+'.ino')).read_text(encoding='utf-8')
        loop=main.split('void loop() {')[1]
        self.assertLess(loop.index('cuidarSessaoPwm(agora)'),loop.index('cuidarServidorControle()'))
        self.assertEqual(source.count('static_assert('),3)


if __name__=='__main__':unittest.main()

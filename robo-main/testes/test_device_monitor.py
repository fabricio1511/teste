import unittest

from painel_robertao.conexoes import DeviceMonitor


class MonitorTransitions(unittest.TestCase):
    def test_supply_reports_only_confirmed_measurements_and_preserves_previous_boot(self):
        monitor = DeviceMonitor()
        def record(at, boot, measurement, state="connected"):
            monitor.observe({"braco_d":dict(observed_at=at, state=state, boot_id=boot, alimentacao=measurement)})
            return monitor.snapshot()["devices"]["braco_d"]
        sample = dict(api=1,valida=True,linha="5v",atual_mv=4930,minimo_boot_mv=4230)
        self.assertIsNone(record(1, 42, {**sample,"valida":False})["supply"])
        self.assertEqual(record(2, 42, sample)["supply"]["boot_min_mv"],4230)
        self.assertIsNone(record(3, None, sample, "unavailable")["supply"])
        new = record(4, 43, {**sample,"minimo_boot_mv":4800})
        self.assertEqual(new["supply"]["boot_min_mv"],4800)
        self.assertEqual(new["previous_boot_supply"]["boot_min_mv"],4230)
        events = monitor.snapshot()["events"]
        drops = [event for event in events if event["kind"] == "supply_drop"]
        self.assertEqual([(event["boot_id"],event["millivolts"]) for event in drops],[(42,700)])
        reboot = next(event for event in events if event["kind"] == "reboot")
        self.assertEqual(reboot["previous_supply"]["boot_min_mv"],4230)

    def test_trace_survives_network_loss_but_is_not_reused_for_new_boot(self):
        monitor=DeviceMonitor()
        monitor.observe({"braco_e":dict(observed_at=1,state="connected",boot_id=42,
                                     diagnostico_api=1,eventos=[{"motivo":"perda_wifi"}])})
        monitor.observe({"braco_e":dict(observed_at=2,state="unavailable")})
        latest=monitor.snapshot()["devices"]["braco_e"]
        self.assertEqual(latest["events_boot"],42)
        self.assertEqual(latest["events_in_device"],[{"motivo":"perda_wifi"}])
        monitor.observe({"braco_e":dict(observed_at=3,state="connected",boot_id=43,reset_reason=9)})
        self.assertEqual(monitor.snapshot()["devices"]["braco_e"]["events_in_device"],[])

    def test_timeout_is_not_reboot_and_firmware_pause_keeps_its_reason(self):
        monitor = DeviceMonitor()

        def record(at, **values):
            monitor.observe({"braco_d":dict(observed_at=at, **values)})

        record(1, state="connected", boot_id=10, ativa=True)
        record(2, state="unavailable")
        record(3, state="connected", boot_id=10, pausada=True, motivo="perda_contato")
        events = monitor.snapshot()["events"]
        self.assertNotIn("reboot", [event["kind"] for event in events])
        self.assertEqual(events[-1]["reason"], "perda_contato")
        record(4, state="connected", boot_id=12, reset_reason=9)
        record(3, state="unavailable")  # Out-of-order read must not overwrite it.
        report = monitor.snapshot()
        reboot = next(event for event in report["events"] if event["kind"] == "reboot")
        self.assertEqual((reboot["old"], reboot["new"], reboot["reset_reason"]), (10,12,9))
        self.assertEqual(report["devices"]["braco_d"]["state"], "connected")

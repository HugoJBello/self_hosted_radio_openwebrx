"""Safety and recovery behavior without unplugging hardware."""
from pathlib import Path
import sys
import tempfile
import json
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from usb_recovery import RecoveryPolicy, UsbIdentity, find_receiver, receiver_enabled

OLD = UsbIdentity('1-2.4', '1', '43', '41571653')
NEW = UsbIdentity('3-1', '3', '9', '41571653')


class UsbRecoveryTests(unittest.TestCase):
    def policy(self, **kwargs):
        policy = RecoveryPolicy(started_at=0, startup_seconds=0, **kwargs)
        self.assertIsNone(policy.observe(0, OLD, True))
        self.assertIsNone(policy.observe(10, OLD, True))
        return policy

    def test_selects_serial_on_any_bus_and_ignores_other_dongles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, serial in [('1-1', 'another-radio'), ('3-1', NEW.serial)]:
                node = root / name
                node.mkdir()
                for field, value in {'idVendor': '0bda', 'idProduct': '2838', 'serial': serial,
                                     'busnum': '3', 'devnum': '9'}.items():
                    (node / field).write_text(value + '\n')
            self.assertEqual(find_receiver(NEW.serial, root), NEW)
            (root / '3-1/serial').unlink()  # Enumeration can be incomplete.
            self.assertIsNone(find_receiver(NEW.serial, root))

    def test_admin_disabled_or_different_receiver_is_not_restarted(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'settings.json'
            source = {'type': 'rtl_sdr', 'device': OLD.serial}
            settings.write_text(json.dumps({'sdrs': {'rtlsdr': source}}))
            self.assertTrue(receiver_enabled(OLD.serial, settings))
            self.assertFalse(receiver_enabled('another-radio', settings))
            source['enabled'] = False
            settings.write_text(json.dumps({'sdrs': {'rtlsdr': source}}))
            self.assertFalse(receiver_enabled(OLD.serial, settings))
            settings.write_text('{')
            self.assertFalse(receiver_enabled(OLD.serial, settings))

    def test_healthy_start_does_not_restart(self):
        policy = self.policy()
        for now in range(15, 600, 5):
            self.assertIsNone(policy.observe(now, OLD, True))

    def test_missing_usb_never_causes_restart_loop(self):
        policy = self.policy()
        for now in range(15, 600, 5):
            self.assertIsNone(policy.observe(now, None, False))

    def test_replug_waits_for_stable_new_port_then_restarts_once(self):
        policy = self.policy()
        policy.observe(15, None, False)
        self.assertIsNone(policy.observe(20, NEW, False))
        self.assertIsNone(policy.observe(25, NEW, False))
        self.assertIn('USB', policy.observe(30, NEW, False))
        for now in range(35, 180, 5):
            self.assertIsNone(policy.observe(now, NEW, True))

    def test_reenumeration_detected_even_if_absence_was_between_polls(self):
        policy = self.policy()
        changed = UsbIdentity(OLD.port, OLD.bus, '44', OLD.serial)
        self.assertIsNone(policy.observe(15, changed, True))
        self.assertIn('USB', policy.observe(25, changed, True))

    def test_same_address_after_observed_disconnect_is_recovered(self):
        policy = self.policy()
        policy.observe(15, None, False)
        policy.observe(20, OLD, False)
        self.assertIn('USB', policy.observe(30, OLD, False))

    def test_failed_source_recovers_without_usb_address_change(self):
        policy = self.policy()
        self.assertIsNone(policy.observe(15, OLD, False))
        self.assertIsNone(policy.observe(20, OLD, False))
        self.assertIn('health', policy.observe(25, OLD, False))

    def test_slow_boot_is_given_grace_and_persistent_faults_back_off(self):
        policy = RecoveryPolicy(started_at=0)
        for now in range(0, 45, 5):
            self.assertIsNone(policy.observe(now, OLD, False))
        self.assertIsNotNone(policy.observe(45, OLD, False))
        for now in range(50, 105, 5):
            self.assertIsNone(policy.observe(now, OLD, False))
        self.assertIsNotNone(policy.observe(105, OLD, False))
        self.assertEqual(policy.next_attempt, 225)
        self.assertEqual(policy.retry_delay, 240)

    def test_manual_stop_is_respected(self):
        policy = self.policy()
        for now in range(15, 600, 5):
            self.assertIsNone(policy.observe(now, NEW, False, wanted=False))
        self.assertEqual(policy.failures, 0)


if __name__ == '__main__':
    unittest.main()

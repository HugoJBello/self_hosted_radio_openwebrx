"""Safety and recovery behavior without unplugging hardware."""
from pathlib import Path
import sys
import tempfile
import json
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from usb_recovery import (RecoveryPolicy, RecoveryManager, UsbIdentity, UsbSelector,
                          enabled_sources, find_receiver, inspect_sources, source_availability)

OLD = UsbIdentity('1-2.4', '1', '43', 'RTL-A', '0bda', '2838')
NEW = UsbIdentity('3-1', '3', '9', 'RTL-A', '0bda', '2838')
AIR = UsbIdentity('2-1', '2', '4', 'AIR-B', '03eb', '800c')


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

    def test_enabled_sources_are_not_restricted_to_rtl(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'settings.json'
            sources = {'rtl': source('rtl_sdr', OLD.serial, 'RTL'),
                       'air': source('airspyhf', AIR.serial, 'Airspy'),
                       'rsp': {**source('sdrplay', 'RSP-API', 'RSP'), 'enabled': False}}
            settings.write_text(json.dumps({'sdrs': sources}))
            self.assertEqual(set(enabled_sources(settings)), {'rtl', 'air'})
            settings.write_text('{')
            with self.assertRaises(ValueError):
                enabled_sources(settings)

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
        changed = UsbIdentity(OLD.port, OLD.bus, '44', OLD.serial, OLD.vendor, OLD.product)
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


def source(driver, serial, name):
    return {'type': driver, 'device': serial, 'name': name,
            'profiles': {'main': {'name': 'Main'}}}


class GenericReceiverTests(unittest.TestCase):
    def test_usb_serial_matching_is_brand_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            node = root / AIR.port
            node.mkdir()
            for field, value in {'idVendor': AIR.vendor, 'idProduct': AIR.product,
                                 'serial': AIR.serial, 'busnum': AIR.bus, 'devnum': AIR.device}.items():
                (node / field).write_text(value)
            self.assertEqual(find_receiver(AIR.serial, root), AIR)

    def test_serial_is_read_from_current_source_settings(self):
        entries = {'radio': {'serial_from': 'device'}}
        states = inspect_sources({'radio': source('rtl_sdr', OLD.serial, 'Receiver')}, entries, (OLD, AIR), {})
        self.assertEqual(states['radio'].usb, (OLD,))
        states = inspect_sources({'radio': source('airspyhf', AIR.serial, 'Receiver')}, entries, (OLD, AIR), {})
        self.assertEqual(states['radio'].usb, (AIR,))

    def test_vid_pid_can_identify_device_without_serial(self):
        device = UsbIdentity('4-1', '4', '2', '', '1df7', '3000')
        states = inspect_sources({'rsp': source('sdrplay', None, 'RSP')},
                                 {'rsp': {'vendor': '1df7', 'product': '3000'}}, (OLD, device), {})
        self.assertEqual(states['rsp'].usb, (device,))

    def test_driver_serial_not_exposed_in_usb_uses_health_fallback(self):
        states = inspect_sources({'rsp': source('sdrplay', 'API-SERIAL', 'RSP')}, {}, (AIR,), {})
        self.assertIsNone(states['rsp'].selector)
        self.assertIsNotNone(states['rsp'].identity)
        manager = RecoveryManager()
        for now in range(0, 45, 5):
            self.assertIsNone(manager.observe(now, states, {'rsp': False}))
        self.assertIn('health', manager.observe(45, states, {'rsp': False})[1])

    def test_auto_matching_remembers_usb_when_disconnected(self):
        bindings = {}
        sources = {'air': source('airspyhf', AIR.serial, 'Airspy')}
        self.assertEqual(inspect_sources(sources, {}, (AIR,), bindings)['air'].usb, (AIR,))
        state = inspect_sources(sources, {}, (), bindings)['air']
        self.assertIsNotNone(state.selector)
        self.assertIsNone(state.identity)

    def test_index_is_not_mistaken_for_serial_and_network_sources_work(self):
        states = inspect_sources({'rtl': source('rtl_sdr', '0', 'RTL'),
                                  'net': source('rtl_tcp', None, 'Remote')}, {}, (OLD,), {})
        self.assertTrue(all(state.selector is None for state in states.values()))
        self.assertEqual(source_availability(states, [{'name': 'RTL'}, {'name': 'Remote'}]),
                         {'rtl': True, 'net': True})

    def test_dynamic_health_count_and_disabled_receivers(self):
        sources = {'rtl': source('rtl_sdr', OLD.serial, 'RTL'),
                   'air': source('airspyhf', AIR.serial, 'Airspy')}
        states = inspect_sources(sources, {}, (OLD, AIR), {})
        self.assertTrue(all(source_availability(states, [{'name': 'RTL'}, {'name': 'Airspy'}]).values()))
        self.assertEqual(source_availability(states, [{'name': 'Airspy'}]), {'rtl': False, 'air': True})
        self.assertEqual(source_availability({}, []), {})

    def test_absent_receiver_does_not_restart_working_second_receiver(self):
        sources = {'rtl': source('rtl_sdr', OLD.serial, 'RTL'),
                   'air': source('airspyhf', AIR.serial, 'Airspy')}
        entries = {'rtl': {'serial_from': 'device'}, 'air': {'serial_from': 'device'}}
        states = inspect_sources(sources, entries, (AIR,), {})
        manager = RecoveryManager()
        for now in range(0, 180, 5):
            self.assertIsNone(manager.observe(now, states, {'rtl': False, 'air': True}))
        returned = inspect_sources(sources, entries, (NEW, AIR), {})
        self.assertIsNone(manager.observe(180, returned, {'rtl': False, 'air': True}))
        self.assertIsNone(manager.observe(185, returned, {'rtl': False, 'air': True}))
        action = manager.observe(190, returned, {'rtl': False, 'air': True})
        self.assertEqual(action[0].source_id, 'rtl')
        self.assertIsNone(manager.observe(195, returned, {'rtl': True, 'air': True}))

    def test_simultaneous_returns_share_one_restart_and_cooldown(self):
        sources = {'rtl': source('rtl_sdr', OLD.serial, 'RTL'),
                   'air': source('airspyhf', AIR.serial, 'Airspy')}
        entries = {key: {'serial_from': 'device'} for key in sources}
        absent = inspect_sources(sources, entries, (), {})
        present = inspect_sources(sources, entries, (OLD, AIR), {})
        manager = RecoveryManager()
        for now in range(0, 60, 5):
            self.assertIsNone(manager.observe(now, absent, {'rtl': False, 'air': False}))
        self.assertIsNone(manager.observe(60, present, {'rtl': False, 'air': False}))
        self.assertIsNone(manager.observe(65, present, {'rtl': False, 'air': False}))
        self.assertIsNotNone(manager.observe(70, present, {'rtl': False, 'air': False}))
        for now in range(75, 130, 5):
            self.assertIsNone(manager.observe(now, present, {'rtl': False, 'air': False}))

    def test_source_disabled_while_waiting_does_not_restart_later(self):
        manager = RecoveryManager()
        states = inspect_sources({'air': source('airspyhf', AIR.serial, 'Airspy')}, {}, (AIR,), {})
        manager.observe(0, states, {'air': False})
        self.assertIsNone(manager.observe(100, {}, {}))
        self.assertEqual(manager.policies, {})

    def test_auxiliary_driver_service_is_configurable_and_protected(self):
        sources = {'rsp': source('sdrplay', None, 'RSP')}
        states = inspect_sources(sources, {'rsp': {'restart_services': ['sdrplay']}}, (), {})
        self.assertEqual(states['rsp'].restart_services, ('sdrplay',))
        for forbidden in ('usb-recovery', 's6rc-oneshot-runner', '../openwebrx'):
            with self.assertRaises(ValueError):
                inspect_sources(sources, {'rsp': {'restart_services': [forbidden]}}, (), {})

    def test_unrelated_usb_change_does_not_affect_receiver_identity(self):
        sources = {'rtl': source('rtl_sdr', OLD.serial, 'RTL')}
        before = inspect_sources(sources, {}, (OLD,), {})
        after = inspect_sources(sources, {}, (OLD, AIR), {})
        self.assertEqual(before['rtl'].identity, after['rtl'].identity)


if __name__ == '__main__':
    unittest.main()

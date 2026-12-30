#!/usr/bin/env python3
"""Recover configured SDR sources, with optional brand-independent USB matching."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import time
import urllib.request

LOG = logging.getLogger('usb-recovery')
SERVICE = '/run/service/openwebrx'
SETTINGS = Path('/var/lib/openwebrx/settings.json')


@dataclass(frozen=True)
class UsbIdentity:
    port: str
    bus: str
    device: str
    serial: str
    vendor: str = ''
    product: str = ''


@dataclass(frozen=True)
class UsbSelector:
    serial: str = ''
    vendor: str = ''
    product: str = ''

    def matches(self, device):
        return (bool(self.serial or self.vendor or self.product)
                and (not self.serial or self.serial.casefold() == device.serial.casefold())
                and (not self.vendor or self.vendor == device.vendor)
                and (not self.product or self.product == device.product))


def usb_devices(root=Path('/sys/bus/usb/devices')):
    devices = []
    for node in sorted(root.glob('*')):
        try:
            read = lambda name: (node / name).read_text().strip()
            vendor, product = read('idVendor').lower(), read('idProduct').lower()
            serial = read('serial') if (node / 'serial').exists() else ''
            devices.append(UsbIdentity(node.name, read('busnum'), read('devnum'), serial, vendor, product))
        except OSError:
            continue  # Enumeration/removal can race any of the sysfs reads.
    return tuple(devices)


def find_receiver(serial, root=Path('/sys/bus/usb/devices')):
    return next((device for device in usb_devices(root) if UsbSelector(serial=serial).matches(device)), None)


def enabled_sources(settings=SETTINGS):
    sources = json.loads(settings.read_text())['sdrs']
    if not isinstance(sources, dict):
        raise ValueError('settings.sdrs must be an object')
    return {key: value for key, value in sources.items()
            if value.get('enabled', True) and value.get('type') and value.get('profiles')}


def recovery_config():
    path = Path(os.environ.get('USB_RECOVERY_CONFIG', '/etc/openwebrx-usb-recovery.json'))
    if not path.exists():
        return {}
    entries = json.loads(path.read_text()).get('sources', {})
    if not isinstance(entries, dict) or any(not isinstance(value, dict) for value in entries.values()):
        raise ValueError('Recovery sources must map source IDs to objects')
    return entries


def serial_candidate(source):
    for field in ('serial', 'serial_number', 'device'):
        value = str(source.get(field) or '').strip()
        match = re.search(r'(?:^|,)\s*serial\s*=\s*([^,]+)', value)
        if match:
            value = match.group(1).strip()
        # Short numbers are device indexes, not stable serial numbers.
        if re.fullmatch(r'[A-Za-z0-9_-]+', value) and not (value.isdigit() and int(value) < 256):
            return value
    return ''


def selector_for(source_id, source, entry, devices, bindings):
    if entry.get('health_only'):
        return None
    if any(field in entry for field in ('serial', 'serial_from', 'vendor', 'product')):
        serial = str(entry.get('serial') or source.get(entry.get('serial_from'), '') or '').strip()
        if 'serial_from' in entry and (not serial or serial.isdigit() and int(serial) < 256):
            return None  # The source was changed to an index or a driver without this field.
        vendor, product = str(entry.get('vendor', '')).lower(), str(entry.get('product', '')).lower()
        if any(value and not re.fullmatch('[0-9a-f]{4}', value) for value in (vendor, product)):
            raise ValueError('USB vendor/product must contain four hex digits')
        return UsbSelector(serial, vendor, product)
    candidate = UsbSelector(serial=serial_candidate(source))
    binding = (source.get('type'), candidate)
    # Do not assume a driver's serial is necessarily the USB descriptor serial.
    # If never matched, use source-health recovery instead of waiting forever.
    if candidate.serial and (bindings.get(source_id) == binding
                             or any(candidate.matches(device) for device in devices)):
        bindings[source_id] = binding
        return candidate
    bindings.pop(source_id, None)
    return None


@dataclass(frozen=True)
class SourceState:
    source_id: str
    driver: str
    name: str
    selector: UsbSelector | None
    usb: tuple
    restart_services: tuple

    @property
    def identity(self):
        if self.selector is not None:
            return self.usb or None
        return ('source-health', self.source_id, self.driver)


def inspect_sources(sources, entries, devices, bindings):
    states = {}
    for source_id, source in sources.items():
        entry = entries.get(source_id, {})
        selector = selector_for(source_id, source, entry, devices, bindings)
        matches = tuple(device for device in devices if selector and selector.matches(device))
        services = entry.get('restart_services', [])
        if not isinstance(services, list) or any(
            not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name)
            or name.startswith('s6') or name in ('usb-recovery', 'openwebrx') for name in services
        ):
            raise ValueError('Invalid auxiliary supervisor service')
        states[source_id] = SourceState(source_id, source['type'], source.get('name', source_id),
                                        selector, matches, tuple(dict.fromkeys(services)))
    return states


def fetch_status():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8073/status.json', timeout=3) as response:
            status = json.load(response)['sdrs']
        return status if isinstance(status, list) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def source_availability(states, status):
    counts = Counter(item.get('name') for item in status or [])
    available = {}
    # If names repeat, allocate available entries to physically present devices first.
    ordered = sorted(states.values(), key=lambda state: 0 if state.usb else 1 if state.selector is None else 2)
    for state in ordered:
        present = state.selector is None or bool(state.usb)
        available[state.source_id] = status is not None and present and counts[state.name] > 0
        if available[state.source_id]:
            counts[state.name] -= 1
    return available


@dataclass
class RecoveryPolicy:
    started_at: float
    settle_seconds: float = 10
    startup_seconds: float = 45
    cooldown_seconds: float = 60
    failure_limit: int = 3
    candidate: object = None
    candidate_since: float = 0
    accepted: object = None
    saw_missing: bool = False
    failures: int = 0
    next_attempt: float = 0
    retry_delay: float = 0

    def __post_init__(self):
        self.next_attempt = self.started_at + self.startup_seconds
        self.retry_delay = self.cooldown_seconds

    def observe(self, now, device, healthy, wanted=True):
        if not wanted:
            self.failures = 0
            return None
        if device is None:
            self.saw_missing = True
            self.candidate = None
            self.failures = 0
            return None
        if device != self.candidate:
            self.candidate, self.candidate_since = device, now
            self.failures = 0
            return None
        if now - self.candidate_since < self.settle_seconds:
            return None
        changed = self.saw_missing or (self.accepted is not None and device != self.accepted)
        if self.accepted is None and not changed:
            self.accepted = device
        self.failures = 0 if healthy else self.failures + 1
        if healthy and not changed and now >= self.next_attempt:
            self.retry_delay = self.cooldown_seconds
        if now < self.next_attempt or (not changed and self.failures < self.failure_limit):
            return None
        reason = 'receiver returned or USB identity changed' if changed else 'receiver/source health failed repeatedly'
        self.accepted, self.saw_missing, self.failures = device, False, 0
        self.next_attempt = now + self.retry_delay
        self.retry_delay = min(self.retry_delay * 2, 300)
        return reason


class RecoveryManager:
    def __init__(self):
        self.policies = {}
        self.next_attempt = 0

    def observe(self, now, states, available, wanted=True):
        self.policies = {key: value for key, value in self.policies.items() if key in states}
        action = None
        for key, state in states.items():
            policy = self.policies.setdefault(key, RecoveryPolicy(started_at=now))
            policy.next_attempt = max(policy.next_attempt, self.next_attempt)
            reason = policy.observe(now, state.identity, available.get(key, False), wanted and action is None)
            if reason:
                action = (state, reason)
                self.next_attempt = policy.next_attempt
        if action:
            # One app restart covers all current receivers; do not restart once per source.
            for key, policy in self.policies.items():
                policy.next_attempt = max(policy.next_attempt, self.next_attempt)
                policy.failures = 0
                if states[key].identity is not None:
                    policy.accepted = states[key].identity
                    policy.saw_missing = False
        return action


def service_wanted(service=SERVICE):
    try:
        result = subprocess.run(
            ['/command/s6-svstat', '-o', 'wantedup', service],
            capture_output=True, text=True, timeout=3, check=False,
        )
        return result.returncode == 0 and result.stdout.strip() == 'true'
    except (OSError, subprocess.SubprocessError):
        return False


def app_process_groups(service=SERVICE):
    result = subprocess.run(
        ['/command/s6-svstat', '-o', 'pid', service],
        capture_output=True, text=True, timeout=3, check=True,
    )
    root_pid = int(result.stdout.strip())
    processes = {}
    for node in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = node.read_text().rpartition(')')[2].split()
            processes[int(node.parent.name)] = (int(fields[1]), int(fields[2]))
        except (OSError, ValueError, IndexError):
            continue
    if root_pid <= 1 or root_pid not in processes:
        raise RuntimeError('Supervised receiver PID is not available')
    descendants = {root_pid}
    while True:
        expanded = descendants | {pid for pid, (parent, _) in processes.items() if parent in descendants}
        if expanded == descendants:
            break
        descendants = expanded
    groups = {processes[pid][1] for pid in descendants}
    if groups & {0, 1, os.getpgrp(), os.getpgid(1)}:
        raise RuntimeError('Refusing to signal a supervisor or recovery process group')
    return groups


def signal_groups(groups, sig):
    for group in groups:
        try:
            os.killpg(group, sig)
        except ProcessLookupError:
            pass


def groups_alive(groups):
    for group in groups:
        try:
            os.killpg(group, 0)
            return True
        except ProcessLookupError:
            continue
    return False


def restart_receiver(reason, source, stopped):
    LOG.warning('source=%s driver=%s: %s; restarting receiver', source.source_id, source.driver, reason)
    services = [SERVICE] + [f'/run/service/{name}' for name in source.restart_services
                            if service_wanted(f'/run/service/{name}')]
    groups = set().union(*(app_process_groups(service) for service in services))
    # Stop supervision first: the image runner can exit before its Python child.
    stopped_services = []
    try:
        for service in services:
            subprocess.run(['/command/s6-svc', '-d', service], timeout=5, check=True)
            stopped_services.append(service)
        signal_groups(groups, signal.SIGTERM)
        deadline = time.monotonic() + 10
        while groups_alive(groups) and time.monotonic() < deadline and not stopped.is_set():
            stopped.wait(0.2)
        if groups_alive(groups):
            LOG.warning('Finishing stuck receiver children before starting again')
            signal_groups(groups, signal.SIGKILL)
    finally:
        if not stopped.is_set():
            # Start auxiliary driver daemons before the receiver.
            for service in reversed(stopped_services):
                subprocess.run(['/command/s6-svc', '-u', service], timeout=5, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', action='store_true', help='Report detection and health without restarting anything')
    parser.add_argument('--healthcheck', action='store_true', help='Check all configured and enabled receivers')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s: %(message)s')
    if args.probe or args.healthcheck:
        try:
            states = inspect_sources(enabled_sources(), recovery_config(), usb_devices(), {})
            status = fetch_status()
            available = source_availability(states, status)
            if args.probe:
                print(json.dumps({'sources': {key: {
                    'driver': state.driver, 'name': state.name,
                    'selector': state.selector.__dict__ if state.selector else None,
                    'usb': [device.__dict__ for device in state.usb],
                    'available': available[key], 'restart_services': state.restart_services,
                } for key, state in states.items()}, 'receiver_healthy': status is not None and all(available.values()),
                    'service_wanted': service_wanted()}))
            if args.healthcheck and (status is None or not all(available.values())):
                raise SystemExit(1)
        except (OSError, ValueError, KeyError, TypeError) as error:
            LOG.error('Cannot inspect configured receivers: %s', error)
            raise SystemExit(1)
        return
    stopped = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopped.set())
    manager, bindings, previous = RecoveryManager(), {}, {}
    LOG.info('Monitoring configured SDRs; poll=5s settle=10s startup=45s cooldown=60..300s')
    while not stopped.is_set():
        try:
            sources = enabled_sources()
            states = inspect_sources(sources, recovery_config(), usb_devices(), bindings)
            available = source_availability(states, fetch_status())
            summary = {key: (state.driver, 'USB present' if state.usb else
                             'USB absent; waiting' if state.selector else 'source-health recovery')
                       for key, state in states.items()}
            if summary != previous:
                LOG.info('Configured recovery sources: %s', summary)
                previous = summary
            action = manager.observe(time.monotonic(), states, available, service_wanted())
            if action and service_wanted() and not stopped.is_set():
                source, reason = action
                if source.source_id in enabled_sources():
                    restart_receiver(reason, source, stopped)
        except Exception:
            LOG.exception('Recovery check failed; will retry on the next poll')
        stopped.wait(5)
    LOG.info('Recovery monitor stopped')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Recover the supervised receiver after a USB replug or failed SDR source."""
import argparse
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request

LOG = logging.getLogger('usb-recovery')
SERVICE = '/run/service/openwebrx'


@dataclass(frozen=True)
class UsbIdentity:
    port: str
    bus: str
    device: str
    serial: str


def find_receiver(serial, root=Path('/sys/bus/usb/devices')):
    """Use a serial number, never a port, bus number, or device index."""
    for node in sorted(root.glob('*')):
        try:
            read = lambda name: (node / name).read_text().strip()
            if (read('idVendor').lower(), read('idProduct').lower()) != ('0bda', '2838'):
                continue
            if read('serial') == serial:
                return UsbIdentity(node.name, read('busnum'), read('devnum'), serial)
        except OSError:
            # Enumeration/removal can race any of the sysfs reads.
            continue
    return None


@dataclass
class RecoveryPolicy:
    started_at: float
    settle_seconds: float = 10
    startup_seconds: float = 45
    cooldown_seconds: float = 60
    failure_limit: int = 3
    candidate: UsbIdentity | None = None
    candidate_since: float = 0
    accepted: UsbIdentity | None = None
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
        reason = 'USB returned or changed address' if changed else 'receiver/source health failed repeatedly'
        self.accepted, self.saw_missing, self.failures = device, False, 0
        self.next_attempt = now + self.retry_delay
        self.retry_delay = min(self.retry_delay * 2, 300)
        return reason


def receiver_enabled(serial, settings=Path('/var/lib/openwebrx/settings.json')):
    try:
        sources = json.loads(settings.read_text())['sdrs'].values()
        return any(source.get('type') == 'rtl_sdr'
                   and str(source.get('device')) == serial
                   and source.get('enabled', True) for source in sources)
    except (OSError, ValueError, KeyError, TypeError):
        # Do not restart while settings are incomplete or being edited.
        return False


def receiver_healthy():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8073/status.json', timeout=3) as response:
            sources = json.load(response)['sdrs']
        expected = int(os.environ.get('HEALTHCHECK_SDR_DEVICES', '1'))
        return isinstance(sources, list) and len(sources) == expected and expected > 0
    except (OSError, ValueError, KeyError, TypeError, urllib.error.HTTPError):
        return False


def service_wanted():
    try:
        result = subprocess.run(
            ['/command/s6-svstat', '-o', 'wantedup', SERVICE],
            capture_output=True, text=True, timeout=3, check=False,
        )
        return result.returncode == 0 and result.stdout.strip() == 'true'
    except (OSError, subprocess.SubprocessError):
        return False


def app_process_groups():
    result = subprocess.run(
        ['/command/s6-svstat', '-o', 'pid', SERVICE],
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


def restart_receiver(reason, device, stopped):
    LOG.warning('%s; restarting receiver (USB %s bus=%s device=%s)', reason, device.port, device.bus, device.device)
    groups = app_process_groups()
    # The image runner can exit before its Python child. Stop supervision first,
    # then close every receiver process group so no old HTTP/USB handle survives.
    subprocess.run(['/command/s6-svc', '-d', SERVICE], timeout=5, check=True)
    try:
        signal_groups(groups, signal.SIGTERM)
        deadline = time.monotonic() + 10
        while groups_alive(groups) and time.monotonic() < deadline and not stopped.is_set():
            stopped.wait(0.2)
        if groups_alive(groups):
            LOG.warning('Finishing stuck receiver children before starting again')
            signal_groups(groups, signal.SIGKILL)
    finally:
        if not stopped.is_set():
            subprocess.run(['/command/s6-svc', '-u', SERVICE], timeout=5, check=True)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', action='store_true', help='Report detection and health without restarting anything')
    args = parser.parse_args()
    serial = os.environ.get('USB_RECOVERY_SERIAL', '41571653')
    if args.probe:
        device = find_receiver(serial)
        print(json.dumps({'usb': device.__dict__ if device else None,
                          'receiver_healthy': receiver_healthy(), 'receiver_enabled': receiver_enabled(serial),
                          'service_wanted': service_wanted()}))
        return
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s: %(message)s')
    stopped = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopped.set())
    policy = RecoveryPolicy(started_at=time.monotonic())
    LOG.info('Monitoring RTL-SDR serial=%s; poll=5s settle=10s startup=45s cooldown=60..300s', serial)
    presence = None
    while not stopped.is_set():
        try:
            device = find_receiver(serial)
            if bool(device) != presence:
                presence = bool(device)
                LOG.info('Expected USB %s', 'present' if device else 'absent; waiting without restarting')
            wanted = service_wanted() and receiver_enabled(serial)
            healthy = receiver_healthy() if device and wanted else False
            reason = policy.observe(time.monotonic(), device, healthy, wanted)
            if reason:
                # Recheck so intentional supervisor shutdown wins a race with recovery.
                if service_wanted() and receiver_enabled(serial) and not stopped.is_set():
                    restart_receiver(reason, device, stopped)
        except Exception:
            LOG.exception('Recovery check failed; will retry on the next poll')
        stopped.wait(5)
    LOG.info('Recovery monitor stopped')


if __name__ == '__main__':
    main()

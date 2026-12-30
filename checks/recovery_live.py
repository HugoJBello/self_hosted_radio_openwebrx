#!/usr/bin/env python3
"""Interrupt one configured connector to verify automatic recovery; temporarily stops reception."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request

import websocket


KILL_CONNECTOR = r'''
import os
import signal
import sys
target = sys.argv[1].encode()
pids = []
for name in os.listdir('/proc'):
    if not name.isdigit():
        continue
    try:
        with open('/proc/' + name + '/cmdline', 'rb') as source:
            args = source.read().split(b'\0')
    except OSError:
        continue
    if args and args[0].split(b'/')[-1].endswith(b'_connector') and target in args:
        pids.append(int(name))
assert len(pids) == 1, 'Expected one unambiguous connector with this device identifier'
os.kill(pids[0], signal.SIGKILL)
print('Stopped only the matching connector:', pids)
'''


def docker_exec(*args):
    return subprocess.check_output(['docker', 'exec', 'openwebrx', *args], text=True, timeout=10).strip()


def container_generation():
    return subprocess.check_output(
        ['docker', 'inspect', 'openwebrx', '--format', '{{.Id}} {{.State.StartedAt}}'],
        text=True, timeout=10,
    ).strip()


def app_pid():
    try:
        return docker_exec('/command/s6-svstat', '-o', 'pid', '/run/service/openwebrx')
    except subprocess.CalledProcessError:
        return ''


def healthy(name):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8073/status.json', timeout=3) as response:
            return any(source['name'] == name for source in json.load(response)['sdrs'])
    except (OSError, ValueError, KeyError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interrupt-receiver', action='store_true',
                        help='Explicitly allow stopping the selected connector')
    parser.add_argument('--source-id', help='Configured source ID; defaults to the first enabled source')
    args = parser.parse_args()
    if not args.interrupt_receiver:
        parser.error('This test interrupts reception; pass --interrupt-receiver to run it')
    configured = json.loads(Path('var/settings.json').read_text())['sdrs']
    selected = args.source_id or next((key for key, value in configured.items()
                                      if value.get('enabled', True) and value.get('profiles')), None)
    if selected not in configured:
        parser.error('No enabled source selected')
    source = configured[selected]
    identifier = str(source.get('device') or source.get('serial') or '')
    if not identifier or identifier.isdigit() and int(identifier) < 256:
        parser.error('The interruption test needs a stable device identifier; the recovery daemon does not require one')
    name = source.get('name', selected)
    files = [Path('var/settings.json'), Path('var/users.json')]
    saved = {path: hashlib.sha256(path.read_bytes()).digest() for path in files}
    ws = websocket.create_connection('ws://127.0.0.1:8073/ws/', timeout=10)
    try:
        ws.send('SERVER DE CLIENT client=openwebrx.js type=receiver')
        ws.send(json.dumps({'type': 'selectprofile', 'params': {
            'profile': selected + '|' + next(iter(source['profiles']))}}))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            message = ws.recv()
            if isinstance(message, bytes) and message[0] == 1:
                break
        else:
            raise RuntimeError('No FFT stream before interrupting the connector')
        before_pid = app_pid()
        before_generation = container_generation()
        print(docker_exec('python3', '-c', KILL_CONNECTOR, identifier), flush=True)
    finally:
        ws.settimeout(1)
        try:
            ws.close()
        except websocket.WebSocketException:
            pass
    started = time.monotonic()
    restarted = False
    last_update = -15
    while time.monotonic() - started < 150:
        elapsed = int(time.monotonic() - started)
        if elapsed - last_update >= 15:
            print('Waiting for automatic recovery:', elapsed, 'seconds; source healthy:', healthy(name), flush=True)
            last_update = elapsed
        pid = app_pid()
        if pid and pid != '0' and pid != before_pid:
            restarted = True
            if healthy(name):
                break
        time.sleep(2)
    assert restarted and healthy(name), 'Watchdog did not recover the failed source'
    assert container_generation() == before_generation, 'The entire container was restarted'
    assert all(hashlib.sha256(path.read_bytes()).digest() == digest for path, digest in saved.items())
    print('PASS: receiver recovered automatically; same container uptime; settings and users unchanged.', flush=True)


if __name__ == '__main__':
    main()

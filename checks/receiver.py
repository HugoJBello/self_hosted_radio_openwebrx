#!/usr/bin/env python3
"""Check real FFT/audio over the deployed subpath, with NR on/off/on."""
import collections
import json
import sys
import time
import urllib.request

import websocket

base = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8073/').rstrip('/') + '/'
for path in ('', 'compiled/receiver.js?v=20261222-plus', 'static/css/custom.css?v=20261222-plus', 'static/plugins/receiver/init.js?v=20261229-contrast1'):
    with urllib.request.urlopen(urllib.request.Request(base + path, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15) as response:
        assert response.status == 200, (path, response.status)
ws = websocket.create_connection(base.replace('https://', 'wss://').replace('http://', 'ws://', 1) + 'ws/', timeout=10)
config = {}

def send(message):
    ws.send(json.dumps(message))

def collect(seconds):
    counts = collections.Counter()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        message = ws.recv()
        if isinstance(message, bytes):
            if message:
                counts[message[0]] += 1
            continue
        try:
            data = json.loads(message)
        except ValueError:
            continue
        assert data.get('type') not in ('sdr_error', 'backoff'), data
        if data.get('type') == 'config':
            config.update(data['value'])
    return counts

try:
    ws.send('SERVER DE CLIENT client=openwebrx.js type=receiver')
    send({'type': 'selectprofile', 'params': {'profile': 'rtlsdr|hf_40m'}})
    send({'type': 'connectionproperties', 'params': {'output_rate': 12000, 'hd_output_rate': 48000}})
    send({'type': 'dspcontrol', 'action': 'start', 'params': {
        'mod': 'lsb', 'offset_freq': 20000, 'low_cut': -2700,
        'high_cut': -300, 'squelch_level': -150}})
    for enabled in (True, False, True):
        send({'type': 'connectionproperties', 'params': {'nr_enabled': enabled, 'nr_threshold': -5}})
        counts = collect(3)
        assert counts[1] > 0 and counts[2] > 0, counts
        print(f'NR={enabled}: FFT={counts[1]}, audio={counts[2]}', flush=True)
    assert config['sdr_id'] == 'rtlsdr'
    assert config['profile_id'] == 'hf_40m'
    assert config['center_freq'] == 7100000
    assert config['start_freq'] == 7120000
    assert config['start_mod'] == 'lsb'
    assert config['initial_nr_level'] == -5
    assert config['audio_compression'] == 'none'
    print('40m LSB, dial 7.120 MHz, PCM y WebSocket bajo subruta: OK')
finally:
    ws.close()

#!/usr/bin/env python3
"""Initialize settings once without overwriting runtime data or credentials."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent.parent
for name in ('var', 'etc', 'plugins/receiver', 'plugins/map'):
    (root / name).mkdir(parents=True, exist_ok=True)
for source, target in [('config/custom.css', 'etc/custom.css'), ('config/settings.json', 'var/settings.json')]:
    destination = root / target
    if not destination.exists():
        shutil.copyfile(root / source, destination)
print('Configuración preparada; ajustes y usuarios existentes conservados.')

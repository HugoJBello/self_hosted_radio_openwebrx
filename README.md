# Yamcha · OpenWebRX+

OpenWebRX+ es el único receptor de este proyecto. Sustituye al OpenWebRX clásico,
conserva el historial Git y utiliza el Nooelec SMArt XTR v5 con Ham It Up.

**Acceso: https://api-yamcha.hjbello.org/radio/**

La antigua ruta experimental `/radio_plus/` está eliminada. No hay un segundo
proyecto ni un segundo contenedor de radio compitiendo por el mismo SDR.

## Escuchar 40m

1. Alimentar el Ham It Up y activar **upconvert** (LED verde en v1.3).
2. Antena HF a **RF IN**; **IF OUT** al Nooelec. No usar la salida de ruido.
3. Abrir la web. El perfil inicial es **40m LSB**, con dial en **7,120 MHz**.
4. Buscar una conversación y afinar la frecuencia; no se garantiza actividad en
   la frecuencia inicial. El filtro puede ajustarse arrastrando sus bordes.
5. El botón **NR** activa/desactiva la reducción de ruido; comienza en **−5 dB**.
   Comparar sobre la misma voz y aumentar gradualmente solo si ayuda. Un ajuste
   excesivo puede producir voz metálica o eliminar partes de una señal débil.

Configuración de partida, ajustable por oído y según antena:

| Parámetro | Valor |
| --- | --- |
| Perfil inicial | 40m HF, LSB |
| Centro / dial inicial | 7,100 / 7,120 MHz; dial separado del centro del SDR |
| Conversión | `lfo_offset: +125000000` (sintonía física a 132,1 MHz) |
| Ganancia 40m | 21,5 dB, manual |
| AGC de SSB | Slow |
| Reducción de ruido HF | Activa inicialmente; umbral −5 dB |
| Audio | PCM sin compresión (`none`), más tráfico que ADPCM |
| Muestreo 40m | 1,024 MS/s; cubre toda la banda de 40m |
| FFT | 8192; resolución 125 Hz con ese muestreo |
| Escala de colores HF | −65 a −20 dB; no cambia sensibilidad ni audio |

Se conservan los perfiles de 80m, 20m, radiodifusión y recepción directa.
Para VHF/UHF, seleccionar un perfil de recepción directa y poner Ham It Up en
**passthrough**. El interruptor físico no se controla desde la web. Los usuarios
comparten la banda del único SDR, pero cada cliente puede sintonizar y ajustar
su audio dentro de ella. Si otro usuario cambia de perfil, cambia para todos.

## Desplegar y administrar

```bash
./scripts/radio.sh start
./scripts/radio.sh status
./scripts/radio.sh restart
./scripts/radio.sh stop
```

`start` prepara archivos iniciales solo cuando faltan, valida Compose, arranca
y espera al estado healthy. `restart` recrea el contenedor y vuelve a comprobar
su salud. Un bloqueo impide operaciones simultáneas del script.

El servicio y el contenedor se llaman `openwebrx`, pero ejecutan la imagen
**OpenWebRX+**, fijada por digest. Solo se publica `127.0.0.1:8073` para nginx.
No se necesita el puerto 8074 ni otro repositorio para ponerlo en marcha.

El healthcheck comprueba HTTP, un USB `0bda:2838` y una fuente disponible. No
certifica recepción de una emisora. Un contenedor unhealthy no se reinicia solo;
revisar logs y usar `./scripts/radio.sh restart` para recuperar un proceso fallido.
El volumen USB y la regla de cgroup permiten ver nuevos números de dispositivo
cuando se reconecta el Nooelec. La imagen se reinicia con Docker salvo parada
manual (`unless-stopped`).

## Datos y credenciales

- `config/settings.json`: configuración inicial versionada. Editarla no modifica
  automáticamente los ajustes activos.
- `var/settings.json`: ajustes activos, modificables desde Settings.
- `var/users.json`: usuarios conservados de la instalación Plus; mismo acceso de
  administración que antes de la consolidación.
- `etc/`: configuración persistente de la imagen.
- `plugins/`: control local «Restaurar filtro LSB/USB», sin plugins externos.

`var/`, `etc/` y `.env` se excluyen de Git. Las credenciales y los hashes no se
incluyen en nuevos commits. El historial Git antiguo se conserva y no se reescribe.
Para restaurar en otro host, recuperar `var/` y `etc/` desde una copia privada antes
de arrancar. Para una instalación nueva sin usuarios, crear un administrador con
`docker compose exec openwebrx openwebrx admin adduser admin` y seguir el diálogo.

Para un backup consistente, detener el servicio, copiar `var/` y `etc/` a un destino
privado y volver a arrancarlo. La copia de seguridad previa a la consolidación de
ambos proyectos está fuera del repositorio, en la carpeta privada hermana
`.radio_migration_backups/`.

## nginx y portal

La configuración real está en:
`/home/yamcha/Documents/scripts/yamcha/nginx_conf/default.conf`.
El portal de ese mismo repositorio enlaza únicamente OpenWebRX+ en `/radio/`.

nginx quita el prefijo, permite WebSocket y desactiva buffering. `/radio` redirige
a `/radio/` con un Location relativo para conservar HTTPS detrás de Cloudflare.
Los recursos principales se versionan en la respuesta HTML para evitar que la
caché de la versión clásica cargue JavaScript o estilos antiguos.

Después de cambiar nginx, validar `nginx -t`. Si Git sustituyó el inode de un
archivo montado, un simple reload conserva el antiguo bind mount: recrear solo
el servicio nginx con `docker compose up -d --no-deps --force-recreate nginx`.

## Verificación

```bash
docker compose ps
docker compose logs --tail=80
curl -f https://api-yamcha.hjbello.org/radio/status.json
```

Prueba funcional opcional desde un entorno virtual:

```bash
python3 -m venv .venv
.venv/bin/pip install -r checks/requirements.txt
.venv/bin/python checks/receiver.py https://api-yamcha.hjbello.org/radio/
```

La prueba selecciona el perfil de 40m (cambia la banda para todos los usuarios),
exige dial real de 40m, NR configurado, audio PCM, FFT y audio por WebSocket, y
comprueba NR apagado/encendido. No demuestra inteligibilidad ni que la antena sea
comparable a la de un transceptor.

Fuentes del despliegue:
- https://fms.komkon.org/OWRX/
- https://github.com/0xAF/openwebrxplus-docker-builder/blob/main/docker.md
- https://github.com/luarvique/openwebrx

## Restaurar el filtro LSB/USB

Si se arrastran accidentalmente los bordes amarillos del filtro, pulsar
**Restaurar filtro LSB/USB** en Controls. Recupera los límites nativos (LSB:
−2750 a −150 Hz; USB: 150 a 2750 Hz), conserva la frecuencia y borra solo los
filtros SSB guardados en ese navegador. No modifica ganancia, volumen ni NR.
Al cargar esta actualización se aplica una sola restauración por navegador;
los ajustes posteriores se conservan hasta pulsar el botón.

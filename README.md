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
| Contraste de todos los perfiles | Autoajuste continuo activado por defecto |
| Escala inicial de 40m | −82 a −42 dB, hasta la primera medición automática |

Los perfiles HF están juntos al principio: 40m como favorito inicial; después
160m, 80m, 60m, 30m, 20m, 17m, 15m, 12m y 10m, seguidos de radiodifusión
de 49m y 31m. Los perfiles de recepción directa quedan al final.
30m arranca en CW; 60m y las bandas superiores de voz, en USB.
160m se incluye con este grupo aunque técnicamente corresponde a MF.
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
certifica recepción de una emisora. Además, el vigilante USB recupera el servicio
cuando reaparece el Nooelec o la fuente queda fallida; ver el apartado de
reconexión automática. Docker sigue usando `unless-stopped` para reiniciar el
contenedor si termina, respetando las paradas manuales.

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

## Ganancia y perfiles HF revisados el 23 de diciembre de 2026

Se conserva la ganancia previamente preferida por el usuario: **40m a 21,5 dB**
y **80m a 29 dB**. Los demás perfiles HF parten de 21,5 dB.
Se compararon 21,5 y 29 dB
sobre las diez bandas de radioaficionados, promediando ocho FFT por caso dentro
de los límites de cada banda. Subir a 29 dB aumentó principalmente el fondo y no
mejoró de forma consistente el contraste. Los datos y las limitaciones están en
[el informe de medidas](reports/hf-gain-2026-12-23.json). No es una calibración
absoluta de RF/S-meter: faltan un generador de referencia y una señal estable.
La antena, el ruido y la propagación pueden requerir otro ajuste al escuchar.
Los perfiles de radiodifusión quedan en 21,5 dB como punto de partida conservador.

La conversión +125 MHz también está como valor de dispositivo para evitar
transiciones sin conversión al cambiar entre perfiles HF. Cada perfil de recepción
directa la sobrescribe explícitamente con cero. El perfil de 10m usa 2,4 MS/s
para cubrir 28–29,7 MHz; los demás HF usan 1,024 MS/s.
Referencia de bandas: https://www.iaru-r1.org/on-the-air/band-plans/

## Panel DSP

En Receiver, debajo de Controls, está **DSP · Audio**. En móvil comienza
plegado para dejar accesibles la frecuencia y los perfiles; tocar el título
para desplegarlo:

- Reducción de ruido con interruptor, umbral y presets Suave, Media y Fuerte.
- Ancho de voz LSB/USB de 1,8, 2,4, 2,6 o 3,0 kHz.
- Restauración de los filtros originales y estado del procesamiento.

Utiliza el DSP nativo de OpenWebRX+: no añade algoritmos externos ni modifica
la ganancia RF, la banda compartida o el audio de otros clientes. Los controles
se mantienen sincronizados con los controles NR y de filtro originales. El AGC
SSB sigue configurado como Slow en el servidor. El selector de ancho de voz se
deshabilita en otros modos, como AM o CW, para no aplicarles un filtro de SSB.

## Contraste automático del waterfall

Todos los perfiles inician con el autoajuste continuo nativo de OpenWebRX+, que adapta los colores
al espectro visible. La ganancia RF se mantiene en **21,5 dB**; 80m conserva **29 dB**.
El ajuste automático usa margen inferior de 3 dB, superior de 6 dB y rango mínimo
de 30 dB. Estos márgenes también se usan al pulsar Auto en los otros perfiles.
Está activado globalmente y de forma explícita en cada perfil, tanto HF como
recepción directa.

En **Receiver → Controls**, **Auto contraste** ajusta los colores una vez y la
casilla **Continuo** permite seguir los cambios del ruido. Desmarcarla libera los
deslizadores de colores para ajuste manual. También permanece disponible el botón
original de autoajuste; sus cambios se reflejan en la casilla. Este control solo
modifica la imagen en ese navegador: no cambia volumen, filtros, NR ni ganancia.

## Reconexión automática del SDR USB

Se puede desconectar el Nooelec y conectarlo a otro puerto o hub del mismo host:

- Se identifica por el número de serie **41571653**, no por el bus, puerto o índice.
  Debe coincidir en `USB_RECOVERY_SERIAL` de Compose y en `device` de los ajustes.
- `/dev/bus/usb` está montado como volumen vivo y la regla `c 189:* rwm` permite
  los nuevos nodos USB que aparecen al reconectarlo.
- El vigilante `usb-recovery`, supervisado por s6 dentro del contenedor, comprueba
  cada 5 segundos la presencia del USB y la disponibilidad de la fuente.
- Espera 10 segundos de enumeración estable y reinicia el servicio OpenWebRX+
  cuando cambia la dirección/puerto o se ha observado una desconexión.
- Si el USB está presente pero la fuente/HTTP falla tres veces seguidas, también
  recupera el servicio. Da 45 segundos de margen al arranque.
- Si el USB está ausente, espera sin reiniciar continuamente. Los reintentos por
  fallos persistentes se espacian entre 60 segundos y 5 minutos.
- Respeta la parada del contenedor y los receptores deshabilitados en Settings.

La recuperación normal tarda aproximadamente 15–30 segundos desde que el USB
está estable; puede tardar más durante el margen inicial o la pausa entre
reintentos. Los navegadores se reconectan mediante el mecanismo de OpenWebRX+.
Los perfiles, ganancias, DSP y usuarios guardados se conservan. Una imagen SSTV
solo presente en una pestaña sigue siendo un dato local del navegador: no
recargarla si se está intentando recuperar una imagen borrada del panel.

El reinicio detiene la supervisión del receptor, termina sus grupos de procesos
(HTTP y conectores USB), espera hasta 10 segundos y finaliza los que hayan
quedado bloqueados antes de arrancar otra vez. Así evita un proceso huérfano
reteniendo el puerto 8073 o el USB. No afecta a los demás contenedores, no necesita
el socket Docker ni instala servicios en el host.

Diagnóstico:

```bash
docker exec openwebrx python3 /usr/local/lib/openwebrx-usb-recovery.py --probe
docker logs --since 10m openwebrx 2>&1 | rg usb-recovery
python3 -m unittest discover -s checks -p 'test_usb_recovery.py' -v
```

La prueba de integración provoca una caída del conector de este SDR y verifica
que vuelve a estar disponible sin reiniciar Docker ni cambiar los ajustes.
Interrumpe temporalmente la radio y requiere una opción explícita:

```bash
.venv/bin/python checks/recovery_live.py --interrupt-receiver
```

Los cambios de bus, dirección y puerto se prueban con identidades USB simuladas;
no se desconecta físicamente el hardware durante las pruebas automáticas.
Un cable/puerto defectuoso o una alimentación insuficiente pueden seguir
provocando desconexiones: el vigilante recupera el software cuando el USB vuelve
a estar disponible, pero no repara esos fallos físicos.

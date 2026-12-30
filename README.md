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

El healthcheck comprueba HTTP y los receptores habilitados con perfiles en
Settings, usando sus nombres y los selectores USB disponibles. No certifica
recepción de una emisora. Además, el vigilante USB recupera el servicio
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

## Reconexión automática: RTL-SDR y otras marcas

El vigilante no fija fabricante, VID/PID, número de serie ni cantidad de SDR.
Lee los receptores **habilitados y con perfiles** de `var/settings.json` y adapta
la supervisión y el healthcheck a ellos. Permite uno o varios SDR configurados,
incluidos otros RTL-SDR y modelos Airspy, SDRplay, HackRF u otros controladores
que soporte esta imagen de OpenWebRX+. No instala un controlador ausente ni
configura automáticamente un modelo nuevo: añadirlo primero desde Settings.

La selección del receptor la sigue haciendo OpenWebRX. No se reemplaza el SDR
actual por otro USB ni se toman dispositivos de otros proyectos. En un modelo
nuevo hay que usar perfiles, frecuencias, ganancias y conversión apropiados: el
`+125 MHz` del Ham It Up de este montaje no corresponde a un receptor HF nativo.

### Identificación USB

`config/usb-recovery.json` contiene selectores opcionales por **ID de fuente**:

```json
{
  "sources": {
    "rtlsdr": { "serial_from": "device" }
  }
}
```

Esta entrada obtiene la serie de `device` en Settings; no contiene una serie fija.
Si cambias ese identificador por otra serie, el vigilante utiliza la nueva.
Un índice como `0` no se considera un número de serie estable.

Sin entrada explícita, se intenta asociar automáticamente `serial`, `serial_number`
o `device` al descriptor USB, sin restricción de fabricante. Si la serie del
controlador no coincide con la serie USB —o el controlador no la publica— se usa
la disponibilidad de la fuente como alternativa, con reintentos limitados.
Esto también permite supervisar receptores de red sin depender de un USB local.

Cada entrada puede usar `serial`, `vendor` y/o `product` en lugar de `serial_from`.
`vendor` y `product` deben ser los cuatro dígitos hexadecimales que devuelve
`lsusb`; sirven para modelos que no tienen serie USB. Preferir la serie si hay
varios equipos iguales. Una entrada con `health_only: true` fuerza la supervisión
por estado de la fuente. Las entradas de fuentes deshabilitadas se ignoran.

Algunos controladores utilizan un servicio auxiliar. La opción por fuente
`restart_services`, por ejemplo `["sdrplay"]`, permite reiniciar también ese
servicio supervisado dentro de este contenedor si se necesita. Solo se reinician
auxiliares que estaban activos; no se permite reiniciar el propio vigilante ni
los servicios internos de s6. No hace falta esta opción para el Nooelec actual.

### Recuperación

- El volumen vivo `/dev/bus/usb` y `c 189:* rwm` exponen los nuevos nodos USB.
- Cada 5 segundos se comprueban las fuentes, los selectores USB y `/status.json`.
- Un USB identificado que reaparece espera 10 segundos de enumeración estable
  antes de recuperar el servicio. Si está ausente, espera sin reinicios continuos.
- Una fuente sin selector USB fiable se recupera por su estado: tres fallos
  consecutivos, un margen inicial de 45 segundos y reintentos entre 60 segundos
  y 5 minutos. No puede distinguir por sí sola una avería de una ausencia física.
- Un receptor USB identificado desconectado no provoca reinicios continuos de los
  otros. Si reaparece o falla una fuente presente, se recupera el servicio común;
  ese reinicio puede interrumpir brevemente a los demás usuarios del contenedor.
- Un único reinicio cubre varias reconexiones simultáneas. Se respetan la parada
  manual del contenedor y las fuentes deshabilitadas en Settings.

La recuperación normal tarda aproximadamente 15–30 segundos desde que el USB
está estable; puede tardar más durante el margen inicial o la pausa entre
reintentos. Los navegadores se reconectan mediante OpenWebRX+. Se conservan
perfiles, ganancias, DSP y usuarios guardados.

El reinicio detiene la supervisión del receptor, termina sus grupos de procesos
(HTTP y conectores), espera hasta 10 segundos y finaliza los bloqueados antes de
arrancar otra vez. Evita procesos huérfanos reteniendo puertos o USB. No afecta a
otros contenedores, no necesita el socket Docker ni instala servicios en el host.
Una imagen SSTV que solo esté en memoria del navegador requiere conservar su
pestaña sin recargar si se está intentando recuperar tras pulsar Clear.

### Diagnóstico y pruebas

```bash
docker exec openwebrx python3 /usr/local/lib/openwebrx-usb-recovery.py --probe
docker logs --since 10m openwebrx 2>&1 | rg usb-recovery
python3 -m unittest discover -s checks -p 'test_usb_recovery.py' -v
```

El healthcheck ya no depende de `HEALTHCHECK_USB_0BDA_2838`, un conteo fijo de un
SDR ni `USB_RECOVERY_SERIAL`. Descubre las fuentes desde Settings. Puede marcar
unhealthy si falta un receptor configurado aunque otro siga recibiendo: deshabilitar
en Settings el receptor que se quiera retirar de la instalación.

La prueba de integración interrumpe **un** conector identificado de forma estable
(y puede afectar brevemente a todos los usuarios al recuperarse el servicio):

```bash
.venv/bin/python checks/recovery_live.py --interrupt-receiver
# Para elegir otra fuente configurada:
.venv/bin/python checks/recovery_live.py --interrupt-receiver --source-id ID_DE_FUENTE
```

Esta prueba exige un identificador estable y un proceso conector inequívoco para
no detener otro equipo. El vigilante no tiene esa restricción. La recuperación
real se ha probado con el Nooelec disponible; otros controladores, identificadores
VID/PID, dispositivos sin serie y escenarios de varios SDR se prueban mediante
simulación. No se afirma una validación física de hardware que no está conectado.

Un cable/puerto defectuoso o una alimentación insuficiente pueden seguir
provocando desconexiones: el vigilante recupera el software cuando el receptor
vuelve a estar disponible, pero no repara esos fallos físicos.

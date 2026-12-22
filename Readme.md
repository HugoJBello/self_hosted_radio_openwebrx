# nuevo user

docker exec -it openwebrx python3 /opt/openwebrx/openwebrx.py admin adduser admin


# nginx conf



    location = /radio {
        return 301 /radio/;
    }

    location /radio/ {
        proxy_pass http://127.0.0.1:8073/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 3600;
        proxy_send_timeout 3600;
        proxy_buffering off;
    }

La variable `$connection_upgrade` requiere este bloque en el contexto `http` de nginx:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    '' close;
}
```

El receptor configurado es el Nooelec RTL-SDR USB. Los perfiles usan frecuencias
en Hz y la frecuencia inicial debe quedar dentro de `center_freq ± samp_rate / 2`.
Solo se incluyen dispositivos conectados; añadir otros SDR desde la administración
cuando estén disponibles.

Acceso: https://api-yamcha.hjbello.org/radio/




# Recepción directa y HF con Ham It Up

El mismo Nooelec usa dos tipos de perfiles. Al arrancar se selecciona
40m HF (7,1 MHz, LSB), preparado para el Ham It Up alimentado y en upconvert.
Para usar el SDR sin conversor, seleccionar un perfil original de VHF/UHF.

| Uso | Conexión / interruptor | Perfil |
| --- | --- | --- |
| VHF/UHF ahora | Antena directamente al Nooelec | Perfiles originales (70cm, 2m, etc.) |
| VHF/UHF con conversor conectado | Ham It Up en passthrough | Perfiles originales |
| HF | Antena HF → RF IN Ham It Up → IF OUT → Nooelec; conversor alimentado y en upconvert | Perfiles «HF — requiere Ham It Up ON» |

Se incluyen perfiles HF de 80m y 40m (LSB), 20m (USB) y radiodifusión de
49m y 31m (AM). Hasta conectar el conversor, estos perfiles no reciben la banda
HF indicada. La aplicación no detecta el interruptor físico: cambiarlo manualmente
al pasar entre HF y recepción directa. Todos los usuarios comparten un único SDR;
seleccionar una banda cambia la recepción para los demás clientes.

En OpenWebRX `lfo_offset` se **suma** a la frecuencia real para sintonizar el SDR:
`frecuencia SDR = center_freq + lfo_offset`. Por eso los perfiles HF usan
`+125000000` Hz (por ejemplo, 7,1 MHz se sintonizan en el hardware a 132,1 MHz),
y los perfiles originales usan explícitamente `0`. El dial muestra la frecuencia
HF real. No activar direct sampling para este conversor.

Para comprobarlo al recibir el aparato: conectar y alimentar el Ham It Up,
ponerlo en upconvert, seleccionar un perfil de onda corta y buscar una emisora.
Ajustar ganancia y antena según recepción. Después poner passthrough y volver a
70cm o 2m para comprobar la recepción habitual.

# Direwolf comandos

sudo apt update
sudo apt install direwolf rtl-sdr

## escaner packets

rtl_fm -M fm -f 144.800M -s 22050 - | direwolf -t 0 -c /dev/null -r 22050 -D 1 -

# Reconexión USB

Docker monta `/dev/bus/usb` como volumen y permite los dispositivos de carácter
USB (major 189) mediante `device_cgroup_rules`. Así ve el nuevo nodo USB al
reconectar el Nooelec, sin conservar solo los dispositivos presentes al crear
el contenedor. Tras una desconexión durante la recepción, si OpenWebRX marca el
SDR como fallido, reiniciar el servicio: `docker compose restart openwebrx`.

Los perfiles HF usan una escala de waterfall de −65 a −20 dB para oscurecer
el fondo de ruido observado alrededor de −60 dB. Este ajuste solo afecta a los
colores. Si cambia el ruido de la antena, ajustar los límites de colores en la
interfaz; la ganancia RF se ajusta por separado.

El perfil prioritario de 40m usa ganancia RF de 21,5 dB. En la comparación local
frente a 29 dB, el fondo medido descendió unos 8 dB y el contraste espectral se
mantuvo parecido. Es un punto de partida, no una calibración ni una garantía de
mejor inteligibilidad; reajustar escuchando una señal estable si cambia la antena.

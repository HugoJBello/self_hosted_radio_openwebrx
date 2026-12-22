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




# Direwolf comandos

sudo apt update
sudo apt install direwolf rtl-sdr

## escaner packets

rtl_fm -M fm -f 144.800M -s 22050 - | direwolf -t 0 -c /dev/null -r 22050 -D 1 -

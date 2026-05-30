# Imagunet | Zabbix Conference 2026 IA

Laboratorio: **Aplicacion de IA para mejorar la recopilacion y el analisis de datos en Zabbix**.

Autor: **Imagunet**
Objetivo: instalar Ollama localmente, conectarlo con Zabbix mediante un media type JavaScript y generar un ACK automatico con analisis operativo de la alerta.

## Resultado del laboratorio

Al finalizar, cada participante tendra:

- Ollama instalado en la instancia del laboratorio.
- Un modelo local liviano, por defecto `qwen2.5:0.5b`.
- Un media type de Zabbix llamado `Imagunet Zabbix AI - Ollama ACK`.
- Un trigger controlado para generar alertas sin tumbar servicios reales.
- Una action de Zabbix que llama Ollama y deja un ACK con:
  - que puede estar sucediendo;
  - pasos de diagnostico;
  - posible solucion;
  - riesgo si se ignora.

## Arquitectura

```text
Trigger Zabbix
  -> Action
  -> Media type JavaScript
  -> Ollama local /api/generate
  -> Zabbix API event.acknowledge
  -> ACK con analisis IA
```

El diseno usa Ollama local para evitar enviar datos de alertas a servicios externos durante el laboratorio.

## Requisitos

- Instancia Linux con Zabbix server/frontend funcionando.
- Acceso SSH con permisos de `root` o `sudo`.
- `git`, `zstd`, `curl`, `python3` y `systemd`.
- Acceso desde el Zabbix server hacia `http://192.168.0.1:11434`.
- Token API de Zabbix con permisos para:
  - crear/actualizar media types;
  - crear hosts, items, triggers y actions;
  - ejecutar `event.acknowledge`.

> En una instancia contenerizada, `192.168.0.1` suele ser la IP del host vista desde los contenedores Podman. Si tu ambiente usa otra IP, cambia `OLLAMA_BIND`, `--zabbix-url` y `--ollama-url`.

## Estructura del repositorio

```text
media-types/
  zabbix-ai-ollama-ack.js
scripts/
  00-prepare-centos-lab.sh
  01-install-ollama-zabbix-ai.sh
  02-import-zabbix-ai-mediatype.py
  03-create-demo-scenario.py
  test-ollama-alert.sh
```

## Paso 0: preparar la instancia CentOS del laboratorio

En algunas instancias de estudiante faltan paquetes base como `git` y `zstd`. `zstd` es requerido por el instalador oficial de Ollama.

Si ya tienes el repositorio clonado, ejecuta:

```bash
sudo ./scripts/00-prepare-centos-lab.sh
```

Si todavia no puedes clonar porque falta `git`, instala primero:

```bash
sudo dnf install -y git zstd curl python3
```

El script tambien corrige un caso comun del ambiente de entrenamiento: `postgresdb.service` puede venir fallido porque el unit usa `postgres:latest` pero el data directory fue creado con PostgreSQL 17. En ese caso el script cambia la imagen a `postgres:17`, hace `daemon-reload` y reinicia el servicio.

Si Zabbix HA queda sin nodo activo despues de reinicios o cambios de base, el preflight permite una correccion explicita:

```bash
sudo FIX_ZABBIX_HA=1 ./scripts/00-prepare-centos-lab.sh
```

Usa esa opcion solo en el ambiente demo/laboratorio. Limpia el registro `ha_node` y reinicia `zabbix-server-1`, `zabbix-server-2` y `zabbix-server-3` para que el cluster elija un nodo activo nuevamente.

Comando manual equivalente:

```bash
PG_VERSION="$(cat /training/postgres/data/PG_VERSION)"
sudo cp -a /usr/share/containers/systemd/postgresdb.container \
  "/root/postgresdb.container.bak.$(date +%Y%m%d%H%M%S)"
sudo sed -i "s#docker.io/library/postgres:latest#docker.io/library/postgres:${PG_VERSION}#" \
  /usr/share/containers/systemd/postgresdb.container
sudo systemctl daemon-reload
sudo systemctl restart postgresdb.service
```

## Paso 1: clonar el laboratorio

```bash
git clone https://github.com/giovanny07/Zabbix-Conference-2026-IA.git
cd Zabbix-Conference-2026-IA
sudo ./scripts/00-prepare-centos-lab.sh
```

## Paso 2: instalar Ollama

Ejecutar en la instancia Zabbix:

```bash
chmod +x scripts/*.sh scripts/*.py
sudo MODEL=qwen2.5:0.5b OLLAMA_BIND=192.168.0.1:11434 \
  ./scripts/01-install-ollama-zabbix-ai.sh
```

Validar Ollama:

```bash
./scripts/test-ollama-alert.sh
```

Si el Zabbix server corre en contenedor, validar desde el contenedor:

```bash
podman exec zabbix-server-node-1 wget -qO- http://192.168.0.1:11434/api/tags
```

## Paso 3: crear token API en Zabbix

Opcion recomendada por UI:

1. Ir a `Users -> API tokens`.
2. Crear un token para el usuario administrador del laboratorio.
3. Copiar el token en un archivo local no versionado:

```bash
printf '%s\n' 'PEGAR_TOKEN_AQUI' > zabbix_api_token.txt
chmod 600 zabbix_api_token.txt
```

El archivo `zabbix_api_token.txt` esta ignorado por Git.

Opcion rapida para el ambiente demo por terminal:

```bash
TOKEN="$(openssl rand -hex 32)"
NOW="$(date +%s)"
EXP="$((NOW + 1209600))"

podman exec zabbix-server-node-1 sh -lc "mysql --ssl=0 \
  -hmysqldb.example.com -uzabbix -p\"round!Brick23\" zabbix \
  -e \"insert into token
      (tokenid,name,description,userid,token,lastaccess,status,expires_at,created_at,creator_userid)
      values
      (100129,'Imagunet AI Lab token','Token temporal para laboratorio IA/Ollama',
       16,sha2('${TOKEN}',512),0,0,${EXP},${NOW},16)
      on duplicate key update
        token=sha2('${TOKEN}',512),
        expires_at=values(expires_at),
        created_at=values(created_at),
        status=0;\""

printf '%s\n' "$TOKEN" > zabbix_api_token.txt
chmod 600 zabbix_api_token.txt
```

Nota: Zabbix guarda el hash SHA-512 del API token en base de datos. El archivo `zabbix_api_token.txt` debe contener el token plano generado en la variable `TOKEN`.

## Paso 4: importar el media type

```bash
./scripts/02-import-zabbix-ai-mediatype.py \
  --zabbix-url http://192.168.0.1 \
  --ollama-url http://192.168.0.1:11434 \
  --model qwen2.5:0.5b \
  --token-file zabbix_api_token.txt
```

Resultado esperado:

```text
Created media type: Imagunet Zabbix AI - Ollama ACK (...)
```

O, si ya existia:

```text
Updated media type: Imagunet Zabbix AI - Ollama ACK (...)
```

## Paso 5: crear escenario de demo

Este paso crea un host, item trapper, trigger, action y asigna el media type al usuario administrador. La action queda filtrada por tags:

```text
ai = ollama
AND
ai_lab_role = primary-demo
```

Esto mantiene la demo gobernada por tags, sin activar IA para todos los recurrentes del ambiente.

```bash
./scripts/03-create-demo-scenario.py \
  --zabbix-url http://192.168.0.1 \
  --token-file zabbix_api_token.txt \
  --host "Imagunet AI Lab" \
  --admin-userid 16
```

El script imprime los comandos para abrir y cerrar la alerta. Ejemplo:

```bash
zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 1
zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 0
```

Si `zabbix_sender` esta dentro del contenedor y `zabbix-server-node-1` es el nodo activo:

```bash
podman exec zabbix-server-node-1 \
  zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 1
```

Si la instancia usa Zabbix HA y `node-1` no esta activo, encuentra el nodo activo y ejecuta el sender dentro de ese contenedor:

```bash
for node in zabbix-server-node-1 zabbix-server-node-2 zabbix-server-node-3; do
  echo "== $node =="
  podman exec "$node" zabbix_server -R ha_status 2>&1 | head -20 || true
done
```

Luego usa el nodo activo. Ejemplo:

```bash
podman exec zabbix-server-node-3 \
  zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 1
```

Para resetear:

```bash
podman exec zabbix-server-node-1 \
  zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 0
```

## Paso 6: validar el ACK de IA

1. Abrir `Monitoring -> Problems`.
2. Buscar `Imagunet AI Lab: Payment latency detected`.
3. Esperar el ciclo de action.
4. Abrir el problema y revisar los acknowledgements.

El ACK deberia comenzar con:

```text
[Imagunet IA local - Ollama / qwen2.5:0.5b]
```

## Troubleshooting

### Ollama no responde

```bash
systemctl status ollama
curl -fsS http://192.168.0.1:11434/api/tags
```

Si el instalador falla con `This version requires zstd for extraction`:

```bash
sudo dnf install -y zstd
```

Si el script muestra una vez `Connection refused` contra `192.168.0.1:11434` durante el reinicio de Ollama pero luego descarga el modelo y el smoke test responde, no es fatal.

### No se puede clonar el repositorio

Si aparece `git: command not found`:

```bash
sudo dnf install -y git
```

### El contenedor de Zabbix no llega a Ollama

```bash
podman exec zabbix-server-node-1 \
  wget -qO- http://192.168.0.1:11434/api/tags
```

Si falla, revisar la IP de bridge o cambiar `OLLAMA_BIND`.

### No aparece el ACK

Validar:

- El media type esta enabled.
- La action esta enabled.
- El usuario destino tiene asignado el media type.
- El token API permite `event.acknowledge`.
- El Zabbix server cargo la configuracion reciente:

```bash
podman exec zabbix-server-node-1 zabbix_server -R config_cache_reload
```

Si el comando responde `Cannot perform runtime control command: Cannot receive response`, probablemente ese nodo no esta activo en HA. Ejecuta `ha_status` en los tres nodos y usa el nodo activo.

### zabbix_sender falla

Validar que el host/item existen y que estas enviando al nodo activo:

```bash
podman exec zabbix-server-node-1 \
  zabbix_sender -z 127.0.0.1 -s "Imagunet AI Lab" -k imagunet.ai.lab.demo.status -o 1 -vv
```

Si `node-1` no esta activo, cambia por el contenedor activo (`zabbix-server-node-2` o `zabbix-server-node-3`).

### Zabbix HA no tiene nodo activo

Sintomas:

- `zabbix_sender` falla con `connection error`.
- `zabbix_server -R config_cache_reload` responde `Cannot receive response`.
- Dentro del contenedor solo aparece el proceso principal o `ha manager`, pero no trapper/poller/alerter.

Revisar estado HA:

```bash
podman exec zabbix-server-node-1 sh -lc "mysql --ssl=0 \
  -hmysqldb.example.com -uzabbix -p\"round!Brick23\" zabbix \
  -e \"select name,status,address,port,lastaccess from ha_node order by name;\""
```

En el laboratorio, si el estado queda inconsistente, ejecutar:

```bash
sudo FIX_ZABBIX_HA=1 ./scripts/00-prepare-centos-lab.sh
```

Esperar 30-60 segundos y volver a probar `zabbix_sender`.

### postgresdb.service aparece fallido

Si `systemctl --failed` muestra `postgresdb.service`, revisar:

```bash
systemctl status postgresdb.service --no-pager -l
cat /training/postgres/data/PG_VERSION
grep 'Image=' /usr/share/containers/systemd/postgresdb.container
```

Si el data directory es 17 y el unit apunta a `postgres:latest`, ejecutar:

```bash
sudo ./scripts/00-prepare-centos-lab.sh
```

### El modelo responde lento

Usar un modelo liviano:

```bash
sudo MODEL=qwen2.5:0.5b ./scripts/01-install-ollama-zabbix-ai.sh
```

Tambien se puede bajar `num_predict` en los parametros del media type.

## Creditos

Laboratorio preparado por **Imagunet** para Zabbix Conference 2026 IA.

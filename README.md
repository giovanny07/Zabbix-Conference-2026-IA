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
- `curl`, `python3` y `systemd`.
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
  01-install-ollama-zabbix-ai.sh
  02-import-zabbix-ai-mediatype.py
  03-create-demo-scenario.py
  test-ollama-alert.sh
```

## Paso 1: clonar el laboratorio

```bash
git clone https://github.com/giovanny07/Zabbix-Conference-2026-IA.git
cd Zabbix-Conference-2026-IA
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

En Zabbix:

1. Ir a `Users -> API tokens`.
2. Crear un token para el usuario administrador del laboratorio.
3. Copiar el token en un archivo local no versionado:

```bash
printf '%s\n' 'PEGAR_TOKEN_AQUI' > zabbix_api_token.txt
chmod 600 zabbix_api_token.txt
```

El archivo `zabbix_api_token.txt` esta ignorado por Git.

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

Este paso crea un host, item trapper, trigger, action y asigna el media type al usuario administrador.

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

Si `zabbix_sender` esta dentro del contenedor:

```bash
podman exec zabbix-server-node-1 \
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

## Flujo sugerido para 40 minutos

| Minutos | Actividad |
| --- | --- |
| 0-5 | Contexto: por que usar IA local en alertas Zabbix |
| 5-12 | Instalacion de Ollama y descarga del modelo |
| 12-18 | Prueba directa contra Ollama |
| 18-27 | Importar media type y crear escenario de demo |
| 27-34 | Generar alerta y revisar ACK automatico |
| 34-40 | Discusion: tags, ruido operativo, limites y mejoras |

## Buenas practicas para el laboratorio

- Usar el trigger sintetico para la demo en vivo. Es repetible y no rompe servicios.
- Usar tags como `ai=ollama` y `ai_lab=candidate` para explicar gobernanza.
- No conectar todas las alertas a IA sin filtro; primero clasificar por severidad, dominio o grupo.
- No versionar tokens, passwords ni datos reales de clientes.
- Mantener Ollama expuesto solo en red local o red de contenedores.

## Troubleshooting

### Ollama no responde

```bash
systemctl status ollama
curl -fsS http://192.168.0.1:11434/api/tags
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

### El modelo responde lento

Usar un modelo liviano:

```bash
sudo MODEL=qwen2.5:0.5b ./scripts/01-install-ollama-zabbix-ai.sh
```

Tambien se puede bajar `num_predict` en los parametros del media type.

## Siguiente etapa

Una segunda fase natural del laboratorio es generar un resumen operativo periodico:

1. Consultar problemas activos con Zabbix API.
2. Agrupar por severidad, host, servicio o tag.
3. Enviar el resumen a Ollama.
4. Publicar un reporte para NOC/SRE con prioridades y riesgos.

## Creditos

Laboratorio preparado por **Imagunet** para Zabbix Conference 2026 IA.

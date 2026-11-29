# Despliegue de qtrade-engine

El repositorio publica la imagen web operativa como servicio satélite. El despliegue usa una referencia por digest y una red de entrada preparada fuera del proyecto. Conserva configuración y versión distintas para staging y producción.

## Validación y arranque

1. Construir fuera del VPS. El workflow manual **Ops web image** publica la imagen y muestra su digest. `docker build -f infra/docker/ops-web.Dockerfile .` sirve para validación local.
2. En el entorno de despliegue, configurar `QTRADE_OPS_WEB_IMAGE` con la referencia completa `registro/ruta@sha256:…`, y `QTRADE_INGRESS_NETWORK` con la red externa dedicada. Para staging, fijar además un `QTRADE_OPS_PROJECT` distinto de producción.
3. Ejecutar `make ops-config` y luego `make ops-up`. El healthcheck interno consulta `/healthz` en el puerto 8080.
4. Configurar Cloudflare Tunnel hacia `http://qtrade-ops-web:8080` desde el conector unido a la red de ese entorno. Aplicar la política de Access del subdominio y comprobar el rechazo de acceso no autorizado. Dar de alta en el portal anfitrión la tarjeta que abre la URL estable.
5. Verificar en staging el cambio de IP al recrear la web, la conexión desde el túnel y dos releases consecutivas. Comparar la versión y los IDs de contenedores del portal anfitrión antes y después.

Para volver a una versión anterior, fijar el digest anterior, volver a validar y aplicar `make ops-up`. Comprobar salud y routing y registrar el resultado. `make ops-logs` consulta el servicio. `make ops-down` detiene el proyecto seleccionado.

## Requisitos al incorporar el runner

Antes del piloto real, probar backup y restauración, reconciliación tras migración, actualización y reversión, alertas externas al VPS y controles de interrupción desde la plataforma. La revisión debe fijar presupuesto de CPU, RAM y disco y objetivos de pérdida y recuperación. Instalar credenciales por servicio, validar la identidad en la API y registrar las mutaciones con su actor y versión desplegada.

## Verificar la imagen localmente

Construye y comprueba la página sin publicar puertos. El contenedor temporal termina al salir del comando.

```sh
docker build -f infra/docker/ops-web.Dockerfile -t qtrade-ops-web:local-check .
docker run --rm --read-only --cap-drop ALL --tmpfs /tmp:size=16m \
  --entrypoint sh qtrade-ops-web:local-check -ec \
  'nginx -t; nginx; wget -qO- http://127.0.0.1:8080/healthz'
```

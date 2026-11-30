# Contenedores y límites de ejecución

| Configuración | Servicios y acceso |
| --- | --- |
| Investigación | Web y API en `compose.research.yaml`. Builds locales, publicación solo en loopback y volumen SQLite dedicado. |
| Operaciones | `compose.ops.yaml` consume una imagen fijada por digest. La web se conecta a una red externa dedicada y carece de puertos publicados. |

El entorno local guarda datos descargados y artefactos fuera de Git y de las imágenes. La configuración de operaciones se pasa por servicio. El despliegue usa un nombre de proyecto y una red distintos por entorno. El gateway de entrada es el único componente de qtrade-engine en esa red. The operations web and API share an internal network. The paper runner has a separate public feed network and a private venue volume. The API reaches the Access issuer over a separate egress network.

El frontend operativo actual es estático. La publicación de superficies privadas o de mutación requiere autorización de origen verificada, según el [runbook de despliegue](../runbooks/docker-deployment.md).

## Local backtest worker

The research worker uses the same build as the research API and joins the local SQLite volume. It starts after the API migrates the database and becomes healthy. Compose gives the worker no network and no published ports. The research web reaches the API on the Compose network. Both exposed research ports remain loopback-only. See [run durability](../adr/0007-durable-local-research-runs.md).

The capture service uses the research API image with a separate entry point, evidence volume and network for provider calls. The optional local paper profile uses dedicated operations and venue volumes. The local web reaches both APIs through internal networks and publishes the unified workspace on loopback. The standalone operations deployment serves the same bot panel from its static image.

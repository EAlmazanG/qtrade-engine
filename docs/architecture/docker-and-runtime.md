# Contenedores y límites de ejecución

| Configuración | Servicios y acceso |
| --- | --- |
| Investigación | Web y API en `compose.research.yaml`. Builds locales, publicación solo en loopback y volumen SQLite dedicado. |
| Operaciones | `compose.ops.yaml` consume una imagen fijada por digest. La web se conecta a una red externa dedicada y carece de puertos publicados. |

El entorno local guarda datos descargados y artefactos fuera de Git y de las imágenes. La configuración de operaciones se pasa por servicio. El despliegue usa un nombre de proyecto y una red distintos por entorno. El gateway de entrada es el único componente de qtrade-engine en esa red. La futura API operativa, su base y el runner usarán una red de aplicación propia. El acceso hacia proveedores se limita al componente que lo necesita.

El frontend operativo actual es estático. La publicación de superficies privadas o de mutación requiere autorización de origen verificada, según el [runbook de despliegue](../runbooks/docker-deployment.md).

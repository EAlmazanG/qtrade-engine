# qtrade-engine

Investigación local de estrategias cuantitativas y operación supervisada de bots de trading. La lógica de estrategia vive en Python. Los experimentos y sus datos se procesan en local. El panel operativo se publica desde su propio proyecto Compose en el VPS y Un portal externo abre su URL estable.

Esta rama entrega la base del repositorio: API y web de investigación, replay sintético desde la terminal, web inicial de operaciones y configuraciones de despliegue aisladas. La [planificación](docs/product/project-plan.md) recoge los hitos de integración y el estado de cada capacidad.

## Inicio local

Requisitos: Python 3.12, uv, Node 22, npm y Docker Compose.

```sh
make doctor
make setup
make reference
make dev-up
```

La web de investigación escucha en `http://127.0.0.1:3000` y la API en `http://127.0.0.1:8000/api/v1/health`. Los puertos se pueden ajustar copiando `.env.example` a `.env`.

| Comando | Uso |
| --- | --- |
| `make dev-down` | Parar investigación |
| `make reference` | Emitir un replay sintético reproducible en JSON |
| `make docs-check` | Validar referencias y rutas de comprobación |
| `make docs-suggest` | Consultar verificaciones para los cambios |
| `make compose-check` | Validar que investigación y operación mantienen sus límites de red |
| `make quick-check` | Ejecutar los controles rápidos |
| `make ci` | Ejecutar la validación local |
| `make ops-config` | Validar una imagen y red operativas explícitas |

## Mapa

| Ruta | Responsabilidad actual |
| --- | --- |
| `apps/research-api`, `apps/research-web` | Entorno local de investigación |
| `packages/engine` | Replay de referencia y contratos del núcleo Python |
| `packages/adapters` | Guía y contratos para las futuras integraciones |
| `apps/ops-web` | Entrada web de operaciones y healthcheck |
| `apps/ops-api`, `apps/runner` | Límites, reglas y criterios de su primera implementación |
| `tests/fixtures` | Casos de referencia sintéticos |
| `infra/compose` | Proyectos aislados de investigación y operación |

## Documentación

- [Plan de producto](docs/product/project-plan.md) y [revisión de viabilidad](docs/product/feasibility-review.md).
- [Base de arquitectura](docs/architecture/qtrade-engine.md) y [mapa del repositorio](docs/architecture/repository-structure.md).
- [Desarrollo local](docs/runbooks/local-development.md), [pruebas](docs/runbooks/testing.md) y [despliegue](docs/runbooks/docker-deployment.md).
- [Seguridad](SECURITY.md), [reglas para agentes](AGENTS.md), [flujo de desarrollo](docs/runbooks/agent-development.md) y [decisiones de arquitectura](docs/adr/).

## Licencia

El repositorio se publica sin licencia adicional.

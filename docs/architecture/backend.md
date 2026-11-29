# Backend

La aplicación FastAPI de investigación vive en `apps/research-api`. Usa rutas bajo `/api/v1`, configuración explícita por servicio y una base local SQLite para la futura persistencia de metadatos. El healthcheck actual verifica el proceso HTTP.

El núcleo Python vive en `packages/engine`. Su replay de referencia aplica órdenes sintéticas al siguiente evento permitido y devuelve operaciones, efectivo, posición y valor contable. Los casos de uso de investigación integrarán esa frontera con el almacenamiento y los trabajos locales. El esquema de parámetros pertenece a la estrategia y se comparte mediante un contrato de aplicación entre API y CLI.

La API operativa y el runner tienen superficies dedicadas. Véanse [el contrato de operación](../../apps/ops-api/AGENTS.md), [el ciclo del runner](../../apps/runner/AGENTS.md) y [el contrato de adaptadores](../../packages/adapters/AGENTS.md).

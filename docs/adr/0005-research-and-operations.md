# ADR 0005 | Separar investigación y operación

## Estado

Aceptado como base del repositorio.

## Decisión

- La lógica compartida se versiona en Python y consume eventos y capacidades normalizados.
- Los servicios locales de investigación tienen su propio Compose, se publican en loopback y guardan sus datos localmente.
- Operaciones tiene su propio proyecto Compose e imágenes fijadas por digest. Un portal externo aporta un enlace estable al panel. El código y las releases de operación viven en qtrade-engine.
- La primera entrega usa un replay sintético como caso verificable y deja la integración de proveedores para la investigación independiente. La selección del motor de backtesting se documenta después de comparar candidatos con el mismo caso.

## Consecuencias

Los dos entornos pueden evolucionar y desplegarse por separado. Los cambios de esquema y los límites de ejecución requieren sus propias pruebas. El despliegue del panel se valida sin credenciales de trading. En el piloto, el estado del runner se recupera y reconcilia antes de aceptar nuevas órdenes.

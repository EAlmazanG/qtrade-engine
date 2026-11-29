# Estructura del repositorio

```text
apps/
  research-api/    API local de investigación y futura gestión de trabajos
  research-web/    Interfaz local para estrategias, parámetros e informes
  ops-web/         Entrada web operativa independiente
  ops-api/         Contrato de consulta y comandos operativos
  runner/          Contrato y ciclo de vida del ejecutor de bots
packages/
  engine/          Núcleo Python y replay sintético
  adapters/        Contratos de proveedores, datos y ejecución
tests/fixtures/    Casos sintéticos con procedencia y resultados esperados
infra/            Imágenes y proyectos Compose por entorno
docs/             Plan, decisiones y runbooks
```

Las aplicaciones dependen de contratos del núcleo. Investigación y operación tienen sus propios puntos de entrada y dependencias. Los adaptadores son responsables de traducir formatos, capacidades y errores de cada plataforma. Los datos descargados, informes locales, estados y credenciales se guardan fuera del árbol versionado.

Los directorios de API operativa, runner y adaptadores contienen las condiciones de implementación. Consulta la [base de arquitectura](qtrade-engine.md) para las reglas de simulación, promoción y operación.

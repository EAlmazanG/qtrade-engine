# qtrade-engine

Propuesta para revisar en la rama de definición. El objetivo es investigar estrategias con datos reales, evaluar su robustez en local y operar bots supervisados en un servicio independiente instalado en el VPS del portal anfitrión.

Para los riesgos, las condiciones de viabilidad y las pruebas recomendadas, consulta la [revisión de viabilidad](feasibility-review.md).

## Alcance y criterios de aceptación

| Capacidad | Diseño propuesto | Evidencia de que funciona |
| --- | --- | --- |
| Datos históricos y en directo | Descarga incremental, importación y suscripciones en directo mediante adaptadores. Conservar procedencia, zona horaria, cobertura y fecha de disponibilidad. | La descarga se puede reanudar. Se detectan duplicados, huecos y datos atrasados. Una ejecución identifica la versión exacta de sus datos. |
| Estrategias reutilizables | Estrategias en Python con configuración tipada. Catálogo de indicadores, cálculos y reglas componibles. Las métricas de evaluación se calculan sobre operaciones, posiciones y valor de cartera. | Dos estrategias reutilizan un indicador y el mismo código de estrategia se ejecuta en replay y en paper trading. |
| Simulación y optimización | Motor de referencia por eventos, costes explícitos, protocolo temporal de evaluación y lotes locales con un presupuesto de CPU y memoria. | Un caso contable calculado a mano coincide. Una prueba detecta el uso de información futura. Una búsqueda registra todos sus ensayos, y el candidato puede repetirse con los mismos resultados. |
| Operación multiplataforma | Contratos separados para histórico, mercado en directo y ejecución. Matriz de capacidades por plataforma y mercado. | Un segundo adaptador supera la misma suite de contratos y ejecuta la estrategia compatible mediante configuración. |
| Frontend de investigación | Interfaz local para lanzar y comparar simulaciones, ver progreso, inspeccionar velas, señales, órdenes y ejecuciones, y exportar resultados. | Una señal se puede seguir desde su vela hasta su orden y su efecto sobre la cartera. La comparación muestra periodo, datos, costes y benchmark. |
| Frontend de operaciones | Panel separado para consultar estado, alertas, posiciones, órdenes y logs, desplegar versiones aprobadas y pausar o reanudar bots. | El panel muestra el estado confirmado por el runner, registra quién envió cada comando y conserva el histórico aunque se reinicie el servicio. |
| Registro de operaciones | Diario reconciliable y exportaciones basadas en ejecuciones, comisiones y movimientos. | Un periodo exportado cuadra con el extracto disponible de la plataforma o identifica las partidas que quedan por reconciliar. |
| Operación por agentes LLM | Interfaz programática para investigar estrategias y KPIs en local por encargo, auditar bots y ejecutar releases autorizadas. | Un agente reproduce un experimento mediante su identificador, entrega una propuesta con evidencias y diagnostica un fallo de staging mediante el diario y los logs. |
| Producción ligera e independiente | Runner, API, panel y despliegue viven en qtrade-engine. Un portal externo enlaza al panel. Investigación e históricos de trabajo permanecen en local. | Staging en paper supera reinicio y restauración. Dos releases de qtrade-engine usan el mismo enlace con la versión y los contenedores del portal anfitrión estables. |

## Arquitectura

```text
Local
  research-web → research-api → proceso de backtesting y lotes
                                     ↑             ↓
                              datos versionados   resultados
                                     │
                estrategia, indicadores, reglas de riesgo y contratos
                                     │
VPS                                  ↓
  ops-web → ops-api → comandos persistidos → runner → adaptador de ejecución
                          ↑                    │               ↕
                          └── diario y estado ─┘          plataforma
                                               ↑
                                    adaptador de mercado en directo
```

- **Núcleo compartido.** Eventos normalizados, indicadores, estrategias, órdenes, ejecuciones, posiciones y reglas de riesgo reutilizables. La estrategia recibe un reloj y datos ya disponibles en ese instante. Devuelve una intención o posición objetivo. La capa de riesgo decide si puede pasar a ejecución. El núcleo carece de dependencias de red, UI y persistencia.
- **Adaptadores.** Histórico y mercado en directo pueden tener proveedores distintos del broker. Cada uno traduce símbolos, formatos, precisión y sesiones. El de ejecución declara órdenes disponibles, tamaños mínimos, política de identificación de órdenes, estados, límites de frecuencia y capacidad de reconciliación. Una configuración incompatible se rechaza antes de arrancar. El núcleo y el esquema de parámetros se versionan junto con el código de la estrategia.
- **Investigación local.** Reutilizar FastAPI y Next.js de la plantilla. La API inicia, consulta y cancela trabajos que se ejecutan fuera del proceso HTTP. Propuesta inicial de almacenamiento en Parquet para series versionadas y SQLite para metadatos y resultados ligeros. Validar con el volumen real del primer proveedor. El código de cada estrategia vive en Python. El frontend edita sus hiperparámetros y lanza ejecuciones individuales o lotes, con validación y protocolos de evaluación comunes a la CLI. Véase la [base de arquitectura](../architecture/qtrade-engine.md).
- **Operación.** Un runner independiente del proceso HTTP es el único componente que envía órdenes y recibe sus credenciales. La API registra comandos duraderos y consulta el diario. Propuesta inicial de PostgreSQL propio del servicio para comandos, estado y auditoría. Medir el consumo antes de decidir el alojamiento de la instancia de base de datos. El MVP puede gestionar varios bots en un único runner, con límites agregados por cuenta y un único ejecutor activo por cuenta.
- **Promoción a producción.** Publicar un artefacto con versión de estrategia y motor, parámetros, instrumentos y granularidad, política de riesgo y referencia a la evaluación. Paper y real tienen estados, credenciales y registros separados. En producción se seleccionan versiones aprobadas del código y configuraciones validadas.

### Backtesting y realismo

1. **Contrato temporal de datos.** Registrar hora del evento, hora de disponibilidad y, en directo, hora de recepción. Una señal de cierre usa la vela ya cerrada y la orden solo es elegible desde el siguiente evento negociable según el modelo. Detectar huecos, duplicados y revisiones. Aplicar datos *point-in-time*, bajas de instrumentos, ajustes corporativos o rollovers cuando el mercado y el universo los requieran.
2. **Fidelidad explícita.** Empezar con OHLCV y supuestos conservadores. Una vela sola no permite resolver si el stop o el objetivo se tocó primero ni reconstruir la cola, el bid/ask o la liquidez. Tratar y mostrar casos ambiguos. Añadir trades, cotizaciones o libro solo cuando la estrategia lo requiera y existan históricos adecuados. Simular comisiones versionadas, spread y deslizamiento sin duplicarlos, redondeos, tamaños mínimos y costes específicos del instrumento. Añadir latencia, ejecución parcial, liquidez y rechazos según la granularidad disponible. [Almgren y Chriss sobre costes e impacto de ejecución](https://www.risk.net/journal-risk/2161150/optimal-execution-portfolio-transactions).
3. **Protocolo estadístico.** Separar cronológicamente desarrollo, validación y prueba final. Reservar la prueba final hasta elegir el candidato. Si su resultado conduce a retocar la estrategia, reservar otro periodo para una nueva evaluación final. Usar walk-forward para recalibraciones y una separación temporal adecuada si se solapan ventanas de resultados. Definir objetivo y restricciones antes de optimizar. Registrar todos los ensayos, incluso fallos y descartes. Comparar con un benchmark apropiado sobre las mismas fechas, universo, divisa, capital y supuestos. Mostrar rentabilidad neta, volatilidad, Sharpe con convención explícita, drawdown máximo y duración, exposición, rotación, costes y número de operaciones. Someter la selección a sensibilidad de parámetros, cambios de costes y subperiodos. Evaluar Sharpe deflactado o probabilidad de sobreajuste cuando el volumen y el diseño de ensayos lo permitan. [Deflated Sharpe Ratio](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) · [Probability of Backtest Overfitting](https://escholarship.org/uc/item/4w1110bb).
4. **Reproducibilidad y rendimiento.** Guardar versiones del código y dataset, parámetros, semilla si aplica, benchmark y supuestos de costes y ejecución. Medir tiempo y memoria con uno y varios ensayos en una máquina de referencia, tanto con caché fría como caliente. Reutilizar indicadores causales calculados sobre los mismos datos y paralelizar ensayos con límites. Una optimización que modifica la semántica de ejecución se identifica como aproximación. Antes de promover candidatos se repiten en el motor de referencia.
5. **Calibración gradual.** Comparar el replay, paper y las ejecuciones observadas por instrumento y horario. Medir diferencias de señal, disponibilidad, precio, costes y latencia. La calidad del backtest se evalúa por sus supuestos, trazabilidad y sensibilidad. La rentabilidad futura queda fuera de los criterios de aceptación del software.

### Operación y registro

- Persistir la intención antes de enviar una orden, con un identificador estable. Si el resultado es incierto, consultar el estado en la plataforma antes de decidir una repetición. Reconciliar órdenes, ejecuciones parciales, comisiones, saldos y posiciones al arrancar y reconectar. Bloquear nuevas órdenes ante divergencias o datos caducados. Probar desconexiones, respuestas ambiguas, duplicados, rechazos y reinicios.
- Aplicar límites de exposición, tamaño de orden y pérdida por bot y por cuenta. Definir tres acciones distintas en el panel. **Pausar** bloquea nuevas decisiones y mantiene la reconciliación. **Cancelar pendientes** y **cerrar posiciones** son comandos explícitos separados. **Reanudar** exige datos recientes, reconciliación y límites válidos. El panel diferencia un comando recibido de un estado confirmado por el runner.
- Mantener un diario de señales, decisiones de riesgo, órdenes, ejecuciones y acciones del operador y vincularlo a estrategia, versión y configuración. El exportable conserva cuenta, plataforma, fecha UTC, identificadores de plataforma, instrumento, cantidad, precio, divisas, comisión y su moneda. Añadir transferencias, tipo de cambio con fuente y fecha, y otros movimientos cuando apliquen. Conservar extractos o referencias de origen y registrar correcciones de forma auditable. Acordar después la jurisdicción, el formato y la cobertura necesarios para tributación.
- Dar visibilidad a la frescura de datos, últimos latidos, comandos pendientes, último éxito de reconciliación, errores y retrasos. El historial de órdenes y los logs operativos deben poder cruzarse por identificador, con secretos omitidos.

### Investigación y operaciones asistidas por LLM

- **Interfaz de investigación.** Ofrecer una CLI local con ayuda, formatos JSON versionados, errores tipados e identificadores para listar datos, estrategias y KPIs, validar configuraciones, lanzar y cancelar trabajos, consultar progreso, comparar resultados y exportar evidencia. La CLI y el frontend usan los mismos casos de uso. Añadir un servidor MCP como adaptador si los agentes elegidos se benefician de él.
- **Experimentos por encargo.** Cada tarea de investigación parte de una hipótesis o pregunta, un objetivo medible, datasets y ventanas autorizados y un presupuesto de ensayos, tiempo y recursos. El agente puede explorar estrategias, añadir indicadores o KPIs en una rama con pruebas y ejecutar lotes localmente. Su propuesta incluye benchmark, costes, resultados fuera de muestra, sensibilidad, ensayos descartados y referencias reproducibles. La apertura de la prueba final queda ligada al protocolo de evaluación.
- **Auditoría operativa.** Dar al agente acceso de lectura acotado a estado y versión, métricas, logs estructurados y diario con secretos omitidos y filtros por bot, intervalo e identificador de orden. El agente puede localizar el fallo, reproducirlo con un fixture, corregirlo en una rama y validarlo en CI y staging. Tratar el contenido de logs y datos de proveedores como datos de entrada.
- **Corrección y release por encargo.** Ofrecer un flujo de despliegue que reciba un entorno y un digest concretos, muestre el estado actual y el cambio previsto, registre la identidad que lo autorizó y ejecute comprobaciones de salud y reconciliación. Ante un fallo, aplicar el procedimiento de reversión compatible con el esquema y verificar el diario antes de reanudar. La identidad que audita es de solo lectura y el despliegue usa un permiso distinto limitado a qtrade-engine. La activación de trading real sigue siendo una acción explícita del operador. El LLM queda fuera del bucle de decisión y ejecución de órdenes.

## Integración con un portal externo

El portal puede abrir el panel de operaciones mediante una URL HTTPS estable. El entorno de staging permite probar cambios de red, autenticación, despliegue y reversión antes de aplicar la configuración del entorno operativo.

- **Portal como lanzador.** Dar de alta un enlace configurable al panel. El navegador abre la web de qtrade-engine, que sirve su API bajo el mismo origen. Una vista resumida integrada puede consumir un contrato de lectura versionado.
- **Entrada independiente.** Ejecutar qtrade-engine como proyecto Compose propio y publicar su web/API mediante un origen de qtrade-engine en Cloudflare Tunnel, con su propia política de Access y sin puertos del host publicados. Para ahorrar un conector, se puede reutilizar el túnel existente con una red Docker externa dedicada y un alias estable para el origen. Si interesa aislar también los reinicios del conector, usar un túnel y conector propios del proyecto. Base de datos y runner permanecen fuera de la red de entrada. Verificar el token de Access y los permisos de la API para cada comando. [Rutas de Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/concepts/routing/) · [Redes externas de Compose](https://docs.docker.com/compose/how-tos/networking/) · [Protección de aplicaciones con Cloudflare Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/).
- **Actualizaciones.** Construir y publicar imágenes versionadas fuera del VPS. El despliegue selecciona por digest las imágenes que corresponda actualizar dentro de qtrade-engine. Un cambio de estrategia puede actualizar solo el runner si conserva los contratos de API y datos. Mantener persistencia, límites medidos de CPU, RAM y disco, healthchecks, rotación de logs y restauración probada. En staging, recrear el origen y verificar que el conector vuelve a resolver su nombre tras un cambio de IP. Desplegar dos versiones y revertir una con el mismo enlace, comprobando que el portal anfitrión conserva su versión y sus contenedores. [Actualización de contenedores y DNS de Compose](https://docs.docker.com/compose/how-tos/networking/#updating-containers-on-the-network).
- Guardar secretos fuera de Git y el navegador, con permisos de trading mínimos, retiros deshabilitados cuando la plataforma lo permita y claves separadas por entorno. Validar recuperación y revocación antes de activar trading real.

## Current priority · local backtesting

The next delivery focuses on the local research workspace, replay fidelity and strategy investigation. It starts with market archives already available for local use. Keep the existing paper runtime, separate deployment configuration and operations panel ready for a later phase.

| Order | Work | Acceptance evidence |
| --- | --- | --- |
| 1. Dataset to report | Use a representative public Kraken history and an authorized US equity archive. Make coverage, gaps, session calendar, adjustments, provenance and costs visible before launching a run. Reuse the same input validation in the CLI and web. | From a fresh local workspace, register a dataset, run a strategy, reopen the saved report and reproduce it through the CLI. No provider account is required. |
| 2. Research workbench | Refine Backtesting, Experiments and Compare. Make strategy parameters, job state, filters, benchmark, equity curve, drawdown, costs and the signal-to-fill trail easy to inspect. | Verify the full browser workflow, including failed and cancelled jobs, report persistence after restart, and navigation with a representative trade history. Record job and report-loading times and use them to check for regressions. |
| 3. Replay fidelity | Audit next-eligible fills, fees, spread, slippage and corporate actions against hand-calculated cases. If daily US equities are selected for the first study, add daily sessions to the supported replay workflow with quantity fixed before the simulated fill and explicit auction assumptions. | Match the CLI and web reports and verify causal sizing, costs and gaps with regression cases. |
| 4. Strategy research | Preregister the comparison, cost stresses, time splits and trial budget. Run bounded experiments from the workbench or agent CLI. Freeze a candidate only after it meets the development criteria. | Produce a reproducible report with a matched benchmark and explain the selection. Score the frozen candidate once on an operator-controlled reserved sample. |

Use the [local development runbook](../runbooks/local-development.md#research-access-and-local-paper) for access requirements. Provider accounts become relevant when the research needs additional entitled data or fresh feed verification. Resume a supervised paper trial after a suitable candidate qualifies. VPS staging, LifeHub and real-money execution are later milestones.

### Non-crypto research sequence

- **US stocks and ETFs.** Support minute and daily backtesting from local archives. Build out a comparable development universe with independently sourced session calendars, split and dividend events and explicit execution assumptions.
- **Spot FX.** Start with EUR/USD and NZD/USD quote archives. Add bid/ask execution, a market-hours calendar, account currency, position sizing and an explicit policy for overnight financing before promoting FX results.
- **Other exposures.** Use compatible ETF histories for index, bond and commodity exposure where appropriate. Native futures require contract-level data, multipliers, tick values, expiry, rolls and margin accounting.
- **Paper after qualification.** Add a separate equity paper feed and replay-to-paper contract covering sessions, data freshness, opening fills and corporate actions. Add FX paper only after historical quote-side behavior is verified. The current Kraken paper runner covers spot crypto.

## Orden de entrega

| Fase | Entregable | Criterio de salida |
| --- | --- | --- |
| 0. Base de arquitectura | Definir los límites entre investigación, núcleo y operación, los contratos de estrategia y experimentación y las reglas del repositorio. | Documentación y criterios de verificación de la base registrados en la rama de definición. |
| 0b. Investigación de mercado y estrategia | Investigar por separado mercado, plataforma y fuente. Elegir la estrategia de referencia una vez definida la base, con la granularidad y capacidades que necesite. | Muestra de datos validada, capacidades verificadas y primera estrategia y plataforma acordadas antes del MVP. |
| 1. MVP de investigación | Un mercado y un adaptador histórico, estrategia Python, simulación por eventos, costes básicos, verificación temporal, CLI para agentes y frontend local. | Verificar contabilidad con un caso manual, seguir una señal hasta el informe y reproducir una ejecución desde la CLI con su identificador. |
| 2. Robustez y rendimiento | Walk-forward y prueba final reservada, estrés, lotes, benchmark, comparador, fidelidad adicional cuando los datos lo permitan y protocolo de investigación por encargo. | Un agente entrega una propuesta con KPI probado, comparación fuera de muestra y experimentos reproducibles dentro del presupuesto. |
| 3. MVP operativo en paper | Datos en directo, runner simulado, panel, pausa y reanudación, diario y exportación, consulta de auditoría, release independiente y staging en VPS. | Probar reconexión, reinicio, timeout ambiguo, límites, restauración y consumo. Diagnosticar un fallo desde la interfaz de auditoría y desplegar y revertir una versión con el enlace del portal anfitrión operativo. |
| 4. Piloto real | Un conector de ejecución, cuenta y límites explícitos, reconciliación reforzada y plan de reversión. | Activación manual tras revisar evidencias de paper; reconciliación y exportación verificadas contra extractos; alertas y controles operativos probados. |
| 5. Segunda plataforma | Segundo adaptador de mercado o ejecución, según prioridad. Mejoras de compatibilidad y de exportación a partir de casos reales. | La misma versión de una estrategia compatible se ejecuta por configuración y ambos conectores pasan la suite de contrato. |

Validar en la fase 0b el acceso, retención, granularidad, límites de frecuencia, instrumentos, comisiones, permisos, entorno de pruebas y derechos de uso de la fuente y plataforma elegidas. Si la estrategia depende de microestructura, esa validación pasa a ser un requisito del MVP de investigación.

## Cambios en la plantilla

| Ruta o grupo | Adaptación |
| --- | --- |
| `README.md` y `CONTRIBUTING.md` | Identidad, mapa local/VPS, puesta en marcha por entorno y proceso de contribución y promoción. |
| `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md` y guías locales | Una fuente canónica de reglas por área. Documentar tiempo, causalidad, dinero, órdenes, pruebas de contrato, protocolos de investigación, comandos para agentes y límites de acceso por entorno. |
| Aplicaciones | Base de investigación en `apps/research-api` y `apps/research-web`, y entrada operativa en `apps/ops-web`. `apps/ops-api` y `apps/runner` fijan las reglas de sus primeras entregas. |
| `packages/engine` y `packages/adapters` | Replay sintético comprobable en el núcleo y reglas de capacidad y recuperación en los adaptadores. Mantener dependencias de investigación e interfaces web fuera del runner. |
| `docs/architecture/`, `docs/adr/`, `docs/runbooks/` y `SECURITY.md` | Documentar límites entre dominios, protocolo temporal y simulación, estados de órdenes, despliegue, gestión de incidentes, secretos, backup y restauración. Registrar ADR solo para decisiones cerradas. |
| `docs/change-impact.json`, `scripts/docs_check.py`, `scripts/docs_suggest.py`, `Makefile` y `.github/` | Cambiar rutas y comprobaciones junto con cada movimiento. Agregar reglas por cambios de simulación, adaptadores y ejecución. CI con pruebas independientes y datos mínimos versionados; plantilla de PR con evidencia aplicable. |
| `infra/compose/`, `infra/docker/` y `.env.example` | Entornos de investigación y operación separados, más staging paper y despliegue por imagen versionada. Variables de ejemplo sin credenciales. Investigación en loopback y operaciones por digest y red de entrada dedicada. |

### Pautas de desarrollo

- Entregar cortes verticales comprobables con ejemplos pequeños y deterministas. Cada cambio en datos, costes, indicadores o contabilidad incluye pruebas de regresión donde pueda variar una decisión o un saldo.
- Mantener pruebas de contrato comunes para adaptadores y escenarios dorados compartidos por replay y paper. Controlar integridad del diario, precisión monetaria, orden de eventos y cambios de hora o sesión.
- Validar cambios de esquema y de estado con reinicio, recuperación y, cuando corresponda, migración y restauración. Probar comandos protegidos y aislamiento de credenciales en staging. CI usa fixtures o sandboxes autorizados y carece de claves reales.
- Cambios en métricas o supuestos de ejecución versionan el modelo y conservan la capacidad de interpretar informes anteriores. Los lotes guardan evidencia para comparar resultados y medir su coste operativo.
- Documentar límites antes de implementar extensiones. Dar prioridad al segundo adaptador real y a casos de uso observados antes de generalizar tipos de activos, diseñar un lenguaje de estrategias o introducir infraestructura de colas adicional.

## Estado de la base

La rama incorpora la separación de aplicaciones, un replay sintético con CLI y pruebas de causalidad y contabilidad, una web operativa inicial, Compose separado, publicación manual de la imagen web y guardrails. La [revisión de viabilidad](feasibility-review.md) y los [criterios de pruebas](../runbooks/testing.md) definen la evidencia necesaria para incorporar datos, simulación avanzada, optimización y ejecución.

The [first research iteration](research-iteration.md) provides the hourly backtest CLI and records the next delivery gates.

## Decisiones y trabajo pendiente

1. **Mercado y plataforma.** La [evaluación de plataformas](platform-evaluation.md) propone candidatos. La decisión queda pendiente de las muestras de datos y la prueba operativa de las cuentas.
2. **Estrategia y frecuencia.** Elegir la primera estrategia, su granularidad y su universo después de definir la arquitectura inicial.
3. **Forma de crear estrategias.** Acordado usar Python versionado para la lógica y el frontend local para editar hiperparámetros, configurar lotes y comparar resultados con controles estadísticos.
4. **Entrada de operaciones.** Confirmar en staging si el túnel actual se puede reutilizar con una red dedicada o conviene un conector propio. El panel y sus releases se sirven desde qtrade-engine en ambos casos.
5. **Informe para tributación.** Confirmar si el primer exportable debe incluir movimientos manuales y transferencias, además de las ejecuciones del bot, y quién consumirá el fichero. La moneda de informe y el formato se precisan con ese uso.

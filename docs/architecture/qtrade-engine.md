# Base de arquitectura de qtrade-engine

La lógica de estrategia se escribe en Python versionado. El frontend local permite editar sus hiperparámetros, ejecutar una configuración o un lote y comparar los resultados. El mercado, la plataforma y la estrategia de referencia se elegirán tras definir esta base. El [plan de producto](../product/project-plan.md) recoge los hitos y las decisiones pendientes.

## Límites de ejecución

| Área | Responsabilidad | Límite |
| --- | --- | --- |
| Núcleo Python | Evaluar estrategias, indicadores y reglas de riesgo sobre eventos normalizados. Producir intenciones y mantener reglas de cartera compartidas. | Consume datos disponibles en el instante de decisión a través de un reloj controlado. |
| Adaptadores | Traducir histórico, datos en directo y ejecución en cada plataforma. | Cada interfaz declara capacidades y traduce marcas de tiempo, instrumentos, tamaños, precisión y estados de órdenes. |
| Investigación local | Ingesta histórica, simulación, cola local de experimentos y generación de informes. | El frontend y la CLI usan las mismas validaciones y casos de uso. Los trabajos ejecutan fuera del proceso HTTP y conservan sus resultados al recargar la interfaz. |
| Operaciones en el VPS | Supervisar bots, reconciliar estado, persistir el diario y gestionar releases independientes. | El runner posee las credenciales de ejecución. El panel y la auditoría consumen la API operativa. Un portal externo abre la URL estable del panel. |

Replay, paper y live comparten el contrato de estrategia. Cada entorno elige su fuente de eventos, reloj, modelo de ejecución y persistencia. Una configuración incompatible con los datos o con las capacidades de la plataforma se rechaza antes de arrancar.

See the [technical analysis toolkit](technical-analysis.md) for indicator definitions, confirmation delays and multi-timeframe replay.

## Contrato de estrategia e hiperparámetros

Cada estrategia declara un identificador, una versión, las entradas requeridas y un esquema de hiperparámetros. El esquema incluye tipos, valores predeterminados, unidades, rangos permitidos, opciones discretas y restricciones entre campos cuando sean necesarias. El frontend genera los controles a partir del esquema. El backend es la autoridad de validación para frontend, CLI y lotes. Las opciones de búsqueda se limitan a los hiperparámetros que la estrategia declara como ajustables.

El resultado de evaluar una señal es una intención o posición objetivo. Las reglas de riesgo, el envío de órdenes y la contabilidad tienen sus propios contratos. Los indicadores que alimentan la estrategia consumen datos causalmente disponibles. Los KPIs de evaluación se calculan a partir del diario y de la serie de valor de cartera, con fórmula y versión identificables.

## Protocolo de optimización

1. Antes de lanzar un lote, guardar estrategia y versión, datos, espacio de búsqueda, presupuesto, semilla cuando aplique, objetivo, restricciones, benchmark, costes y divisiones temporales. El frontend debe presentar los intervalos y el objetivo antes de ejecutar el lote.
2. Evaluar candidatos con divisiones cronológicas. En walk-forward se calibran parámetros con el pasado disponible y se evalúan en ventanas posteriores. Cuando el cálculo o el horizonte de resultados se solapan entre ventanas, aplicar una separación temporal acorde. La prueba final se reserva hasta que el candidato y sus reglas de selección estén fijados. Solo el proceso de evaluación recibe la muestra final. El optimizador y el entorno del agente trabajan con los archivos y permisos de sus intervalos autorizados. Registrar ensayos por familia de hipótesis y ajustar transformaciones dentro de cada ventana.
3. Guardar cada ensayo con su configuración, estado, métricas por ventana y vínculo al lote, incluidos fallos y descartes. Comparar candidatos bajo el mismo benchmark, periodo, capital, costes y modelo de ejecución. Revisar dispersión entre ventanas, sensibilidad a ajustes pequeños y escenarios de costes. Cuando proceda, evaluar el efecto de probar múltiples variantes sobre la confianza de los resultados.
4. Congelar la configuración seleccionada y repetirla con el motor de referencia. Abrir la muestra final como evaluación explícita. Si se retoca la estrategia a partir del resultado final, reservar otro tramo de datos para una nueva evaluación final. El proceso produce una propuesta trazable para revisión y promoción a paper.

## Comprobaciones de la primera implementación

- La misma configuración validada por el frontend y la CLI genera el mismo manifiesto. Valores inválidos y combinaciones incompatibles devuelven errores de validación coherentes.
- Replay y paper deben producir las mismas intenciones y decisiones de riesgo con el mismo estado inicial, reloj, configuración, política de riesgo y secuencia de datos y de ejecuciones. El simulador verifica saldos, comisiones y posiciones con un caso calculado a mano.
- Una prueba falla si modificar datos futuros cambia una decisión histórica. Otra comprueba que la búsqueda queda limitada a las ventanas autorizadas y que los ensayos fallidos siguen en el registro.
- Un agente puede consultar un lote, recuperar los parámetros exactos, repetir un ensayo y entregar métricas con identificadores de evidencia. La auditoría de bots y las acciones autorizadas de release se prueban en staging cuando exista el runner de paper.

## Validación de la base

El replay sintético aplica una intención al comienzo de la vela siguiente y contabiliza comisiones por ejecución. Sirve como caso de referencia para comparar un motor propio con uno existente antes de elegir el simulador definitivo. Los contratos de la API operativa, el runner y los adaptadores se revisan con los criterios de la [revisión de viabilidad](../product/feasibility-review.md) antes de sus primeras implementaciones.

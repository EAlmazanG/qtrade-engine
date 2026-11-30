# Interfaces

La web local utiliza Next.js y se sirve en loopback. Su primera pantalla identifica el entorno y indica el comando de referencia por terminal. La primera entrega de investigación añadirá el catálogo, el formulario derivado del esquema de hiperparámetros, la consulta de trabajos y el detalle de las operaciones.

La web de operaciones tiene una imagen propia con una página de estado y una ruta de salud. La futura API operativa se publicará en el mismo origen mediante el gateway. El panel mostrará estados confirmados por el runner y paginará diario y logs. Un portal externo abre la URL estable del panel como módulo externo.

## Local backtest workbench

The workbench uploads and selects registered datasets, renders fields from the strategy schema, and follows persisted runs. The server route proxies the research endpoints to the configured internal API origin. The browser stores the run ID in the page URL and loads that report again after a reload. The downloaded JSON preserves the full ledger and decimal strings. The chart uses numeric projections for display.

The experiments page configures development batches, follows progress and cancellation, and compares validation results under baseline and stressed costs. It reads versioned reports through the same-origin research proxy. Final evaluation runs outside this interface.

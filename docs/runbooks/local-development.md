# Desarrollo local

1. Usa Node 22 y Python 3.12. Ejecuta `make setup` para instalar las dependencias fijadas.
2. Ejecuta `make reference` para comprobar el replay y ver su salida JSON.
3. Arranca con `make dev-up` y consulta la web y la API en `127.0.0.1:3000` y `127.0.0.1:8000`.
4. Consulta `make dev-logs` o para los servicios con `make dev-down`. Compose conserva el volumen de datos al parar.

Activa puertos alternativos en `.env` según `.env.example`. Guarda datasets, informes y archivos de experimentos en `var/` o en la ubicación local acordada. Los escenarios sintéticos de CI viven en `tests/fixtures`.

Para una entrada distinta del replay, usa `PYTHONPATH=packages/engine python3 -m qtrade_engine ruta/al/fixture.json`. El resultado identifica la versión de esquema, el hash del fixture, sus parámetros y el registro de ejecuciones. Un error de entrada devuelve un código distinto de cero y un diagnóstico JSON.

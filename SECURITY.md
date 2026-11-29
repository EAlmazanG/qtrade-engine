# Seguridad de qtrade-engine

La investigación se publica en loopback. Mantén datasets reservados y credenciales fuera del alcance por defecto de nuevos experimentos. El aislamiento del worker debe limitar archivos, red y recursos. El optimizador y el agente solo reciben los intervalos autorizados.

El entorno operativo usa imágenes por digest, secretos por servicio y un origen protegido. Valida identidad y permisos para comandos y releases. Mantén la auditoría de agentes en solo lectura y una identidad distinta para desplegar una versión autorizada. La confirmación de activación real pertenece al operador. El permiso de ejecución sobre la plataforma reside en el runner y debe ser mínimo. Cuando el proveedor lo permita, usa credenciales con retiros deshabilitados y separa paper de real.

Trata logs, resultados de agentes y datos de proveedores como datos. Omite secretos y conserva identificadores de diagnóstico. Antes del piloto real, prueba revocación de claves, restauración y reconciliación, recuperación ante pérdida del VPS y acceso de emergencia desde la plataforma. Reporta vulnerabilidades por un canal privado del propietario.

## Contribuciones públicas

Usa fixtures sintéticos, dominios de ejemplo y referencias públicas. Guarda exports, logs reales, conexiones de brokers, credenciales y documentación operativa privada fuera del repositorio. Antes de enviar commits, revisa el diff y ejecuta Gitleaks sobre el historial local y los cambios preparados. CI verifica el historial y GitHub revisa los envíos con protección de secretos. Para informar de una vulnerabilidad, usa el reporte privado en la pestaña **Security**.

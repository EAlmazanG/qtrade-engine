# Persistencia y migraciones

La API de investigación conserva la base de Alembic y utiliza SQLite. Ejecuta `make api-migrate` desde la raíz para aplicar migraciones al destino local. Para seleccionar otro archivo, proporciona `DATABASE_URL` al comando. Las revisiones se incorporan junto a su primer cambio de esquema.

Los historiales y resultados de investigación tendrán metadatos y referencias versionadas. La API operativa tendrá esquema y migraciones independientes cuando incorpore el diario y los comandos. Antes de una actualización de operaciones, verificar backup, restauración y compatibilidad de esquema con la imagen anterior. Una restauración debe reconciliar la actividad de la plataforma posterior al último backup antes de reanudar.

-- Actualiza una base creada con la versión anterior de db/esquema.sql.
-- Se puede ejecutar varias veces: scripts\crear_bd.py la aplica siempre.
ALTER TABLE usuario ALTER COLUMN usuario TYPE varchar(120);
ALTER TABLE usuario ALTER COLUMN hash_contrasena TYPE varchar(120);
ALTER TABLE usuario ALTER COLUMN correo_institucional SET DEFAULT '';
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS ci varchar(15) UNIQUE;
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS vigencia_acreditacion date;
ALTER TABLE sena ADD COLUMN IF NOT EXISTS version smallint NOT NULL DEFAULT 1;
CREATE INDEX IF NOT EXISTS idx_bitacora_fecha ON bitacora_entrenamiento (fecha_hora DESC);

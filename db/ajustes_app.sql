-- Ajustes del esquema para lo que la aplicación guarda (se ejecuta después de
-- esquema.sql y se puede ejecutar varias veces sin error).
--
-- Diferencias con el diagrama ER de la tesis (actualizar el diagrama):
--   usuario.hash_contrasena   char(60) -> varchar(255): se usa PBKDF2-SHA256
--                             (formato pbkdf2_sha256$iteraciones$sal$hash), no bcrypt.
--   usuario.ci                nuevo: CI del entrenador (también es su contraseña inicial).
--   usuario.vigencia_certificado nuevo: mes de vencimiento del certificado LSB (AAAA-MM).
--   sena.version              nuevo: versión de captura (sube al recapturar una seña, RF-21).
--   muestra_dataset.participante_anonimo int -> varchar(12): códigos P01, C01...
--   muestra_dataset.n_muestras nuevo: cuántas muestras tiene el archivo .npy.
--   muestra_dataset.particion varchar(12) -> varchar(15): «entrenamiento» tiene 13 letras;
--                             admite también 'prueba' (partición por persona).
--   bitacora_entrenamiento.accion varchar(20) -> varchar(30).

ALTER TABLE usuario ALTER COLUMN hash_contrasena TYPE varchar(255);
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS ci varchar(20) NOT NULL DEFAULT '';
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS vigencia_certificado char(7);
ALTER TABLE usuario ALTER COLUMN correo_institucional SET DEFAULT '';

ALTER TABLE sena ADD COLUMN IF NOT EXISTS version smallint NOT NULL DEFAULT 1;

ALTER TABLE muestra_dataset ALTER COLUMN participante_anonimo TYPE varchar(12);
ALTER TABLE muestra_dataset ALTER COLUMN particion TYPE varchar(15);
ALTER TABLE muestra_dataset ADD COLUMN IF NOT EXISTS n_muestras int NOT NULL DEFAULT 0;
ALTER TABLE muestra_dataset ALTER COLUMN fecha_captura SET DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS uq_muestra_archivo ON muestra_dataset (ruta_npy);

ALTER TABLE bitacora_entrenamiento ALTER COLUMN accion TYPE varchar(30);

CREATE UNIQUE INDEX IF NOT EXISTS uq_video_sena ON video_sena (id_sena, ruta_archivo);
CREATE INDEX IF NOT EXISTS idx_bitacora_fecha ON bitacora_entrenamiento (fecha_hora DESC);
CREATE INDEX IF NOT EXISTS idx_historial_fecha ON historial_traduccion (fecha_hora DESC);

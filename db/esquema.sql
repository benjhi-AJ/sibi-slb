-- SIBI-LSB · Modelo relacional (PostgreSQL 15+). Figura 3.26 del proyecto de grado.
-- La tabla embedding_sena se crea aparte (esquema_embedding_pgvector.sql o
-- esquema_embedding_simple.sql) según esté instalada o no la extensión pgvector.
--
-- Ajustes respecto a la versión anterior (para que coincida con lo que guarda la app):
--   usuario.hash_contrasena      varchar(160): PBKDF2-SHA256 «pbkdf2_sha256$iteraciones$sal$hash»
--   usuario.ci, usuario.certificado_vence: datos del entrenador (contraseña inicial = CI; vigencia LSB)
--   muestra_dataset: participante como código anónimo (P01, C01), filas del .npy, origen y usuario
--   video_sena: formato (webp/mp4), archivo de origen y probabilidad del MLP de la muestra elegida

CREATE TABLE IF NOT EXISTS "rol" (
  "id_rol" serial PRIMARY KEY,
  "nombre" varchar(20) UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS "usuario" (
  "id_usuario" serial PRIMARY KEY,
  "id_rol" int NOT NULL REFERENCES "rol" ("id_rol"),
  "nombres" varchar(120) NOT NULL,
  "usuario" varchar(40) UNIQUE NOT NULL,
  "ci" varchar(20) NOT NULL DEFAULT '',
  "correo_institucional" varchar(120) NOT NULL DEFAULT '',
  "hash_contrasena" varchar(160) NOT NULL,
  "respaldo_acreditacion" varchar(255),
  "certificado_vence" char(7),
  "activo" boolean NOT NULL DEFAULT true,
  "intentos_fallidos" smallint NOT NULL DEFAULT 0,
  "bloqueado_hasta" timestamp
);

CREATE TABLE IF NOT EXISTS "categoria" (
  "id_categoria" serial PRIMARY KEY,
  "nombre" varchar(60) UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS "sena" (
  "id_sena" serial PRIMARY KEY,
  "id_categoria" int NOT NULL REFERENCES "categoria" ("id_categoria"),
  "id_usuario_creador" int NOT NULL REFERENCES "usuario" ("id_usuario"),
  "glosa" varchar(80) UNIQUE NOT NULL,
  "tipo" varchar(10) NOT NULL CHECK ("tipo" IN ('estatica', 'dinamica')),
  "estado" varchar(20) NOT NULL DEFAULT 'borrador',
  "version" smallint NOT NULL DEFAULT 1,
  "intentos_entrenamiento" smallint NOT NULL DEFAULT 0,
  "motivo_eliminacion" text,
  "fecha_archivado" timestamp,
  "fecha_registro" timestamp NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS "video_sena" (
  "id_video" serial PRIMARY KEY,
  "id_sena" int NOT NULL REFERENCES "sena" ("id_sena"),
  "ruta_archivo" varchar(255) NOT NULL,
  "formato" varchar(5) NOT NULL DEFAULT 'mp4',
  "duracion_ms" int,
  "archivo_origen" varchar(255),
  "probabilidad_mlp" real,
  UNIQUE ("id_sena", "ruta_archivo")
);

CREATE TABLE IF NOT EXISTS "muestra_dataset" (
  "id_muestra" serial PRIMARY KEY,
  "id_sena" int NOT NULL REFERENCES "sena" ("id_sena"),
  "id_usuario" int REFERENCES "usuario" ("id_usuario"),
  "origen" varchar(10) NOT NULL DEFAULT 'app',
  "ruta_npy" varchar(255) NOT NULL,
  "fila_inicio" int NOT NULL,
  "fila_fin" int NOT NULL,
  "particion" varchar(13) NOT NULL,
  "participante_anonimo" varchar(10) NOT NULL,
  "version_captura" smallint NOT NULL DEFAULT 1,
  "fecha_captura" timestamp NOT NULL,
  UNIQUE ("ruta_npy", "fila_inicio")
);

CREATE TABLE IF NOT EXISTS "version_modelo" (
  "id_version" serial PRIMARY KEY,
  "id_usuario_aprobador" int NOT NULL REFERENCES "usuario" ("id_usuario"),
  "tipo_modelo" varchar(3) NOT NULL,
  "numero" smallint NOT NULL,
  "ruta_keras" varchar(255) NOT NULL,
  "exactitud_global" real NOT NULL,
  "exactitud_clases_previas" real,
  "activa" boolean NOT NULL DEFAULT false,
  "fecha" timestamp NOT NULL DEFAULT now(),
  "observacion" text,
  UNIQUE ("tipo_modelo", "numero")
);
-- bases creadas antes de esta columna
ALTER TABLE "version_modelo" ADD COLUMN IF NOT EXISTS "observacion" text;
COMMENT ON COLUMN "version_modelo"."observacion" IS 'p. ej. modelo provisional de demostración (datos de una sola persona)';

CREATE TABLE IF NOT EXISTS "metrica_clase" (
  "id_metrica" serial PRIMARY KEY,
  "id_version" int NOT NULL REFERENCES "version_modelo" ("id_version"),
  "id_sena" int NOT NULL REFERENCES "sena" ("id_sena"),
  "precision" real,
  "exhaustividad" real,
  "f1" real,
  "soporte" int,
  UNIQUE ("id_version", "id_sena")
);

CREATE TABLE IF NOT EXISTS "bitacora_entrenamiento" (
  "id_evento" serial PRIMARY KEY,
  "id_usuario" int REFERENCES "usuario" ("id_usuario"),
  "id_sena" int REFERENCES "sena" ("id_sena"),
  "accion" varchar(20) NOT NULL,
  "detalle" text,
  "fecha_hora" timestamp NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS "historial_traduccion" (
  "id_registro" serial PRIMARY KEY,
  "id_sena" int REFERENCES "sena" ("id_sena"),
  "direccion" char(1) NOT NULL CHECK ("direccion" IN ('A', 'B')),
  "entrada" text NOT NULL,
  "salida" text NOT NULL,
  "similitud_o_confianza" real,
  "tiempo_respuesta_ms" int NOT NULL,
  "fecha_hora" timestamp NOT NULL DEFAULT now()
);

COMMENT ON COLUMN "rol"."nombre" IS 'administrador o docente';
COMMENT ON COLUMN "usuario"."hash_contrasena" IS 'PBKDF2-SHA256: pbkdf2_sha256$iteraciones$sal_hex$hash_hex';
COMMENT ON COLUMN "usuario"."activo" IS 'baja lógica';
COMMENT ON COLUMN "usuario"."certificado_vence" IS 'vigencia del certificado LSB, AAAA-MM';
COMMENT ON COLUMN "sena"."tipo" IS 'estatica o dinamica';
COMMENT ON COLUMN "sena"."estado" IS 'borrador, capturando, validada, entrenando, activa, inactiva, en_modificacion, rechazada, archivada';
COMMENT ON COLUMN "sena"."intentos_entrenamiento" IS 'máximo 3';
COMMENT ON COLUMN "video_sena"."formato" IS 'webp (seña estática, imagen recortada a la mano) o mp4 (seña con movimiento)';
COMMENT ON COLUMN "video_sena"."probabilidad_mlp" IS 'probabilidad del MLP de la muestra elegida (criterio de mayor confiabilidad)';
COMMENT ON COLUMN "muestra_dataset"."origen" IS 'dataset (extracción de fotos) o app (captura en la pantalla Entrenar)';
COMMENT ON COLUMN "muestra_dataset"."fila_inicio" IS 'primera fila del .npy de esta captura (incluida)';
COMMENT ON COLUMN "muestra_dataset"."fila_fin" IS 'última fila del .npy de esta captura (excluida)';
COMMENT ON COLUMN "muestra_dataset"."particion" IS 'entrenamiento, validacion o prueba (por persona)';
COMMENT ON COLUMN "muestra_dataset"."participante_anonimo" IS 'código anónimo: P01... (dataset) o C01... (app)';
COMMENT ON COLUMN "version_modelo"."tipo_modelo" IS 'MLP o GRU';
COMMENT ON COLUMN "bitacora_entrenamiento"."accion" IS 'crear, capturar, aprobar, restaurar, desactivar, eliminar, sesion, otro';
COMMENT ON COLUMN "bitacora_entrenamiento"."detalle" IS 'motivo o error';
COMMENT ON COLUMN "historial_traduccion"."direccion" IS 'A (LSB a texto) o B (texto a LSB)';

CREATE INDEX IF NOT EXISTS "idx_muestra_sena" ON "muestra_dataset" ("id_sena");
CREATE INDEX IF NOT EXISTS "idx_historial_fecha" ON "historial_traduccion" ("fecha_hora");

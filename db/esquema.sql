-- Requiere la extensión pgvector
CREATE EXTENSION IF NOT EXISTS vector;

-- SQL dump generated using DBML (dbml.dbdiagram.io)
-- Database: PostgreSQL
-- Generated at: 2026-12-05T23:15:27.598Z

CREATE TABLE "rol" (
  "id_rol" serial PRIMARY KEY,
  "nombre" varchar(20) UNIQUE NOT NULL
);

CREATE TABLE "usuario" (
  "id_usuario" serial PRIMARY KEY,
  "id_rol" int NOT NULL,
  "nombres" varchar(120) NOT NULL,
  "usuario" varchar(120) UNIQUE NOT NULL,
  "ci" varchar(15) UNIQUE,
  "correo_institucional" varchar(120) NOT NULL DEFAULT '',
  "hash_contrasena" varchar(120) NOT NULL,
  "vigencia_acreditacion" date,
  "respaldo_acreditacion" varchar(255),
  "activo" boolean NOT NULL DEFAULT true,
  "intentos_fallidos" smallint NOT NULL DEFAULT 0,
  "bloqueado_hasta" timestamp
);

CREATE TABLE "categoria" (
  "id_categoria" serial PRIMARY KEY,
  "nombre" varchar(60) UNIQUE NOT NULL
);

CREATE TABLE "sena" (
  "id_sena" serial PRIMARY KEY,
  "id_categoria" int NOT NULL,
  "id_usuario_creador" int NOT NULL,
  "glosa" varchar(80) UNIQUE NOT NULL,
  "tipo" varchar(10) NOT NULL,
  "estado" varchar(20) NOT NULL DEFAULT 'borrador',
  "intentos_entrenamiento" smallint NOT NULL DEFAULT 0,
  "version" smallint NOT NULL DEFAULT 1,
  "motivo_eliminacion" text,
  "fecha_archivado" timestamp,
  "fecha_registro" timestamp NOT NULL DEFAULT (now())
);

CREATE TABLE "video_sena" (
  "id_video" serial PRIMARY KEY,
  "id_sena" int NOT NULL,
  "ruta_archivo" varchar(255) NOT NULL,
  "duracion_ms" int
);

CREATE TABLE "embedding_sena" (
  "id_embedding" serial PRIMARY KEY,
  "id_sena" int UNIQUE NOT NULL,
  "embedding" vector(768) NOT NULL,
  "modelo_sbert" varchar(80) NOT NULL
);

CREATE TABLE "muestra_dataset" (
  "id_muestra" serial PRIMARY KEY,
  "id_sena" int NOT NULL,
  "ruta_npy" varchar(255) NOT NULL,
  "particion" varchar(12) NOT NULL,
  "participante_anonimo" int NOT NULL,
  "version_captura" smallint NOT NULL DEFAULT 1,
  "fecha_captura" timestamp NOT NULL
);

CREATE TABLE "version_modelo" (
  "id_version" serial PRIMARY KEY,
  "id_usuario_aprobador" int NOT NULL,
  "tipo_modelo" varchar(3) NOT NULL,
  "ruta_keras" varchar(255) NOT NULL,
  "exactitud_global" real NOT NULL,
  "exactitud_clases_previas" real,
  "activa" boolean NOT NULL DEFAULT false,
  "fecha" timestamp NOT NULL DEFAULT (now())
);

CREATE TABLE "metrica_clase" (
  "id_metrica" serial PRIMARY KEY,
  "id_version" int NOT NULL,
  "id_sena" int NOT NULL,
  "precision" real,
  "exhaustividad" real,
  "f1" real
);

CREATE TABLE "bitacora_entrenamiento" (
  "id_evento" serial PRIMARY KEY,
  "id_usuario" int NOT NULL,
  "id_sena" int,
  "accion" varchar(20) NOT NULL,
  "detalle" text,
  "fecha_hora" timestamp NOT NULL DEFAULT (now())
);

CREATE TABLE "historial_traduccion" (
  "id_registro" serial PRIMARY KEY,
  "id_sena" int,
  "direccion" char(1) NOT NULL,
  "entrada" text NOT NULL,
  "salida" text NOT NULL,
  "similitud_o_confianza" real,
  "tiempo_respuesta_ms" int NOT NULL,
  "fecha_hora" timestamp NOT NULL DEFAULT (now())
);

COMMENT ON COLUMN "rol"."nombre" IS 'administrador o docente';

COMMENT ON COLUMN "usuario"."usuario" IS 'nombre de acceso; los docentes usan su correo o CI';

COMMENT ON COLUMN "usuario"."ci" IS 'cédula de identidad; contraseña inicial del docente';

COMMENT ON COLUMN "usuario"."hash_contrasena" IS 'bcrypt ($2b$, 60 caracteres); pbkdf2_sha256$sal$hash solo para usuarios importados de sistema.json, se pasa a bcrypt al iniciar sesión';

COMMENT ON COLUMN "usuario"."vigencia_acreditacion" IS 'mes hasta el que vale el certificado LSB (día 1)';

COMMENT ON COLUMN "usuario"."bloqueado_hasta" IS 'bloqueo de 15 min tras 5 intentos fallidos';

COMMENT ON COLUMN "usuario"."activo" IS 'baja lógica';

COMMENT ON COLUMN "sena"."tipo" IS 'estatica o dinamica';

COMMENT ON COLUMN "sena"."estado" IS 'borrador, capturando, validada, entrenando, activa, inactiva, en_modificacion, rechazada, archivada';

COMMENT ON COLUMN "sena"."intentos_entrenamiento" IS 'máximo 3';

COMMENT ON COLUMN "sena"."version" IS 'sube cuando la seña cambia de forma y se vuelve a capturar';

COMMENT ON COLUMN "embedding_sena"."embedding" IS 'pgvector; índice HNSW con vector_cosine_ops';

COMMENT ON COLUMN "muestra_dataset"."particion" IS 'entrenamiento o validacion';

COMMENT ON COLUMN "version_modelo"."tipo_modelo" IS 'MLP o GRU';

COMMENT ON COLUMN "bitacora_entrenamiento"."accion" IS 'iniciar_sesion, bloquear, crear, editar, desactivar, reactivar, capturar, entrenar, aprobar, conservar, rechazar, eliminar, modificar, restaurar, cambiar_estado, error';

COMMENT ON COLUMN "bitacora_entrenamiento"."detalle" IS 'texto que muestra la bitácora: motivo o error';

COMMENT ON COLUMN "historial_traduccion"."direccion" IS 'A o B';

ALTER TABLE "usuario" ADD FOREIGN KEY ("id_rol") REFERENCES "rol" ("id_rol") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "sena" ADD FOREIGN KEY ("id_categoria") REFERENCES "categoria" ("id_categoria") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "sena" ADD FOREIGN KEY ("id_usuario_creador") REFERENCES "usuario" ("id_usuario") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "video_sena" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "embedding_sena" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "muestra_dataset" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "version_modelo" ADD FOREIGN KEY ("id_usuario_aprobador") REFERENCES "usuario" ("id_usuario") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "metrica_clase" ADD FOREIGN KEY ("id_version") REFERENCES "version_modelo" ("id_version") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "metrica_clase" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "bitacora_entrenamiento" ADD FOREIGN KEY ("id_usuario") REFERENCES "usuario" ("id_usuario") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "bitacora_entrenamiento" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

ALTER TABLE "historial_traduccion" ADD FOREIGN KEY ("id_sena") REFERENCES "sena" ("id_sena") DEFERRABLE INITIALLY IMMEDIATE;

-- Búsqueda por similitud coseno (Pipeline B)
CREATE INDEX "idx_embedding_hnsw" ON "embedding_sena" USING hnsw ("embedding" vector_cosine_ops);

-- Bitácora más reciente primero (pantalla P10)
CREATE INDEX "idx_bitacora_fecha" ON "bitacora_entrenamiento" ("fecha_hora" DESC);

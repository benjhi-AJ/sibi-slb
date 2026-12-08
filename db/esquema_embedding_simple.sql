-- Embeddings SIN pgvector: el vector se guarda como real[] y la similitud coseno se
-- calcula en Python. Sirve mientras no esté instalada la extensión; con pocas señas
-- (decenas o cientos) es igual de rápido. Al instalar pgvector se migra a vector(768).
CREATE TABLE IF NOT EXISTS "embedding_sena" (
  "id_embedding" serial PRIMARY KEY,
  "id_sena" int UNIQUE NOT NULL REFERENCES "sena" ("id_sena"),
  "embedding" real[] NOT NULL CHECK (cardinality("embedding") = 768),
  "modelo_sbert" varchar(80) NOT NULL
);

COMMENT ON COLUMN "embedding_sena"."embedding" IS 'real[768] normalizado; similitud coseno en la aplicación (sin pgvector)';

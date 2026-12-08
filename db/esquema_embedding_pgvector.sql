-- Embeddings de Sentence-BERT con pgvector (búsqueda por similitud coseno, RF-10).
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS "embedding_sena" (
  "id_embedding" serial PRIMARY KEY,
  "id_sena" int UNIQUE NOT NULL REFERENCES "sena" ("id_sena"),
  "embedding" vector(768) NOT NULL,
  "modelo_sbert" varchar(80) NOT NULL
);

COMMENT ON COLUMN "embedding_sena"."embedding" IS 'pgvector; índice HNSW con vector_cosine_ops';
CREATE INDEX IF NOT EXISTS "idx_embedding_hnsw" ON "embedding_sena" USING hnsw ("embedding" vector_cosine_ops);

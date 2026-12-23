BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS services (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_system text NOT NULL,
    source_id text NOT NULL,
    name text NOT NULL,
    source_url text,
    eligibility_text text,
    min_age smallint CHECK (min_age >= 0),
    max_age smallint CHECK (max_age >= 0),
    max_median_income_pct numeric CHECK (max_median_income_pct > 0),
    region_code text,
    UNIQUE (source_system, source_id),
    CHECK (min_age <= max_age)
);

COMMENT ON COLUMN services.max_median_income_pct IS
    'Percentage of the applicable median income, e.g. 75 for 75%. NULL means no normalized threshold is recorded.';
COMMENT ON COLUMN services.region_code IS
    'Region code from the source. NULL means no region code is recorded.';

CREATE TABLE IF NOT EXISTS documents (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    service_id bigint REFERENCES services (id),
    source_system text NOT NULL,
    source_id text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('welfare_service', 'law_article')),
    title text NOT NULL,
    source_url text,
    article_ref text,
    content text NOT NULL CHECK (btrim(content) <> ''),
    UNIQUE (source_system, source_id),
    CHECK (
        (source_type = 'welfare_service' AND service_id IS NOT NULL AND article_ref IS NULL)
        OR (source_type = 'law_article' AND service_id IS NULL AND article_ref IS NOT NULL)
    )
);

COMMENT ON COLUMN documents.source_id IS
    'Stable source identifier for this document. For law articles, include both the law identifier and the article identifier.';

CREATE INDEX IF NOT EXISTS documents_service_id_idx ON documents (service_id);

CREATE TABLE IF NOT EXISTS chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    content text NOT NULL CHECK (btrim(content) <> ''),
    embedding vector(1536) NOT NULL,
    UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
    ON chunks USING hnsw (embedding vector_cosine_ops);

COMMIT;

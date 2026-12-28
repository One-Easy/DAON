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
    '기준 중위소득 비율(75%는 75로 저장). NULL은 기준값 미등록';
COMMENT ON COLUMN services.region_code IS
    '원본 지역 코드. NULL은 코드 미등록';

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
    -- 복지 문서는 서비스 ID, 법령은 조문 번호로 원문 연결
    CHECK (
        (source_type = 'welfare_service' AND service_id IS NOT NULL AND article_ref IS NULL)
        OR (source_type = 'law_article' AND service_id IS NULL AND article_ref IS NOT NULL)
    )
);

COMMENT ON COLUMN documents.source_id IS
    '원문 고유 ID. 법령은 법령 ID와 조문 ID를 조합';

CREATE INDEX IF NOT EXISTS documents_service_id_idx ON documents (service_id);

CREATE TABLE IF NOT EXISTS chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    content text NOT NULL CHECK (btrim(content) <> ''),
    embedding vector(1536) NOT NULL,
    UNIQUE (document_id, chunk_index)
);

-- 코사인 거리 연산자(<=>)로 검색할 때 사용하는 인덱스
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
    ON chunks USING hnsw (embedding vector_cosine_ops);

COMMIT;

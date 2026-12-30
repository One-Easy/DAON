"""복지 문서 분할 및 임베딩 저장."""
import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
import tiktoken
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/processed/day4-chunks.jsonl"
DIM = 1536


def split_text(text, encoding, size=512, overlap=50):
    """UTF-8 문자가 잘리지 않도록 토큰 경계 조정."""
    if not 0 <= overlap < size or not text.strip():
        raise ValueError("Invalid window or blank document")
    ids = encoding.encode_ordinary(text)
    start = 0
    while start < len(ids):
        end = min(start + size, len(ids))
        while end > start:
            try:
                value = encoding.decode(ids[start:end], errors="strict")
            except UnicodeDecodeError:
                end -= 1
                continue
            # 잘라낸 본문을 따로 인코딩하면 토큰 수가 달라질 수 있음
            if len(encoding.encode_ordinary(value)) <= size:
                break
            end -= 1
        if end == start:
            raise ValueError("Window too small for a character")
        if value.strip():
            yield start, end, value
        if end == len(ids):
            return
        nxt = max(start + 1, end - overlap)
        # 10으로 시작하는 UTF-8 후속 바이트는 건너뛰고 다음 문자부터 시작
        while nxt < end and encoding.decode_single_token_bytes(ids[nxt])[0] & 0xC0 == 0x80:
            nxt += 1
        start = nxt


def embed(client, deployment, texts):
    result = client.embeddings.create(model=deployment, input=texts)
    # 응답 순서가 달라도 입력 청크에 맞는 벡터를 연결
    rows = sorted(result.data, key=lambda r: r.index)
    if [r.index for r in rows] != list(range(len(texts))):
        raise ValueError("Missing or repeated embedding index")
    for row in rows:
        v = row.embedding
        if len(v) != DIM or not all(map(math.isfinite, v)) or not any(v):
            raise ValueError("Expected a finite, nonzero 1536-dimensional vector")
    return [row.embedding for row in rows]


def save(conn, docs, rows, vectors):
    if not rows or len(rows) != len(vectors):
        raise ValueError("Incomplete batch")
    with conn.transaction():
        # 모델 호출 중 원문이 바뀌었으면 이전 본문으로 만든 벡터는 저장하지 않음
        current = conn.execute(
            "SELECT id, content FROM documents WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
            (list(docs),),
        ).fetchall()
        if dict(current) != docs:
            raise RuntimeError("Source changed. Regenerate the preview.")
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chunks (document_id, chunk_index, content, embedding)
                   VALUES (%s, %s, %s, %s::vector)""",
                [(r["document_id"], r["chunk_index"], r["content"], json.dumps(v))
                 for r, v in zip(rows, vectors, strict=True)],
            )


def run(conn, write, limit):
    docs = dict(conn.execute(
        """SELECT id, content FROM documents WHERE source_type = 'welfare_service'
           ORDER BY id LIMIT %s""", (limit,)
    ).fetchall())
    if not docs:
        raise RuntimeError("No welfare documents")
    enc = tiktoken.get_encoding("cl100k_base")
    rows = []
    for doc_id, text in docs.items():
        pieces = list(split_text(text, enc))
        if not pieces:
            raise ValueError(f"No usable text in document {doc_id}")
        for i, (start, end, value) in enumerate(pieces):
            rows.append(dict(document_id=doc_id, chunk_index=i, start_token=start,
                             end_token=end, tokens=len(enc.encode_ordinary(value)), content=value))
    counts = [r["tokens"] for r in rows]
    print(f"documents={len(docs)} chunks={len(rows)} tokens={sum(counts)} "
          f"min={min(counts)} max={max(counts)}")
    if not write:
        path = OUTPUT if limit is None else OUTPUT.with_name(f"sample-{limit}.jsonl")
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(path)
        return

    # 기존 벡터의 모델을 확인할 수 없어 빈 테이블에만 저장
    if conn.execute("SELECT EXISTS (SELECT 1 FROM chunks)").fetchone()[0]:
        raise RuntimeError("Existing chunks found. Use a fresh baseline DB.")
    client, deployment = azure_client()
    vectors = []
    with client:
        for pos in range(0, len(rows), 16):
            vectors.extend(embed(client, deployment, [r["content"] for r in rows[pos:pos+16]]))
    save(conn, docs, rows, vectors)
    print(f"Stored {len(rows)} chunks")


def azure_client():
    from openai import OpenAI
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
    key = os.getenv("AZURE_OPENAI_API_KEY")
    uri = urlsplit(endpoint)
    if (uri.scheme != "https" or not (uri.hostname or "").endswith(".openai.azure.com")
            or uri.path or uri.query or uri.fragment or uri.username or not deployment or not key):
        raise RuntimeError("Configure the three AZURE_OPENAI settings in .env")
    return OpenAI(base_url=endpoint + "/openai/v1/", api_key=key,
                  max_retries=3, timeout=60), deployment


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--embed", action="store_true", help="Send texts to Azure and write vectors")
    parser.add_argument("--limit", type=int, help="Preview first N documents")
    args = parser.parse_args()
    if args.limit is not None and (args.limit < 1 or args.embed):
        parser.error("--limit is for positive-size local previews only")
    load_dotenv(ROOT / ".env", interpolate=False)
    with psycopg.connect(host="127.0.0.1", port=os.getenv("POSTGRES_PORT", "5432"),
                         dbname=os.getenv("POSTGRES_DB", "daon"),
                         user=os.getenv("POSTGRES_USER", "daon"),
                         password=os.environ["POSTGRES_PASSWORD"], autocommit=True) as db:
        run(db, args.embed, args.limit)

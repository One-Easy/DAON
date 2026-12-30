"""질문과 가까운 복지서비스 3건의 원문과 출처 조회."""
import json
import os

import psycopg
from dotenv import load_dotenv

from chunk_documents import ROOT, azure_client, embed


def search(db, vector):
    # 서비스별로 가장 가까운 청크 하나만 선택
    return db.execute("""
        SELECT title, source_url, content FROM (
            SELECT DISTINCT ON (d.service_id) d.service_id, d.title, d.source_url,
                   c.content, c.embedding <=> %s::vector AS distance
            FROM chunks c JOIN documents d ON c.document_id = d.id
            WHERE d.source_type = 'welfare_service'
            ORDER BY d.service_id, distance, c.chunk_index
        ) hits ORDER BY distance, service_id LIMIT 3
    """, (json.dumps(vector),)).fetchall()


def main():
    load_dotenv(ROOT / ".env", interpolate=False)
    with psycopg.connect(host="127.0.0.1", port=os.getenv("POSTGRES_PORT", "5432"),
                         dbname=os.getenv("POSTGRES_DB", "daon"),
                         user=os.getenv("POSTGRES_USER", "daon"),
                         password=os.environ["POSTGRES_PASSWORD"],
                         options="-c default_transaction_read_only=on", autocommit=True) as db:
        if not db.execute("""SELECT EXISTS (SELECT FROM chunks c JOIN documents d
                            ON c.document_id=d.id WHERE d.source_type='welfare_service')""").fetchone()[0]:
            print("저장된 복지 벡터가 없어. 먼저 chunk_documents.py --embed 실행 필요.")
            return
        question = input("검색 질문 (개인정보 제외, Azure 전송, 빈칸은 취소) > ").strip()
        if not question:
            return
        client, deployment = azure_client()
        with client:
            vector = embed(client, deployment, [question])[0]
        for i, (title, url, content) in enumerate(search(db, vector), 1):
            print(f"\n{i}. {title}\n{url}\n{content}")


if __name__ == "__main__":
    main()

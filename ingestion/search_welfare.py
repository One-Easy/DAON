"""질문과 가까운 복지서비스 3건의 원문과 출처 조회."""
import argparse
import json
import os
import re

import psycopg
from dotenv import load_dotenv

from chunk_documents import ROOT, azure_client, embed
from welfare_display import render


def terms(text):
    return {w[i:i+2] for w in re.findall(r"[가-힣0-9]+", text) for i in range(len(w)-1)}


def home_care(question):
    text = re.sub(r"\s+", "", question)
    if re.search(r"시간제|시간단위|잠깐|맡기|맡길|입소", text):
        return False
    return bool(re.search(r"어린이집[을에은는도]*?(?:안(?:다니|보내|가)|(?:보내|이용하|다니|가)지않)|가정양육", text))


def ranking(db, vector, question=""):
    # 서비스별로 가장 가까운 청크 하나만 선택
    rows = db.execute("""
        SELECT title, source_url, content, source_id, distance FROM (
            SELECT DISTINCT ON (d.service_id) d.service_id, d.title, d.source_url, s.source_id,
                   c.content, c.embedding <=> %s::vector AS distance
            FROM chunks c JOIN documents d ON c.document_id = d.id
            JOIN services s ON s.id=d.service_id
            WHERE d.source_type = 'welfare_service'
            ORDER BY d.service_id, distance, c.chunk_index
        ) hits ORDER BY distance, service_id
    """, (json.dumps(vector),)).fetchall()

    if not question:
        return rows[:3]
    # 가정 돌봄 의도와 시설 이용 조건을 구분
    home = home_care(question)
    words = terms(question)
    if home:
        words -= terms("어린이집")
        words |= terms("가정양육 양육수당")

    def score(row):
        title, _, content, _, distance = row
        overlap = len(words & terms(title)) * 2 + len(words & terms(content))
        value = -distance + 0.012 * overlap
        if home:
            if re.search(r"가정양육|가정에서 양육", title + content):
                value += 0.18
            if re.search(r"어린이집|보육료", title):
                value -= 0.18
        return value

    return sorted(rows, key=score, reverse=True)[:3]


def search(db, vector, question=""):
    return [hit[:3] for hit in ranking(db, vector, question)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true", help="서비스 문서 전체 표시")
    args = parser.parse_args()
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
        # 검색 순위는 청크 기준, 화면에는 해당 서비스 문서 표시
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            for i, (title, url, _, sid, _) in enumerate(ranking(db, vector, question), 1):
                doc = db.execute("""SELECT content FROM documents WHERE source_id=%s
                    AND source_url=%s AND source_type='welfare_service'""", (sid, url)).fetchone()
                print(f"\n{i}. {title}\n{url}\n\n{render(doc[0], args.full)}")


if __name__ == "__main__":
    main()

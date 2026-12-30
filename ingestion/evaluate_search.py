"""동일한 질문 벡터로 검색 순위 비교."""
import argparse
import csv
import json
import os

import psycopg
from dotenv import load_dotenv

from chunk_documents import ROOT, azure_client, embed
from search_welfare import ranking

EXTRA = "어린이집에 보내지 않고 집에서 아이를 키우는데 지원금이 있을까?"


def run(create):
    load_dotenv(ROOT / ".env", interpolate=False)
    with (ROOT / "docs/search-questions.csv").open(encoding="utf-8-sig") as f:
        cases = list(csv.DictReader(f))
    questions = [r["질문"] for r in cases] + [EXTRA]
    path = ROOT / "data/processed/search-eval.json"
    deployment = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]
    if create:
        path.parent.mkdir(exist_ok=True, parents=True)
        client, deployment = azure_client()
        with client:
            vectors = embed(client, deployment, questions)
        path.write_text(json.dumps([deployment, questions, vectors]), encoding="utf-8")
    name, saved, vectors = json.loads(path.read_text(encoding="utf-8"))
    if name != deployment or saved != questions:
        raise ValueError("질문이나 배포 변경. --embed로 다시 생성")
    with psycopg.connect(host="127.0.0.1", port=os.getenv("POSTGRES_PORT", "5432"),
                         dbname=os.getenv("POSTGRES_DB", "daon"),
                         user=os.getenv("POSTGRES_USER", "daon"),
                         password=os.environ["POSTGRES_PASSWORD"],
                         options="-c default_transaction_read_only=on") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        report = []
        for i, (q, v) in enumerate(zip(questions, vectors, strict=True)):
            expected = cases[i]["기대서비스ID"] if i < len(cases) else ""
            row = [i+1, expected]
            for query in ("", q):
                hits = ranking(db, v, query)
                ids = [h[3] for h in hits]
                rank = ids.index(expected)+1 if expected in ids else "-"
                row.extend([rank, " ".join(ids)])
            print(row[0], row[2], row[4], "/".join(h[0] for h in hits))
            report.append(row)
        for col in (2, 4):
            ranks = [r[col] for r in report[:-1]]
            print("Top1", ranks.count(1), "Top3", len(ranks)-ranks.count("-"))
        with (ROOT / "docs/search-results.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["번호","기대ID","기존순위","기존상위3","개선순위","개선상위3"])
            writer.writerows(report)



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--embed", action="store_true", help="평가 질문을 Azure에 전송")
    run(parser.parse_args().embed)

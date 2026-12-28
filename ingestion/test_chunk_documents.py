import json
import os
import unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import Mock

from chunk_documents import DIM, OUTPUT, ROOT, embed, split_text
from dotenv import load_dotenv
import psycopg
import tiktoken


class ChunkTests(unittest.TestCase):
    enc = tiktoken.get_encoding("cl100k_base")

    def test_round_trip(self):
        for text in ["간단한 예시", "복지지원 🏡 청년 <|endoftext|> " * 200, " test" * 512]:
            ids = self.enc.encode_ordinary(text)
            last = 0
            for start, end, value in split_text(text, self.enc):
                self.assertLessEqual(start, last)
                self.assertGreater(end, last)
                self.assertLessEqual(last - start, 50)
                self.assertEqual(value.encode(), self.enc.decode_bytes(ids[start:end]))
                self.assertLessEqual(len(self.enc.encode_ordinary(value)), 512)
                last = end
            self.assertEqual(last, len(ids))

    def test_empty(self):
        with self.assertRaises(ValueError):
            list(split_text(" ", self.enc))

    def test_vector_validation(self):
        client = Mock()
        response = client.embeddings.create.return_value
        first = SimpleNamespace(index=0, embedding=[1.0] * DIM)
        second = SimpleNamespace(index=1, embedding=[2.0] * DIM)
        response.data = [second, first]
        self.assertEqual(embed(client, "test", ["a", "b"])[0], first.embedding)
        for bad in [[], [0.0] * DIM, [float("nan")] * DIM]:
            first.embedding = bad
            with self.assertRaises(ValueError):
                embed(client, "test", ["a", "b"])
        response.data = [second]
        with self.assertRaises(ValueError):
            embed(client, "test", ["a", "b"])


@unittest.skipUnless(os.getenv("DAON_CHECK_PREVIEW") == "1", "Requires local DB and full preview")
class PreviewTests(unittest.TestCase):
    def test_all_welfare_documents(self):
        load_dotenv(ROOT / ".env", interpolate=False)
        with psycopg.connect(host="127.0.0.1", port=os.getenv("POSTGRES_PORT", "5432"),
                             dbname=os.getenv("POSTGRES_DB", "daon"),
                             user=os.getenv("POSTGRES_USER", "daon"),
                             password=os.environ["POSTGRES_PASSWORD"]) as conn:
            docs = dict(conn.execute(
                "SELECT id, content FROM documents WHERE source_type = 'welfare_service'"
            ).fetchall())
        self.assertTrue(docs)
        groups = defaultdict(list)
        with OUTPUT.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                groups[row["document_id"]].append(row)
        self.assertEqual(set(docs), set(groups))
        enc = tiktoken.get_encoding("cl100k_base")
        for doc_id, source in docs.items():
            with self.subTest(document=doc_id):
                ids = enc.encode_ordinary(source)
                last = 0
                for i, row in enumerate(groups[doc_id]):
                    start, end = row["start_token"], row["end_token"]
                    self.assertEqual(row["chunk_index"], i)
                    # 겹침은 허용하되 원문 누락과 같은 구간 반복은 차단
                    self.assertTrue(0 <= start <= last < end <= len(ids))
                    self.assertLessEqual(last - start, 50)
                    self.assertEqual(enc.decode_bytes(ids[start:end]), row["content"].encode())
                    self.assertEqual(row["tokens"], len(enc.encode_ordinary(row["content"])))
                    self.assertTrue(0 < row["tokens"] <= 512)
                    last = end
                self.assertEqual(last, len(ids))


if __name__ == "__main__":
    unittest.main()

import csv
import unittest

from chunk_documents import ROOT
from welfare_display import LABELS, render


class DisplayTests(unittest.TestCase):
    def test_stages(self):
        doc = ("사업\n\nrprsCtadr\n129\r129\n\napplmetList\n신청기관연락처목록\n신청기관연락처목록\n주민센터"
               "\n\napplmetList\n신청기관연락처목록\n주민센터"
               "\n\napplmetList\n조사기관연락처목록\n구청"
               "\n\napplmetList\n조사기관연락처목록 \n시청")
        brief, full = render(doc), render(doc, True)
        for text in (brief, full):
            for value in ("【신청·문의】", "주민센터", "129"):
                self.assertEqual(text.count(value), 1)
            self.assertNotIn("연락처목록", text)
        self.assertNotIn("구청", brief)
        self.assertIn("구청", full)
        self.assertIn("시청", full)
        self.assertEqual(full.count("조사·심사"), 1)

    def test_line_breaks(self):
        doc = "사업\n\ntgtrDtlCn\n첫 줄\r둘째\r\n셋째 &harr; &#9312;"
        self.assertEqual(render(doc), "【지원 대상】\n첫 줄\n둘째\n셋째 ↔ ①")

    def test_all_labels(self):
        for field, label in LABELS.items():
            expected = "- 내용" if field == "applmetList" else "내용"
            self.assertEqual(render(f"제목\n\n{field}\n내용"), f"【{label}】\n{expected}")

    def test_full(self):
        doc = "제목\n\nalwServCn\n첫 문장입니다." + "가"*300 + "\n\nrprsCtadr\n1234"
        self.assertIn("이하 생략", render(doc))
        self.assertIn("1234", render(doc))
        self.assertIn("가"*300, render(doc, True))

    def test_questions(self):
        cases = []
        for name in ("search-questions.csv", "search-validation.csv"):
            with (ROOT / "docs/evaluation" / name).open(encoding="utf-8-sig") as f:
                cases.extend(csv.DictReader(f))
        self.assertEqual([int(r["번호"]) for r in cases], list(range(1,101)))
        self.assertEqual(len({r["질문"] for r in cases}), 100)
        self.assertEqual(sum(bool(r["기대서비스ID"]) for r in cases), 85)
        for r in cases:
            self.assertEqual(not r["기대서비스ID"], r.get("유형") in ("정보부족", "답없음"))

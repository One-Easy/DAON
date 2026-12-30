"""보관 XML, 저장 문서, 실제 청크의 일치 여부 검사."""
from collections import Counter, defaultdict
import csv
import os
from xml.etree import ElementTree as ET

from dotenv import load_dotenv
import psycopg
import tiktoken

from chunk_documents import ROOT, split_text
from welfare_display import clean, render


def rebuild(title, xml, source):
    detail = ET.fromstring(xml)
    if detail.tag != "wantedDtl":
        raise ValueError("상세 XML 구조 확인 필요")
    national = source == "national_welfare"
    fields = ("wlfareInfoOutlCn tgtrDtlCn slctCritCn alwServCn jurMnofNm rprsCtadr" if national
              else "servDgst sprtTrgtCn slctCritCn alwServCn aplyMtdCn")
    parts = [title]
    for field in fields.split():
        value = detail.findtext(field, "").strip()
        if value:
            parts.append(field + "\n" + value)
    if national:
        for method in detail.findall("applmetList"):
            parts.append("applmetList\n" + method.findtext("servSeDetailNm", "") +
                         "\n" + method.findtext("servSeDetailLink", ""))
    return "\n\n".join(parts)


def main():
    load_dotenv(ROOT / ".env", interpolate=False)
    enc = tiktoken.get_encoding("cl100k_base")
    files = defaultdict(list)
    for p in (ROOT / "data/raw").glob("*_welfare/**/detail-*.xml"):
        files[p.relative_to(ROOT / "data/raw").parts[0], p.stem[7:]].append(p)
    with psycopg.connect(host="127.0.0.1", port=os.getenv("POSTGRES_PORT", "5432"),
                         dbname=os.getenv("POSTGRES_DB", "daon"), user=os.getenv("POSTGRES_USER", "daon"),
                         password=os.environ["POSTGRES_PASSWORD"],
                         options="-c default_transaction_read_only=on") as db:
        rows = db.execute("""SELECT s.source_system,s.source_id,s.name,s.raw_xml,d.content,
            ARRAY(SELECT c.content FROM chunks c WHERE c.document_id=d.id ORDER BY c.chunk_index),
            ARRAY(SELECT c.chunk_index FROM chunks c WHERE c.document_id=d.id ORDER BY c.chunk_index)
            FROM services s LEFT JOIN documents d ON d.service_id=s.id AND d.source_type='welfare_service'
            ORDER BY s.source_id""").fetchall()
    stats = Counter()
    output = ROOT / "data/processed/document-audit.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["공급처","ID","청크수","단독CR","문자참조","확인사항"])
        for system, sid, name, raw, doc, chunks, indices in rows:
            flags = []
            doc = doc or ""
            paths = files[system, sid]
            if not paths:
                flags.append("원본파일없음")
            elif not any(p.read_bytes().decode("utf-8-sig").strip() == raw.strip() for p in paths):
                flags.append("파일차이")
            if rebuild(name, raw, system) != doc:
                flags.append("문서차이")
            if "\r" in render(doc, True):
                flags.append("출력오류")
            expected = [v for _, _, v in split_text(doc, enc)] if doc.strip() else []
            if not expected or expected != chunks or indices != list(range(len(expected))):
                flags.append("청크차이")
            cr = "\r" in doc.replace("\r\n", "")
            entity = clean(doc) != doc.replace("\r\n", "\n").replace("\r", "\n")
            stats.update(flags)
            stats.update(문서=1, 청크=len(chunks), 단독CR=cr, 문자참조=entity,
                         다중청크=len(chunks)>1, CR청크=sum("\r" in v for v in chunks))
            writer.writerow([system,sid,len(chunks),cr,entity," ".join(flags)])
    print(dict(stats))
    if not rows or any(stats[k] for k in ("문서차이","청크차이","파일차이","원본파일없음","출력오류")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

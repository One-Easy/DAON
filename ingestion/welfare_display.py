"""DB 원문은 유지하고 출력할 때만 서식 정리."""
import html
import re

LABELS = {
    "servDgst": "개요", "wlfareInfoOutlCn": "개요", "tgtrDtlCn": "지원 대상",
    "sprtTrgtCn": "지원 대상", "slctCritCn": "선정 기준", "alwServCn": "지원 내용",
    "aplyMtdCn": "신청 방법", "applmetList": "신청·문의", "jurMnofNm": "담당 기관",
    "rprsCtadr": "문의처",
}
FIELD = re.compile(r"\n\n(" + "|".join(LABELS) + r")\n")
STAGES = {
    "신청기관연락처목록": "신청", "조사기관연락처목록": "조사·심사",
    "결정기관연락처목록": "결정", "이의신청접수기관연락처목록": "이의신청",
    "지급기관연락처목록": "지급", "사후관리기관목록": "사후관리",
}


def clean(text):
    return html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")


def render(document, full=False):
    fields = FIELD.split(document)
    if len(fields) == 1:
        return clean(document)
    output = []
    methods = {}
    for key, raw in zip(fields[1::2], fields[2::2]):
        value = clean(raw).strip()
        if not value:
            continue
        if key == "applmetList":
            name, _, detail = value.partition("\n")
            name = name.strip()
            stage = STAGES.get(name, name)
            lines = [line.strip() for line in detail.splitlines() if line.strip()]
            while lines and lines[0] == name:
                lines.pop(0)
            # 같은 단계라도 담당 기관이 다르면 모두 유지
            methods.setdefault(stage, {})["\n".join(lines)] = None
            continue
        if key == "rprsCtadr":
            value = "\n".join(dict.fromkeys(s.strip() for s in value.splitlines() if s.strip()))
        if not full and len(value) > 240:
            # 문장이나 줄 경계까지만 표시하고 생략 여부 명시
            ends = [m.end() for m in re.finditer(r"다[.!?]|\n", value[:240])]
            value = value[:ends[-1] if ends else 240].rstrip() + " … [이하 생략]"
        output.append(f"【{LABELS[key]}】\n{value}")
    if methods:
        items = []
        for stage, details in methods.items():
            if not full and stage != "신청" and stage in STAGES.values():
                continue
            values = [v for v in details if v]
            if not values:
                items.append(f"- {stage}")
            elif len(values) == 1:
                items.append(f"- {stage} · {values[0]}")
            else:
                items.append(f"- {stage}\n" + "\n".join(f"  · {v}" for v in values))
        if not full and any(k in STAGES.values() and k != "신청" for k in methods):
            items.append("처리 절차는 --full로 확인")
        output.append("【신청·문의】\n" + "\n".join(items))
    return "\n\n".join(output)

"""복지서비스 조건 추출 결과와 저장된 상세 XML 대조."""
import csv
import html
import os
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]


def clean(value):
    return re.sub(r'\s+', ' ', html.unescape(value or '')).strip()


def audit(r):
    x = ET.fromstring(r['raw_xml'])
    target = 'tgtrDtlCn' if r['source_system'] == 'national_welfare' else 'sprtTrgtCn'
    fields = {key: clean(x.findtext(key)) for key in (target, 'slctCritCn')}
    text = ' '.join(fields.values()).strip()
    ages, incomes = r['age_conditions'], r['income_conditions']
    issues = {}
    if x.findtext('servId', '').strip() != r['source_id'] or clean(r['eligibility_text']) != clean(text):
        issues['원본 불일치'] = r['source_id']
    if not text:
        issues['지원 조건 원문 없음'] = ''
    for c in ages + incomes:
        field = fields.get(c['source_field'], '')
        expr = c['expression']
        if not expr or expr not in field or c['evidence'].strip() not in field or expr not in c['evidence']:
            issues['근거 불일치'] = expr
    for c in ages:
        expr = c['expression']
        nums = list(map(int, re.findall(r'\d+', expr)))
        units = re.findall('세|개월', expr)
        if nums != c['values'] or list(dict.fromkeys(units)) != c['units'] or not units:
            issues['나이 단위·수치 불일치'] = expr
        elif any(n > (120 if u == '세' else 1440) for n, u in zip(nums, units if len(units)>1 else units*len(nums))):
            issues['나이 범위 확인'] = expr
        if len(nums)==2 and len(set(units))==1 and nums[0]>nums[1]:
            issues['역순 범위'] = expr
        if len(set(units))>1:
            issues['혼합 단위'] = expr
    for c in incomes:
        p = c['median_income_pct']
        if c.get('ambiguous'):
            issues['소득 단위 검토'] = c['expression']
            continue
        fraction = re.search(r'(\d+)\s*분의\s*(\d+(?:\.\d+)?)', c['expression'])
        nums = re.findall(r'(\d+(?:\.\d+)?)\s*[%％]', c['expression'])
        expected = (100*float(fraction[2])/float(fraction[1]) if fraction and int(fraction[1])
                    else float(nums[0]) if nums else None)
        if p is None or expected is None or abs(expected-p)>1e-6 or not 0 < p <= 500:
            issues['소득 수치 확인'] = c['expression']
        if len(nums)>1 and (c.get('upper_pct') != float(nums[-1]) or float(nums[0])>float(nums[-1])):
            issues['소득 구간 확인'] = c['expression']
    for title, items in [('나이',ages),('소득',incomes)]:
        exprs = [re.sub(r'\s+', '', c['expression']) for c in items]
        repeats = [k for k,v in Counter(exprs).items() if v>1]
        if repeats:
            issues[title+' 표현 반복'] = ', '.join(repeats)
        if len(set(exprs))>1:
            issues[title+' 복수 조건'] = ', '.join(dict.fromkeys(exprs))[:140]
    # 반복 표현과 문맥 신호는 검토용이며 오류로 확정하지 않음
    patterns = {
        '세대 오인 의심': r'\d+\s*세대',
        '기간 오인 의심': r'\d+\s*개월\s*(?:이상|이내|간|전|이후|이전)?\s*(?:에\s*)?(?:신청|거주|근로|재직|근무|가입|경과|재원|월\s*평균)',
        '연령 표기 누락 의심': r'\d+\s*살|(?:19|20)\d\d년\s*(?:생|출생)',
        '소득 표기 누락 의심': r'중위\s*소득\s*(?:의\s*)?(?:\d+\s*분의\s*\d+|수준\s*의?\s*\d+\s*[%％]|\d+\s*％)',
        '소득 상한 누락 의심': r'중위\s*소득\s*(?:의\s*)?\d+\s*%\s*(?:초과|이상|[~∼～-])\s*\d+\s*%',
        '지역 기준 확인': r'재학|소재\s*사업장|근무지|주민등록|거주지',
    }
    for label,pat in patterns.items():
        if label.startswith('소득'):
            unmatched = [m for m in re.finditer(pat, text)
                         if not any(m[0] in item['expression'] for item in incomes)]
            if unmatched:
                issues[label] = unmatched[0][0]
            continue
        match = re.search(pat,text)
        if not match:
            continue
        if label in ('세대 오인 의심','기간 오인 의심') and not any(
                c['expression'] in match[0] for c in ages):
            continue
        if label=='지역 기준 확인' and r['source_system']!='local_welfare':
            continue
        issues[label] = text[max(0,match.start()-24):match.end()+35]
    province = x.findtext('ctpvNm','').strip()
    city = x.findtext('sggNm','').strip()
    scope = ('education_office' if '교육청' in city or '교육지원청' in city else
             'locality' if city else 'province' if province else 'unspecified')
    if (province,city,scope) != (r['province_name'] or '',r['locality_name'] or '',r['region_scope']):
        issues['지역 필드 불일치'] = province+' '+city
    if scope=='education_office':
        issues['교육청 관할 확인'] = city
    if r['min_age'] is not None and r['max_age'] is not None and r['min_age']>r['max_age']:
        issues['역순 범위'] = 'min_age > max_age'
    return [r['source_system'],r['source_id'],r['name'],province,city,scope,
            ' / '.join(a['expression'] for a in ages),' / '.join(b['expression'] for b in incomes),
            ' | '.join(issues) or '규칙상 특이점 없음', ' | '.join(issues.values()),
            text[:30000],r['source_url'],r['conditions_review_required']], issues


def main():
    load_dotenv(ROOT / '.env', interpolate=False)
    with psycopg.connect(host='127.0.0.1', port=os.getenv('POSTGRES_PORT','5432'),
                         user=os.getenv('POSTGRES_USER','daon'), dbname=os.getenv('POSTGRES_DB','daon'),
                         password=os.environ['POSTGRES_PASSWORD'], options='-c default_transaction_read_only=on',
                         row_factory=dict_row) as db:
        rows = db.execute('SELECT * FROM services ORDER BY source_system, source_id').fetchall()
    counts = Counter()
    out = ROOT / 'data/processed/conditions-audit.csv'
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.writer(f)
        writer.writerow('공급처 서비스ID 서비스명 시도 관할 지역구분 나이후보 소득후보 점검항목 근거요약 지원대상및선정기준 출처URL 검수필요'.split())
        for row in rows:
            values, issues = audit(row)
            counts.update(issues.keys())
            if any('의심' in k for k in issues):
                print(row['source_id'],row['name'][:16],[k for k in issues if '의심' in k])
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values])
    print(len(rows),counts)
    print('후보 수',sum(len(r['age_conditions']) for r in rows),sum(len(r['income_conditions']) for r in rows))


if __name__ == '__main__':
    main()

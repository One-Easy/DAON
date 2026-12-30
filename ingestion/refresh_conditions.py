"""저장된 XML로 조건 후보만 다시 계산. --apply 없이는 조회만 수행."""
import argparse
import json
import os
import subprocess
from collections import Counter
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from audit_conditions import audit, ROOT

EXTRACT = r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
. ./normalize_welfare.ps1
$rows = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd()) -DateKind String
foreach ($r in $rows) {
    $xml = [xml]$r.raw_xml
    $field = if ($r.source_system -eq 'national_welfare') {'tgtrDtlCn'} else {'sprtTrgtCn'}
    $result = Get-WelfareConditions $xml.wantedDtl $field
    ConvertTo-Json -InputObject $result -Compress -Depth 8
}
"""


def refresh(apply):
    load_dotenv(ROOT / '.env', interpolate=False)
    with psycopg.connect(host='127.0.0.1', port=os.getenv('POSTGRES_PORT','5432'),
                         user=os.getenv('POSTGRES_USER','daon'), dbname=os.getenv('POSTGRES_DB','daon'),
                         password=os.environ['POSTGRES_PASSWORD'], row_factory=dict_row) as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ' + ('' if apply else ' READ ONLY'))
        rows = db.execute("""SELECT * FROM services WHERE source_system IN
                             ('national_welfare','local_welfare') ORDER BY id""").fetchall()
        payload = [{k:r[k] for k in ('source_system','raw_xml')} for r in rows]
        result = subprocess.run(['pwsh','-NoProfile','-NonInteractive','-Command',EXTRACT],
                                cwd=Path(__file__).parent, input=json.dumps(payload,ensure_ascii=False),
                                encoding='utf-8',stdout=subprocess.PIPE,check=True)
        changes = []
        flags = Counter()
        for row,line in zip(rows,result.stdout.splitlines(),strict=True):
            new = json.loads(line)
            a,b = new['age'],new['income']
            _,issues = audit(dict(row,age_conditions=a,income_conditions=b))
            flags.update(issues.keys())
            if any('불일치' in tag or tag in ('소득 수치 확인','소득 구간 확인','역순 범위') for tag in issues):
                raise ValueError((row['source_id'],issues))
            if a != row['age_conditions'] or b != row['income_conditions']:
                changes.append((Jsonb(a),Jsonb(b),row['id']))
            if os.getenv('DAON_PREVIEW_DIFF') and (a!=row['age_conditions'] or
                    [x['expression'] for x in b]!=[x['expression'] for x in row['income_conditions']]):
                print(row['source_id'],[x['expression'] for x in a if '개월' in x['expression']],
                      [x['expression'] for x in b][:3])
        print(len(rows),'checked',len(changes),'changed',flags)
        if apply:
            with db.cursor() as cur:
                cur.executemany("""UPDATE services SET age_conditions=%s, income_conditions=%s,
                                   conditions_review_required=true WHERE id=%s""",changes)
                if cur.rowcount!=len(changes):
                    raise RuntimeError('Unexpected update count')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    refresh(parser.parse_args().apply)

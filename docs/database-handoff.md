# DAON 복지서비스 DB 공유 가이드

2026년 12월 28일 · PostgreSQL 16 + pgvector · 지원 → 현진

## 받는 사람

1. Docker Desktop을 실행하고 PowerShell 7에서 이 저장소를 엽니다. PR 병합 전에는 `git fetch origin`과 `git switch codex/db-handoff`로 작업 브랜치를 확인합니다. 다른 변경 사항이 있다면 먼저 보관합니다.
2. 지원에게 비공개로 받은 `DAON-400-20261228.zip`을 프로젝트 루트의 `backups` 폴더에 풉니다. `backups/daon_db.dump`와 `backups/daon_db.dump.sha256`이 바로 보여야 합니다. 신뢰하는 팀원에게 받은 백업만 복원합니다.
3. 프로젝트 루트에서 아래 한 줄을 실행합니다.

```powershell
./scripts/database.ps1 restore
```

스크립트는 SHA-256을 대조하고, .env가 없을 때만 로컬 비밀번호를 생성합니다. Docker Compose의 db 서비스를 시작한 뒤 **새 DB daon_team**에 복원합니다. 기존 daon 데이터는 유지합니다. 이미 daon_team이 있으면 중단합니다. 새 사본이 필요하면 `./scripts/database.ps1 restore -Database daon_team_v2`처럼 사용하지 않는 이름을 지정합니다.

### DBeaver에서 확인

PostgreSQL 새 연결에서 호스트는 `127.0.0.1`, 포트는 기본 `5432`, 데이터베이스는 `daon_team`입니다. 사용자와 비밀번호는 본인 PC의 .env 설정을 사용합니다. 기본 사용자는 daon입니다.

```sql
SELECT source_system, count(*) FROM services GROUP BY source_system;
SELECT count(*) FROM documents;
SELECT count(*) FROM chunks;
```

중앙부처 300건, 지자체 100건, 원문 400건, 벡터 0건이 정상입니다. DB에 서비스의 원본 XML 필드가 포함됩니다. 별도 XML 파일과 JSONL은 포함되지 않습니다.

### 복원본으로 청킹하기

[개발 가이드](DAON-progress.md)대로 가상환경과 의존성을 준비합니다. 아래 예시는 현재 PowerShell 프로세스에서만 복원 DB를 사용하고 실행 후 원래 설정을 돌려놓습니다.

```powershell
$previous = $env:POSTGRES_DB
try {
    $env:POSTGRES_DB = 'daon_team'
    .\.venv\Scripts\python.exe ingestion/chunk_documents.py
} finally {
    $env:POSTGRES_DB = $previous
}
```

동일한 코드와 DB에서 1,029개가 예상됩니다. 기본 실행은 Azure를 호출하지 않습니다. 별도 복원본에서 작업하므로 이후 변경은 팀원끼리 자동 동기화되지 않습니다.

## 보내는 사람

```powershell
./scripts/database.ps1 backup
```

Compose 컨테이너의 POSTGRES_DB를 대상으로 합니다. 기존 파일은 덮어쓰지 않습니다. 다음 백업은 `-File backups/daon_v2.dump`처럼 새 이름을 사용합니다. 덤프와 같은 이름의 .sha256을 한 쌍으로 전달합니다. 파일명이 다르면 복원할 때도 같은 -File 경로를 전달합니다.

백업에는 실제 데이터가 들어 있습니다. .env, DB 덤프, 원본과 가공 데이터는 Git에 올리지 않습니다. 공급처별 공유 조건을 확인하고 접근이 제한된 경로로 전달합니다. 체크섬은 전송 중 손상을 검출하며 발신자 확인을 대신하지 않습니다.

## 복원 검증 기록

새 DB에서 복원한 뒤 원본과 서비스 및 문서의 전체 행 내용, pgvector 버전, 인덱스 개수, 서비스·문서 시퀀스 값을 대조했습니다. 확인한 값이 모두 일치했습니다.

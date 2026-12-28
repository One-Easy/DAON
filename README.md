# DAON
AI-powered welfare information assistant using RAG and Agent-based architecture.

## 팀 개발 환경

- [복지서비스 400건 DB 백업 및 복원](docs/database-handoff.md)
- [수집·청킹 진행 기록과 실행 가이드](docs/DAON-progress.md)

백업 파일은 별도로 전달받아야 합니다. Docker Desktop을 켜고 프로젝트의 `backups` 폴더에 압축을 푼 뒤 PowerShell 7에서 실행합니다.

```powershell
./scripts/database.ps1 restore
```

기존 DB는 유지되며, 복원된 DB 이름은 `daon_team`입니다.

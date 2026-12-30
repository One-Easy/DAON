# DAON
AI-powered welfare information assistant using RAG and Agent-based architecture.

## 자주 쓰는 파일

| 작업 | 위치 |
| --- | --- |
| 검색 실행 | [ingestion/search_welfare.py](ingestion/search_welfare.py) |
| 화면 표시 | [ingestion/welfare_display.py](ingestion/welfare_display.py) |
| Azure 설정 | [첫 검색 가이드](docs/azure-first-search.md) |
| 평가 질문과 결과 | [docs/evaluation](docs/evaluation/) |
| 날짜별 개발 기록 | [docs/history](docs/history/) |
| 테스트 | [ingestion/tests](ingestion/tests/) |
| DB 스키마와 백업 도구 | [db/migrations](db/migrations/) · [scripts](scripts/) |

기본 검색은 신청처 중심으로 표시한다. 조사·결정·지급까지 보려면 명령 뒤에 --full을 붙인다. 입력한 질문은 Azure로 전송된다.

~~~powershell
.\.venv\Scripts\python.exe ingestion/search_welfare.py
~~~

테스트는 프로젝트 루트에서 실행한다.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s ingestion
./ingestion/tests/test_conditions.ps1
~~~

## 팀 개발 환경

- [복지서비스 400건 DB 백업 및 복원](docs/database-handoff.md)
- [수집·청킹 진행 기록과 실행 가이드](docs/DAON-progress.md)

백업 파일은 별도로 전달받아야 합니다. Docker Desktop을 켜고 프로젝트의 `backups` 폴더에 압축을 푼 뒤 PowerShell 7에서 실행합니다.

```powershell
./scripts/database.ps1 restore
```

기존 DB는 유지되며, 복원된 DB 이름은 `daon_team`입니다.

# DAON(다온) 개발 현황과 4일차 실행 가이드

2026년 12월 28일 · 지원 담당 범위 · 복지 데이터 수집, DB 구축, 청킹과 임베딩

**복지서비스 400건과 원문 400건을 확보하고 원문 전체를 청크 1,029개로 분할했다.** 실제 임베딩은 아직 생성하지 않았다. 검색에 사용할 PostgreSQL의 `public.chunks`는 0건이다.

## 1. 지금까지의 작업

| 시점 | 구현 및 검증 | 결과 |
| --- | --- | --- |
| 11월 30일 | Docker Compose, PostgreSQL 16, pgvector, 두 공급처 XML 수집 | 서비스·원문·청크 스키마 구성 |
| 12월 16일 | 조건 후보 추출, 서비스와 원문 적재, 재적재 점검 | 중앙부처 100건과 지자체 4건 연결 |
| 12월 23일 | 기존 ID 제외 후 196건 추가, DBeaver 검증 | 중앙부처 200건, 지자체 100건 |
| 12월 28일 | 중앙부처 100건 추가, 512토큰 청킹, Azure 연동 코드, 임시 DB 저장 시험 | 원문 400건 전체 검증, 실제 모델 연결 대기 |

[기존 수집 PR #1](https://github.com/One-Easy/DAON/pull/1) · [초기 환경과 수집](work-log-2026-11-30.md) · [3일차 적재 기록](work-log-2026-12-16-day3.md) · [팀 노션](https://app.notion.com/p/41568996172b80d0bd35f8ec0caafb2e)

## 2. 데이터 흐름과 품질

목록·상세 API → 성공 응답 XML 보관 → 조건·출처 정리 → `services`와 `documents` 저장 → 원문 분할 → 임베딩 → `chunks` 저장 → 검색과 출처 표시

- 공급처와 원본 ID를 조합해 중복을 방지한다. 12월 28일 검사에서 중복 ID, 원문 연결 오류, 출처 누락은 각각 0건이었다.
- 나이 표현 189건, 중위소득 표현 52건은 서로 겹칠 수 있다. 실제 대상과 예외를 검수할 때까지 자격 판정에 사용하지 않는다.
- 12월 23일 HTTP 429로 중단한 중앙부처 수집을 12월 28일 3페이지부터 재개했다. 기존 ID를 제외하고 상세 XML과 출처를 대조한 뒤 100건을 추가했다. 중앙부처 300건과 지자체 100건으로 확장 목표를 달성했다.
- 원문이 변경되면 적재기가 해당 청크를 삭제한다. 현재 4일차 실행기는 첫 기준 실험용이다. 이후 증분 재생성과 모델별 버전 관리는 별도로 구현해야 한다.

## 3. 4일차 검증 결과

| 지표 | 결과 |
| --- | --- |
| 복지서비스 원문 | 400건 |
| 청크 | 1,029개, 문서당 평균 2.57개 |
| 청크별 토큰 | 최소 51개, 최대 512개 |
| 중복 포함 전체 입력량 | cl100k_base 기준 428,491토큰 |
| 인접 청크 경계 629개 | 50토큰 겹침 484개, 49토큰 123개, 48토큰 22개 |
| 본문 보존 | 400건 전수 대조 통과 |

한글과 이모지가 중간에 잘리지 않도록 UTF-8 문자 경계에 맞춰 시작과 끝을 조정한다. 각 청크의 원문 토큰 구간은 시작 위치를 포함하고 끝 위치를 제외한다.

세션 전용 임시 테이블에 시험 벡터 1,029개를 저장해 차원과 저장 경로를 확인했다. 원문 변경 시 저장 거부도 확인했다. 임시 데이터는 연결 종료와 함께 사라졌다. 모델 응답 품질과 검색 성능은 아직 측정하지 않았다.

## 4. 로컬에서 재현하기

Python 3.13과 Docker Desktop을 사용했다. 프로젝트 루트에서 PowerShell로 실행한다. 새 PC에서는 `.env.example`을 참고해 `.env`를 구성하고 먼저 [수집 및 적재 절차](work-log-2026-12-16-day3.md)를 수행한다. 원본 XML과 로컬 DB, 분할 결과는 Git에 포함되지 않는다.

```powershell
docker compose up -d --wait db
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ingestion/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s ingestion
.\.venv\Scripts\python.exe ingestion/chunk_documents.py --limit 3
.\.venv\Scripts\python.exe ingestion/chunk_documents.py
$env:DAON_CHECK_PREVIEW="1"
.\.venv\Scripts\python.exe -m unittest discover -s ingestion
```

기본 실행은 모델을 호출하지 않고 `data/processed/day4-chunks.jsonl`을 생성한다. 첫 실행 시 토크나이저 데이터 다운로드가 필요할 수 있다. 각 줄에 문서 ID, 청크 순번, 원문 토큰 위치, 토큰 수, 본문이 들어 있다.

## 5. 실제 임베딩을 실행하기 전

팀에서 사용할 Azure OpenAI 리소스와 배포를 확인한다. 아래 세 값은 로컬 `.env`에서만 설정한다. 키는 노션이나 Git에 올리지 않는다.

| 설정 | 값 |
| --- | --- |
| AZURE_OPENAI_ENDPOINT | https://리소스명.openai.azure.com 형식의 주소 |
| AZURE_OPENAI_EMBEDDING_DEPLOYMENT | cl100k_base와 호환되고 기본 출력이 1,536차원인 임베딩 배포명 |
| AZURE_OPENAI_API_KEY | 해당 리소스의 키 |

아래 명령은 DB 원문을 다시 분할해 외부 모델에 전송하며 비용이 발생할 수 있다. 16개씩 전송하고 일시적 오류는 SDK에서 최대 3회 재시도한다. 모든 응답의 인덱스와 벡터를 검증한 뒤 한 트랜잭션으로 저장한다. 실패 시 재호출 비용이 발생할 수 있다. 기존 청크가 있으면 실행을 중단한다.

```powershell
.\.venv\Scripts\python.exe ingestion/chunk_documents.py --embed
```

DBeaver에서 아래 SQL로 확인한다. 동일한 400건으로 실행했다면 문서 400건, 청크 1,029개, 최소·최대 차원 1536이 예상된다.

```sql
SELECT count(DISTINCT c.document_id) AS documents,
       count(*) AS chunks, min(vector_dims(c.embedding)) AS min_dims,
       max(vector_dims(c.embedding)) AS max_dims
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE d.source_type = 'welfare_service';
```

## 6. 다음 협업 항목

- 검색 담당자와 같은 임베딩 배포를 사용하고 검색된 청크에서 문서 제목과 출처 URL을 추적한다.
- 질문 10개로 답변의 근거와 정보 부족 시 보류 여부를 점검한다.
- 2주차 실험 전에 `UNIQUE(document_id, chunk_index)` 제약을 고려해 실험별 분리 또는 모델·전략 버전 저장 방식을 정한다.

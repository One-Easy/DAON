# DAON 3일차 서비스 조건 정리와 문서 적재 기록

작성일은 2026년 12월 16일입니다. 기존 적재 스크립트에 나이·소득 조건 후보와 지역 구분, 출처 URL 저장을 추가했습니다. 중앙부처 데이터는 100건까지 확대했고, 지자체 4건을 합쳐 서비스 104건과 문서 104건을 DB에서 확인했습니다.

3일차의 적재 기능은 동작합니다. 나이·소득 후보의 자격조건 검수와 300건 목표까지의 추가 수집은 남아 있습니다. 중앙부처 API가 일일 요청 제한을 반환해 이번 수집을 중단했습니다.

## 이번에 진행한 흐름

```text
복지서비스 목록과 상세 XML
  → 원본 및 서비스 ID 검증
  → 나이와 중위소득 표현에서 조건 후보 추출
  → 지역 이름 정리와 교육청 구분
  → services에 기본 정보와 근거 저장
  → documents에 검색용 원문과 출처 URL 저장
  → 재적재와 누락 검증
```

적재 스크립트는 저장한 XML을 읽습니다. DB에 다시 넣는 과정에서는 API 키나 추가 API 호출이 필요하지 않습니다.

## 나이와 소득을 저장하는 방식

서비스 설명에는 서로 다른 사람과 조건이 함께 등장합니다. 예를 들어 아이돌봄서비스에는 아동의 나이, 미숙아 예외, 가구소득 구간 등이 같이 있습니다. 이를 하나의 최대 나이나 소득 상한으로 줄이면 실제 조건이 달라질 수 있습니다.

이번에는 지원대상과 선정기준 필드에서 표현을 추출하고, 숫자와 함께 주변 문장 및 원본 필드명을 저장했습니다. 지원금 설명의 본인부담금 90%를 중위소득 90%로 잘못 해석하지 않도록 중위소득 표현만 찾습니다.

| 컬럼 | 저장 내용 |
| --- | --- |
| `age_conditions` | 나이 표현, 숫자 목록, 세·개월 단위, 원본 필드명, 근거 문장 |
| `income_conditions` | 중위소득 표현, 비율 숫자, 원본 필드명, 근거 문장 |
| `conditions_review_required` | 사람의 조건 검토가 필요한지 표시. 현재 모두 `true` |
| `eligibility_text` | 지원대상과 선정기준의 원문 |

`만 19~34세`는 숫자 19와 34, 단위 세를 가진 후보로 저장합니다. `생후 3개월~12세 이하`는 서로 다른 단위가 섞여 있으므로 표현과 단위를 함께 보관합니다. 추출한 후보는 모두 `needs_review` 상태입니다.

후보가 빈 배열이면 현재 규칙으로 추출한 표현이 없다는 뜻입니다. 나이·소득 제한이 없다는 뜻으로 사용하면 안 됩니다. 이번 추출은 정규식 기반이므로 한글로 적은 숫자, 원 단위 소득액, 복잡한 예외 논리 등은 별도 검토가 필요합니다.

기존 `min_age`, `max_age`, `max_median_income_pct`는 이번 자동 추출로 채우지 않았습니다. 서비스 전체에 적용할 조건을 사람이 검수한 뒤 채울 수 있습니다. 현재 조건 후보만으로 수급 가능 여부를 판정하는 기능은 구현하지 않았습니다.

## 지역과 출처 URL 정리

지역 이름은 앞뒤 공백을 제거해 `province_name`, `locality_name`에 저장합니다. 응답의 교육청 이름을 일반 시군구로 단정하지 않도록 `region_scope`를 추가했습니다.

| `region_scope` 값 | 의미 |
| --- | --- |
| `province` | 시도 이름이 있고 하위 지역 이름은 없는 응답 |
| `locality` | 하위 지역 이름이 있는 응답 |
| `education_office` | 하위 지역 값에 교육청 또는 교육지원청이 들어 있는 응답 |
| `unspecified` | 응답에서 지역 이름을 확인할 수 없음 |

`WLF00006330`의 경기도교육청은 `education_office`로 저장됐습니다. 지역 이름을 행정구역 코드로 변환하는 기능은 이번에 추가하지 않았습니다. `region_scope`도 서비스의 실제 거주요건을 최종 판정하는 값이 아니라 API 지역 필드의 형태를 구분하는 값입니다.

목록 응답의 `servDtlLink`에서 출처 URL을 가져와 `services.source_url`과 `documents.source_url`에 저장합니다. 이번 104건의 서비스에 모두 URL이 채워졌습니다. 상세 XML만 있는 폴더를 적재할 때는 기존 URL이 있으면 유지합니다.

## 변경한 파일

작업 폴더는 `<프로젝트 루트>`입니다.

| 파일 | 변경 내용 |
| --- | --- |
| `ingestion/normalize_welfare.ps1` | 나이·중위소득 표현 및 근거 추출 |
| `ingestion/import_local_welfare.ps1` | 조건 후보, 지역 구분, 출처 URL을 적재하는 공통 로직 보완 |
| `ingestion/import_national_welfare.ps1` | 기존 중앙부처 실행 진입점으로 보완된 공통 로직 사용 |
| `db/migrations/003_service_conditions.sql` | 조건 후보와 검토 상태, 지역 구분 컬럼 추가 |
| `compose.yaml` | 새 DB 초기화 시 세 번째 마이그레이션 적용 |
| `ingestion/fetch_local_welfare.ps1` | 요청 재시도, 개별 오류 처리, HTTP 429 중단, 성공 원본 파일 구분 |

일시적인 HTTP 요청 실패는 최대 3회 시도합니다. HTTP 429는 즉시 중단합니다. 그 외 상세 조회 실패는 서비스 ID를 모아 실행 끝에 `failed-service-ids.json`으로 기록하고 실패를 알립니다. 중간에 요청 제한으로 중단되면 끝의 실패 목록 저장 단계까지 도달하지 않을 수 있으므로 콘솔 출력과 목록 XML도 확인해야 합니다.

응답은 우선 `response-` 접두어 파일에 받고, XML 형식과 성공 코드를 확인한 뒤 `detail-` 또는 `list-` 파일명으로 바꿉니다. 적재 스크립트가 읽는 `detail-*.xml`에는 성공 검증을 통과한 응답만 들어가게 했습니다.

## 다시 실행하는 방법

Docker Desktop을 실행한 상태에서 PowerShell에 입력합니다.

```powershell
# 프로젝트 루트에서 실행
docker compose up -d --wait
```

이번에 수집한 중앙부처 100건과 기존 지자체 4건을 다시 적재하려면 다음 명령을 사용합니다. 두 번째·세 번째 마이그레이션은 적재 시 자동 적용됩니다. 첫 번째 기본 테이블은 이미 준비된 DB를 사용합니다.

```powershell
.\ingestion\import_national_welfare.ps1 -InputDirectory ".\data\raw\national_welfare\fd0b02241465415fb881af012a3197ab"

.\ingestion\import_local_welfare.ps1 -InputDirectory ".\data\raw\local_welfare\0f45a807f4874ef8867a1c50fdd2a284"
```

적재 전에 파일만 검사하려면 각 명령 뒤에 `-ValidateOnly`를 붙입니다. 새 XML을 받았다면 `-InputDirectory`를 새 원본 폴더 경로로 바꿉니다.

DB 건수와 나이·소득 표현이 추출된 서비스 수를 확인하는 명령입니다.

```powershell
docker compose exec db psql -U daon -d daon -c "SELECT source_system, count(*) AS services, count(*) FILTER (WHERE jsonb_array_length(age_conditions)>0) AS with_age, count(*) FILTER (WHERE jsonb_array_length(income_conditions)>0) AS with_income FROM services GROUP BY source_system;"
```

개별 서비스에 저장된 근거를 확인하는 명령입니다.

```powershell
docker compose exec db psql -U daon -d daon -c "SELECT name, age_conditions, income_conditions, conditions_review_required FROM services WHERE source_system='national_welfare' AND source_id='WLF00000024';"
```

## 검증한 결과

| 확인 항목 | 결과 |
| --- | --- |
| 중앙부처 적재 | 서비스 100건과 문서 100건 |
| 지자체 적재 | 서비스 4건과 문서 4건 |
| 같은 중앙부처 XML 재적재 | 100건 유지 |
| 서비스 이름 또는 원본 XML 누락 | 0건 |
| 문서와 서비스 연결 오류 | 0건 |
| 서비스 출처 URL | 104건 모두 저장 |
| 나이 표현이 추출된 서비스 | 중앙부처 40건, 지자체 2건 |
| 중위소득 표현이 추출된 서비스 | 중앙부처 13건, 지자체 1건 |
| 조건 추출 예제 검사 | 나이 범위, 세·개월 혼합, 중위소득 비율, 지원금 비율 제외 확인 |

나이·소득 집계는 표현을 찾은 서비스 수입니다. 해당 서비스를 받을 수 있는 사람 수나 조건 검수가 끝난 서비스 수를 뜻하지 않습니다. 후보는 모두 검토가 필요한 상태입니다.

## 남은 3일차 작업과 다음 단계

중앙부처 API 상세 조회에서 HTTP 429와 `LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR`, 오류 코드 22를 확인했습니다. 일일 서비스 요청 제한으로 인해 이번에 성공적으로 확보한 중앙부처 100건까지만 적재했습니다.

요청 가능량이 회복되거나 활용계정 허용량을 조정한 뒤, `-StartPage 2 -Pages 2 -PageSize 100`으로 추가 수집을 시도할 수 있습니다. 페이지 결과는 API 갱신으로 변할 수 있으므로 서비스 ID 중복 방지와 건수 확인을 다시 진행해야 합니다. 1주차 전체 목표인 복지서비스 300건 이상은 아직 미달입니다.

나이·소득·거주요건은 원문과 후보를 비교해 서비스별 적용 대상과 예외를 검수해야 합니다. 이 단계까지 끝나야 정형 조건으로 자격 여부를 판정할 수 있습니다. 법령 데이터 적재는 팀원 B파트의 별도 작업입니다.

4일차의 512토큰 청킹과 50토큰 겹침, 임베딩 배치 호출·재시도, 실제 `chunks` 적재는 다음 작업입니다. `chunks` 테이블과 HNSW 인덱스는 기존에 생성한 상태입니다.

## Azure 설정과 첫 질문

지원 PC에는 문서 400건의 벡터 1,029개가 저장돼 있다. 같은 환경에서는 4단계부터 실행한다. 새 환경에서는 먼저 DB와 Azure 배포 상태를 확인한다.

### 1. Azure 배포 준비

팀에 기존 배포가 있는지 먼저 확인한다. 없다면 [Azure Portal](https://portal.azure.com/)에서 구독과 비용을 확인하고 Azure OpenAI 리소스를 만든다. [Microsoft Foundry](https://ai.azure.com/)에서 해당 리소스를 선택해 지원 지역에서 `text-embedding-3-small`을 배포한다. 기본 출력 1,536차원을 사용한다. 배포 이름 예시는 `daon-embedding`이다.

[리소스 생성 안내](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/create-resource) · [임베딩 안내](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/embeddings)

### 2. 로컬 연결

Azure 리소스의 키 및 엔드포인트 메뉴에서 주소와 키를 확인한다. 프로젝트 루트의 기존 `.env`에서 DB 설정을 유지하고 아래 세 값을 실제 값으로 채운다. 주소 뒤에 경로를 붙이지 않는다. 키는 GitHub, ChatGPT, 노션에 복사하지 않는다.

```dotenv
AZURE_OPENAI_ENDPOINT=https://YOUR-RESOURCE.openai.azure.com
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=daon-embedding
AZURE_OPENAI_API_KEY=
```

### 3. 문서 벡터 저장

Docker Desktop을 켜고 DAON 폴더에서 PowerShell을 연다. 첫 두 줄은 DB 실행과 로컬 미리보기다.

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe ingestion/chunk_documents.py
```

400건과 1,029개를 확인한 뒤 아래 명령을 한 번 실행한다. 문서 약 42.8만 토큰을 Azure로 전송하며 비용이 발생할 수 있다. 기존 청크가 있으면 삭제하지 말고 배포와 저장 상태를 먼저 확인한다.

```powershell
.\.venv\Scripts\python.exe ingestion/chunk_documents.py --embed
```

### 4. 첫 질문

`Stored 1029 chunks`가 나오면 같은 배포를 유지하고 다음 명령을 실행한다. 질문도 Azure로 전송되므로 개인정보는 빼고 입력한다. 질문마다 호출 비용이 발생할 수 있다.

```powershell
.\.venv\Scripts\python.exe ingestion/search_welfare.py
```

“철원군에서 아기가 첫돌을 맞으면 주는 축하금이 있나요?”를 입력한다. 상위 3개 서비스 중 ‘출산장려금 지급’이 있는지, 원문에 첫돌축하금과 주소 요건이 나오는지 확인한다. 다른 질문은 명령을 다시 실행한다. 이 도구는 원문과 출처를 보여준다. 자연어 답변 생성과 자격 판정은 별도 작업이다.

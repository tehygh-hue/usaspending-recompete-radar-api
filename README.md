# USAspending Federal Contract Recompete Radar API

**Track 3 — 해외 마이크로 B2B·개발자용 유료 API (RapidAPI / API.market / Zyla) 5호 실물.**

미국 연방정부 공식 무인증 **USAspending.gov API v2** 의 계약 검색(`spending_by_award`, 계약 유형 A/B/C/D)을 읽어,
**만료 임박(기본 30~180일 이내) · 재입찰 창(Recompete Window)이 열리는 대형 연방 계약**을 탐지·스코어링하는
GovCon / B2B 영업 리드 API. 계약마다 **`recompete_score`(0~100)**, **만료까지 남은 일수**, **현 계약자(incumbent)**,
**발주기관·NAICS·PSC·금액**, **즉시 행동 권고(`ENGAGE_NOW` / `TRACK` / `PIPELINE`)** 를 한 번에 돌려준다.

> Informational federal procurement intelligence from the public USAspending.gov API v2. Independent tool, not affiliated
> with or endorsed by the U.S. Department of the Treasury or USAspending.gov.

## 라이브 서비스 · 배포 상태 (2026-12-25)

| 항목 | 값 |
| --- | --- |
| Base URL | https://usaspending-recompete-radar-api.onrender.com |
| 헬스 체크 | https://usaspending-recompete-radar-api.onrender.com/health — HTTP 200 `{"status":"ok", ...}` (2026-12-25 실측) |
| 문서 / OpenAPI | https://usaspending-recompete-radar-api.onrender.com/docs · https://usaspending-recompete-radar-api.onrender.com/openapi.json (저장소 `docs/openapi.json`이 정본 · 2026-12-25 갱신, 다음 Render 배포 후 라이브 `/openapi.json`에 반영) |
| API.market | https://api.market/store/workflowrefugee/usaspending-recompete-radar — **In Review** (2026-12-24 재제출 · 승인 전에는 404) |
| MCP 엔드포인트 | https://prod.api.market/api/mcp/workflowrefugee/usaspending-recompete-radar (API.market 승인 후 활성) |
| 카탈로그(허브) | https://tehygh-hue.github.io/b2b-api-mcp-hub/#usaspending-recompete-radar |

### 빠른 실행 (라이브)

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/recompetes" \
  -H "Content-Type: application/json" \
  -d '{"limit": 10}'
```

위 Render URL로 직접 호출하면 인증 헤더 없이 동작한다(2026-12-25 실측). API.market 게이트웨이 경유 시에는 API.market 대시보드가 알려준 인증 헤더를 붙인다.

### 요금제 (API.market, 2026-12-24 기준)

| 플랜 | 가격 | 호출 한도 | 초과 처리 | 대상 |
| --- | --- | --- | --- | --- |
| **Free trial** | $0 | 50 calls / 7일 | HARD — 초과 호출 없음 | 평가용, 엔드포인트 5개 전부 |
| **Pro** | $19 / mo | 1,000 calls / mo | HARD | Capture teams / SDR pipelines (iterating filters over the shared window slice is cheap) |
| **Ultra** | $49 / mo | 5,000 calls / mo | HARD | Agencies of record, bid-intelligence products, agents |

RapidAPI 리스팅 초안(`RAPIDAPI_LISTING.md`)의 사다리는 별도다: Free 20/mo · Pro $19/mo 1,000 · Ultra $49/mo 5,000 (아직 미제출).

## 엔드포인트

| Method | Path | operationId (MCP 툴명) | 설명 |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | 헬스 체크 |
| GET | `/`, `/openapi.json`, `/docs` | `service_index` / — | 서비스 인덱스 / OpenAPI 3.1 스키마 / Swagger UI |
| POST | `/v1/recompetes` | `recompete_radar` | 만료 창 안의 재입찰 리드 순위(점수·만료일·금액 정렬, 기관/NAICS/최소금액 필터) |
| POST | `/v1/agency-pipeline` | `agency_recompete_pipeline` | 발주기관(toptier) 또는 하위기관(subtier)별 만료 계약 금액 파이프라인 |
| POST | `/v1/incumbent-exposure` | `incumbent_recompete_exposure` | 만료 창에 걸린 계약 금액 기준 현 계약자(incumbent) 노출 순위 |

### 공통 요청 파라미터

| 필드 | 기본값 | 내용 |
| --- | --- | --- |
| `window_start_days` | 30 | 만료 창 시작(오늘 UTC 기준 +N일) |
| `window_end_days` | 180 | 만료 창 끝(오늘 UTC 기준 +N일, `> window_start_days`) |
| `min_award_amount` | 30,000,000 | USAspending `award_amounts.lower_bound` 필터(USD). 필터 우주가 50,000건 상한 아래에 있어야 함 |
| `awarding_agency` | (없음) | USAspending toptier 기관명(`Department of Defense`)·약어(`DOD`)·슬러그(대소문자 무시) |
| `naics_codes` | (없음) | NAICS 코드 2~6자리, 최대 10개 |

`/v1/recompetes` 전용: `limit`(기본 25, 1~100), `sort_by`(`recompete_score` / `days_until_expiration` / `award_amount`),
`include_breakdown`(기본 true).
`/v1/agency-pipeline` 전용: `group_by`(`toptier` / `subtier`), `limit`(기본 15), `include_top_contracts`(기본 true).
`/v1/incumbent-exposure` 전용: `limit`(기본 15), `min_exposure_amount`, `recipient_contains`, `include_top_contracts`.

### `POST /v1/recompetes` 응답 핵심 필드

| 필드 | 내용 |
| --- | --- |
| `window` | `as_of`(오늘 UTC), `start_date`, `end_date`, 사용한 필터(`used_*`) |
| `summary` | `contracts_in_window`, `total_expiring_value`, `median_award_amount`, `incumbents`, `agencies`, `by_priority`, `avg_recompete_score`, `max_recompete_score`, `returned`, `sort_by` |
| `recompetes[]` | `rank`, `award_id`, `generated_internal_id`, `incumbent`, `awarding_agency`, `awarding_sub_agency`, `agency_slug`, `contract_award_type`, `naics{code,description}`, `psc{code,description}`, `description`, `award_amount`, `start_date`, `end_date`, `term_days`, `days_until_expiration`, `recompete_score`, `priority`, `score_breakdown`, `recommended_action{code,priority,timeframe_days,summary,steps[]}`, `links.usaspending` |
| `scan` | `universe_total`, `universe_cap`(50,000), `universe_max_page`, `first_window_page`, `pages_probed`, `pages_fetched`, `pages_in_window`, `contracts_in_window`, `truncated`, `retrieved_at`, `slice_cache_hit`, `slice_cache_ttl_seconds` |
| `scoring_model` | 스코어 공식 상수(아래와 동일) |
| `data_source` | USAspending 엔드포인트·수집 필드·auth none |
| `disclaimer` | 고지 문구 |

### `POST /v1/agency-pipeline` 응답

`group_by`에 따라 `pipeline[]`(금액 내림차순): `rank`, `agency_name`, `agency_slug`(toptier만), `expiring_contracts`,
`total_expiring_value`, `share_of_window_value`, `avg_recompete_score`, `max_recompete_score`, `by_priority`,
`top_contracts[]`(최대 3). `summary`: `groups_in_window`, `returned`, `contracts_in_window`, `total_expiring_value`, `top_group`.

### `POST /v1/incumbent-exposure` 응답

`incumbents[]`(노출 금액 내림차순): `rank`, `incumbent`, `expiring_contracts`, `exposure_value`, `share_of_window_value`,
`exposure_band`(`CRITICAL` ≥ $1B · `HIGH` ≥ $250M · `MEDIUM` ≥ $50M · `LOW`), `avg_recompete_score`, `max_recompete_score`,
`by_priority`, `top_agencies[]`(최대 3), `top_contracts[]`(최대 3). `summary`: `incumbents_in_window`, `returned`,
`contracts_in_window`, `total_exposure_value`, `top_incumbent`.

## `recompete_score` 산출 로직 (v1.0, 결정적·감사 가능)

```
recompete_score = value_points + timing_points + term_points + award_type_points   (0–100)

value_points       0–40   40 * clamp(log10(award_amount / 1,000,000) / 3, 0, 1)
                          ($1M→0 · $30M→19.7 · $100M→26.7 · $1B→40 · $1B 초과는 40 상한)
timing_points      0–30   days<=30: 10 · 30~60: 10→30 선형 · 60~120: 30 (재입찰 골든존) ·
                          120~180: 30→12 선형 · 180~365: 12→5 선형 · 365~730: 5→0 선형
term_points        0–15   15 * clamp(term_days / 1826, 0, 1)     (1년→3.0 · 3년→9.0 · 5년 이상→15)
award_type_points  0–15   DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · 기타 7

priority:  ENGAGE_NOW >= 80   ·   TRACK 65–79.9   ·   PIPELINE < 65
exposure_band (incumbent-exposure): CRITICAL >= $1B · HIGH >= $250M · MEDIUM >= $50M · LOW < $50M
```

- `term_days = End Date − Start Date` (USAspending "Start Date"는 현재 기간 시작일, "End Date"는 현재 기간 종료일).
- `days_until_expiration = End Date − 오늘(UTC)`.
- 종료일·시작일이 없거나 기간이 음수면 해당 컴포넌트는 0점.
- 모든 응답에 `score_breakdown`(컴포넌트·입력·공식)이 함께 오므로 클라이언트가 가중치를 바꿔 재계산할 수 있다.
- `recommended_action.code`는 `priority`와 같고 `priority`(`P1`/`P2`/`P3`), `timeframe_days`(14/30/90), `summary`, `steps[]`를 돌려준다.

## 윈도우 스캔 방식 (정직 고지)

USAspending 어워드 검색은 **기간종료일(End Date) 필터를 지원하지 않고 정렬만 가능**한다. 그래서 레이더는:

1. `spending_by_award_count`로 필터 우주 크기를 잰다 — 계약(A/B/C/D), `award_amount >= min_award_amount`(기본 $30M → 약 42,600건).
   USAspending 페이지 기반 페이지네이션 상한은 **50,000건**(page × limit)이라, 필터 우주가 이를 넘으면 **HTTP 422**로 거절하고
   `min_award_amount`를 올리거나 `awarding_agency`/`naics_codes`로 좁히라고 안내한다.
2. `End Date` 오름차순으로 정렬된 페이지를 **5갈래 병렬 프로빙**으로 이분 탐색해, 만료 창 시작에 닿는 첫 페이지를 찾는다.
3. 거기서부터 페이지를 병렬로 가져와 창 끝을 넘으면 멈추고, `End Date`가 `[오늘+window_start_days, 오늘+window_end_days]` 안에 드는 계약만 남긴다
   (`generated_internal_id` 기준 중복 제거).
4. 만료 창 슬라이스는 인프로세스 캐시(`SLICE_CACHE_TTL_SECONDS`, 기본 1시간)에 담아 세 엔드포인트가 공유한다.
   그래서 새 윈도의 첫 호출은 USAspending 스캔 때문에 느리고(수십 초), 같은 윈도의 반복 호출은 즉시 끝난다(`scan.slice_cache_hit: true`).
   페이지 안전 상한(`MAX_WINDOW_PAGES`, 기본 60)에 걸리면 `scan.truncated: true`.

**알려진 한계**

- 커버리지는 `min_award_amount` 필터 우주(기본 **$30M 이상 계약**, 약 42,600건) 안의 계약이다. 더 작은 계약까지 보려면 기관·NAICS 필터로 우주를 50,000건 아래로 좁혀 `min_award_amount`를 낮춰야 한다.
  (예: `awarding_agency: "Department of Defense"` + `naics_codes: ["541512"]` + `min_award_amount: 30M` → 우주 642건.)
- USAspending은 `End Date`가 null인 계약, 2100년 같은 비정상 종료일이 섞여 있다. 창 밖 값은 자동으로 걸러진다.
- USAspending 엣지(Akamai)는 짧은 시간의 동시 요청 폭주에 **HTTP 403**을 간헐적으로 돌려준다. 클라이언트는 403을 받으면 전체 스로틀을
  잠시 멈추고 지수 백오프로 재시도한다(`max_retries=3`).
- `Award Amount`는 USAspending 검색 결과의 "Award Amount" 값을 그대로 쓴다. 계약 금액은 개정될 수 있고, 동일 Award ID가 서로 다른 계약(다른 IDV 하위 주문)에 반복 등장할 수 있어 `generated_internal_id`를 키로 쓴다.
- 상태 저장 없음(무상태). 업스트림 응답 인프로세스 TTL 캐시만 사용.
- 투자·입찰 판단의 참고 정보이며, 모든 리드는 USAspending.gov·SAM.gov에서 직접 확인해야 한다.

## 로컬 실행

```bash
cd monetization_2500/rapidapi-05-usaspending-recompete
pip install -r requirements-dev.txt
python3 -m pytest -q                 # 74건 (모의 72 + 라이브 2)
python3 -m pytest -q -m "not live"   # 오프라인 (USAspending 목킹)
uvicorn app.main:app --reload --port 8000
# http://127.0.0.1:8000/docs
curl -s -X POST http://127.0.0.1:8000/v1/recompetes \
  -H 'Content-Type: application/json' -d '{"limit": 10}'
python3 scripts/build_docs.py        # docs/openapi.json + docs/SAMPLE_OUTPUT.md 재생성
```

## 배포 (무료)

### Render

저장소 루트에 `render.yaml` 포함 (service name `usaspending-recompete-radar-api`).
Render → New → Blueprint → 이 저장소 선택:

- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health: `/health`
- 무료 플랜: 15분 유휴 후 슬립, 첫 요청 ~30–60초 콜드스타트(+ 첫 스캔 시간).

### Docker

```bash
docker build -t usaspending-recompete-radar-api .
docker run -p 8000:8000 -e PORT=8000 usaspending-recompete-radar-api
```

### 환경변수

| 변수 | 설명 |
| --- | --- |
| `RAPIDAPI_PROXY_SECRET` | (선택) 설정하면 POST 엔드포인트에 `X-RapidAPI-Proxy-Secret` 헤더 필수. 미설정 시 검사 비활성. `/health`·`/`는 항상 공개. |
| `SLICE_CACHE_TTL_SECONDS` | (선택) 만료 창 슬라이스 캐시 TTL(초), 기본 3600. 0이면 비활성. |
| `PAGE_CACHE_TTL_SECONDS` | (선택) USAspending 페이지 응답 캐시 TTL(초), 기본 3600. |
| `COUNT_CACHE_TTL_SECONDS` | (선택) 필터 우주 카운트 캐시 TTL(초), 기본 3600. |
| `AGENCY_CACHE_TTL_SECONDS` | (선택) toptier 기관 목록 캐시 TTL(초), 기본 86400. |
| `UPSTREAM_CONCURRENCY` | (선택) 스캔 1회당 동시 업스트림 요청 수, 기본 4. |
| `PROBE_WIDTH` | (선택) 이분 탐색 프로빙 폭, 기본 5. |
| `MAX_WINDOW_PAGES` | (선택) 스캔 1회당 최대 페이지 수(100건/페이지), 기본 60. 초과 시 `scan.truncated: true`. |

## 마켓플레이스 등록

- **API.market** (**In Review**, 2026-12-24 재제출): `API_MARKET_LISTING.md` + `docs/openapi.json` (operationId 고정 → MCP 툴 자동 생성, 20% 수수료·당일 정산)
- **RapidAPI** (제출 전 초안): `RAPIDAPI_LISTING.md` + `docs/openapi.json` 업로드 (Free 20/mo · Pro $19/mo 1,000 · Ultra $49/mo 5,000)
- **Zyla**: 같은 `docs/openapi.json` 사용

## 구조

```
app/main.py        FastAPI 앱, 요청 모델 연결, 엔드포인트, 선택적 프록시 시크릿 가드
app/schemas.py     Pydantic v2 요청 모델 (예시·검증 포함)
app/sources.py     USAspending API v2 클라이언트 (count / search page / toptier agencies) + TTL 캐시 + 403 스로틀 재시도
app/radar.py       윈도우 슬라이스 스캔: 우주 카운트 → 병렬 프로빙 이분 탐색 → 창 페이지 수집 → 중복 제거 → 슬라이스 캐시
app/scoring.py     recompete_score 컴포넌트·우선순위·행동 권고·기관 파이프라인·incumbent 노출·기관명 해석
tests/test_api.py  pytest 74건 (단위 + 모의 통합 72 + 라이브 스모크 2)
tests/fixtures/    라이브 USAspending 응답에서 캡처한 원본 계약 샘플(9건)과 toptier 기관 목록
docs/openapi.json  정적 OpenAPI 3.1 스키마 (3곳 마켓 공용)
docs/SAMPLE_OUTPUT.md  실제 라이브 요청/응답 JSON + pytest 결과
scripts/build_docs.py  docs 재생성 스크립트
render.yaml / Dockerfile / requirements.txt / pytest.ini
```

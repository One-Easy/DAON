BEGIN;
ALTER TABLE services ADD COLUMN IF NOT EXISTS age_conditions jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE services ADD COLUMN IF NOT EXISTS income_conditions jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE services ADD COLUMN IF NOT EXISTS region_scope text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS conditions_review_required boolean NOT NULL DEFAULT true;
COMMENT ON COLUMN services.age_conditions IS '나이 조건 후보와 단위, 출처 필드, 근거 문구. 문맥 검토 필요';
COMMENT ON COLUMN services.income_conditions IS '중위소득 비율 후보와 근거 문구. 대상별 적용 기준 확인 필요';
COMMENT ON COLUMN services.conditions_review_required IS '자격 조건 검수 전까지 true. 수치가 NULL이어도 제한이 있을 수 있음';
COMMIT;

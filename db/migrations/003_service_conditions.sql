BEGIN;
ALTER TABLE services ADD COLUMN IF NOT EXISTS age_conditions jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE services ADD COLUMN IF NOT EXISTS income_conditions jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE services ADD COLUMN IF NOT EXISTS region_scope text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS conditions_review_required boolean NOT NULL DEFAULT true;
COMMENT ON COLUMN services.age_conditions IS 'Extracted age mentions with units, source fields and evidence. Candidates require contextual review.';
COMMENT ON COLUMN services.income_conditions IS 'Extracted median-income percentage mentions with evidence. These are not a single universal eligibility cutoff.';
COMMENT ON COLUMN services.conditions_review_required IS 'True until a person reviews the complete eligibility logic. NULL numeric bounds do not imply unrestricted eligibility.';
COMMIT;

BEGIN;

ALTER TABLE services ADD COLUMN IF NOT EXISTS province_name text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS locality_name text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS raw_xml text;

COMMENT ON COLUMN services.locality_name IS
    '원본 sggNm 값. 시군구명 또는 교육청명';

COMMIT;

BEGIN;

ALTER TABLE services ADD COLUMN IF NOT EXISTS province_name text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS locality_name text;
ALTER TABLE services ADD COLUMN IF NOT EXISTS raw_xml text;

COMMENT ON COLUMN services.locality_name IS
    'Original sggNm value. May describe an education office rather than a district.';

COMMIT;

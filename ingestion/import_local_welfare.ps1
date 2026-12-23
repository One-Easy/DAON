param(
    [ValidateSet('local', 'national')][string]$Provider = 'local',
    [Parameter(Mandatory)][string]$InputDirectory,
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'normalize_welfare.ps1')
$sourceSystem = 'local_welfare'
$contentFields = @('servDgst', 'sprtTrgtCn', 'slctCritCn', 'alwServCn', 'aplyMtdCn')
$targetField = 'sprtTrgtCn'
if ($Provider -eq 'national') {
    $sourceSystem = 'national_welfare'
    $contentFields = @('wlfareInfoOutlCn', 'tgtrDtlCn', 'slctCritCn', 'alwServCn', 'jurMnofNm', 'rprsCtadr')
    $targetField = 'tgtrDtlCn'
}
$files = @(Get-ChildItem -LiteralPath $InputDirectory -Filter 'detail-*.xml' -File | Sort-Object Name)
if ($files.Count -eq 0) { throw 'No detail XML files found in InputDirectory.' }
$seenIds = [System.Collections.Generic.HashSet[string]]::new()
$sourceLinks = @{}
foreach ($listFile in Get-ChildItem -LiteralPath $InputDirectory -Filter 'list-*.xml' -File) {
    [xml]$listXml = Get-Content -Raw -Encoding UTF8 -LiteralPath $listFile.FullName
    foreach ($service in $listXml.SelectNodes('//servList')) {
        $sourceLink = ([string]$service.servDtlLink).Trim()
        if ($sourceLink -match '^https?://') { $sourceLinks[[string]$service.servId] = $sourceLink }
    }
}
$records = foreach ($file in $files) {
    $rawXml = Get-Content -Raw -Encoding UTF8 -LiteralPath $file.FullName
    [xml]$xml = $rawXml
    $detail = $xml.wantedDtl
    if (-not $detail -or [string]$detail.resultCode -notin @('0', '00')) {
        throw "Unsuccessful or unexpected detail response: $($file.Name)"
    }
    $serviceId = ([string]$detail.servId).Trim()
    $name = ([string]$detail.servNm).Trim()
    if (-not $serviceId -or -not $name) { throw "Missing ID or name: $($file.Name)" }
    if (-not $seenIds.Add($serviceId)) { throw "Duplicate service ID in input: $serviceId" }
    $conditions = Get-WelfareConditions -Detail $detail -TargetField $targetField
    $province = ([string]$detail.ctpvNm).Trim()
    $locality = ([string]$detail.sggNm).Trim()
    $regionScope = 'unspecified'
    if ($province) { $regionScope = 'province' }
    if ($locality) { $regionScope = 'locality' }
    if ($locality -match '교육청|교육지원청') { $regionScope = 'education_office' }
    $contentParts = @($name)
    foreach ($field in $contentFields) {
        $value = ([string]$detail.$field).Trim()
        if ($value) { $contentParts += "$field`n$value" }
    }
    if ($Provider -eq 'national') {
        foreach ($method in $detail.SelectNodes('applmetList')) {
            $contentParts += "applmetList`n$([string]$method.servSeDetailNm)`n$([string]$method.servSeDetailLink)"
        }
    }
    [pscustomobject]@{
        source_id = $serviceId
        name = $name
        eligibility_text = (@([string]$detail.$targetField, [string]$detail.slctCritCn) -join "`n").Trim()
        province_name = $province
        locality_name = $locality
        source_url = $sourceLinks[$serviceId]
        region_scope = $regionScope
        age_conditions = @($conditions.age)
        income_conditions = @($conditions.income)
        raw_xml = $rawXml
        content = $contentParts -join "`n`n"
    }
}
if ($ValidateOnly) {
    Write-Host "Validated $($files.Count) detail files."
    return
}

# Base64 transports source text without interpolating it into SQL literals.
$json = ConvertTo-Json -InputObject @($records) -Depth 8 -Compress
$payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
$migration = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $projectDirectory 'db/migrations/002_service_source_fields.sql')
$conditionsMigration = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $projectDirectory 'db/migrations/003_service_conditions.sql')
$sql = @"
$migration
$conditionsMigration
BEGIN;
CREATE TEMP TABLE import_records ON COMMIT DROP AS
SELECT * FROM jsonb_to_recordset(
    convert_from(decode('$payload', 'base64'), 'UTF8')::jsonb
) AS record(source_id text, name text, eligibility_text text,
    province_name text, locality_name text, raw_xml text, content text,
    source_url text, region_scope text, age_conditions jsonb, income_conditions jsonb);

INSERT INTO services (source_system, source_id, name, eligibility_text,
    province_name, locality_name, raw_xml, source_url, region_scope, age_conditions, income_conditions)
SELECT '$sourceSystem', source_id, name, NULLIF(eligibility_text, ''),
    NULLIF(province_name, ''), NULLIF(locality_name, ''), raw_xml,
    source_url, region_scope, age_conditions, income_conditions
FROM import_records
ON CONFLICT (source_system, source_id) DO UPDATE SET
    name = EXCLUDED.name, eligibility_text = EXCLUDED.eligibility_text,
    province_name = EXCLUDED.province_name, locality_name = EXCLUDED.locality_name,
    raw_xml = EXCLUDED.raw_xml,
    source_url = COALESCE(EXCLUDED.source_url, services.source_url),
    region_scope = EXCLUDED.region_scope,
    age_conditions = EXCLUDED.age_conditions, income_conditions = EXCLUDED.income_conditions,
    conditions_review_required = CASE WHEN services.eligibility_text IS DISTINCT FROM EXCLUDED.eligibility_text
        THEN true ELSE services.conditions_review_required END;

-- Lock documents before invalidating embeddings for changed source text.
SELECT d.id FROM documents d JOIN import_records r ON r.source_id = d.source_id
WHERE d.source_system = '$sourceSystem' FOR UPDATE OF d;

DELETE FROM chunks c USING documents d, import_records r
WHERE c.document_id = d.id AND d.source_system = '$sourceSystem'
    AND d.source_id = r.source_id AND d.content IS DISTINCT FROM r.content;

INSERT INTO documents (service_id, source_system, source_id, source_type, title, content, source_url)
SELECT s.id, '$sourceSystem', r.source_id, 'welfare_service', r.name, r.content, s.source_url
FROM import_records r JOIN services s ON s.source_id = r.source_id
    AND s.source_system = '$sourceSystem'
ON CONFLICT (source_system, source_id) DO UPDATE SET
    service_id = EXCLUDED.service_id, title = EXCLUDED.title, content = EXCLUDED.content,
    source_url = COALESCE(EXCLUDED.source_url, documents.source_url);
COMMIT;
"@
Push-Location $projectDirectory
try {
    $sql | docker compose exec -T db sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'
    if ($LASTEXITCODE -ne 0) { throw 'Database import failed. Check Docker Desktop and the database schema.' }
} finally {
    Pop-Location
}
Write-Host "Imported $($files.Count) services and documents."

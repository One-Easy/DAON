$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../normalize_welfare.ps1')

function Get-TestConditions([string]$Text) {
    $xml = [xml]'<wantedDtl><tgtrDtlCn /></wantedDtl>'
    $xml.wantedDtl.tgtrDtlCn = $Text
    Get-WelfareConditions $xml.wantedDtl 'tgtrDtlCn'
}

$cases = @(
    @{ text='1세대 1자녀, 만 19세 이상'; expected='만 19세 이상' }
    @{ text='영농종사경력이 만 6개월 이상'; expected='' }
    @{ text='임신기간 4개월(16주), 3개월 이상 근로'; expected='' }
    @{ text='3개월이상 거주, 6개월 이상 주민등록'; expected='' }
    @{ text='12개월 이내에 신청, 자녀 생후 18개월'; expected='생후 18개월' }
    @{ text='0~23개월 아동 최대 24개월간 지급'; expected='0~23개월' }
    @{ text='생후 3개월~12세 이하'; expected='생후 3개월~12세 이하' }
    @{ text='36개월 이하 영유아'; expected='36개월 이하' }
)
foreach ($case in $cases) {
    $result = Get-TestConditions $case.text
    if (($result.age.expression -join ',') -ne $case.expected) { throw $case.text }
}

foreach ($pair in @(
    @{text='중위소득 2분의 1 이하'; pct=50}
    @{text='중위소득의 100분의 40 이상'; pct=40}
    @{text='기준 중위소득 수준의 120% 미만'; pct=120}
    @{text='중위소득 72.5％ 이하'; pct=72.5}
)) {
    $items = (Get-TestConditions $pair.text).income
    if ($items.Count -ne 1 -or $items[0].median_income_pct -ne $pair.pct) { throw $pair.text }
}
$range = (Get-TestConditions '중위소득 50% 초과 100% 이하').income[0]
if ($range.median_income_pct -ne 50 -or $range.comparison -ne '초과' -or
    $range.upper_pct -ne 100 -or $range.upper_comparison -ne '이하') { throw '소득 구간 오류' }
$unclear = (Get-TestConditions '중위소득의 100분의 50% 이하').income[0]
if (!$unclear.ambiguous -or $null -ne $unclear.median_income_pct) { throw '혼합 표기 오류' }
if ((Get-TestConditions '지원금 50% 지급').income.Count) { throw '지원율 오인' }
Write-Output '15 cases passed'

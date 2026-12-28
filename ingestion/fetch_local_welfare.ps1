param(
    [ValidateSet('local', 'national')][string]$Provider = 'local',
    [ValidateRange(1, 100000)][int]$StartPage = 1,
    [ValidateRange(1, 1000)][int]$Pages = 1,
    [ValidateRange(1, 100)][int]$PageSize = 10,
    [string]$KeyFile,
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$apiKey = $env:LOCAL_WELFARE_SERVICE_KEY
$baseUrl = 'https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations'
$listOperation = 'LcgvWelfarelist'
$detailOperation = 'LcgvWelfaredetailed'
$sourceName = 'local_welfare'
if ($Provider -eq 'national') {
    $apiKey = $env:NATIONAL_WELFARE_SERVICE_KEY
    $baseUrl = 'https://apis.data.go.kr/B554287/NationalWelfareInformationsV001'
    $listOperation = 'NationalWelfarelistV001'
    $detailOperation = 'NationalWelfaredetailedV001'
    $sourceName = 'national_welfare'
}
if ($KeyFile) {
    $note = Get-Content -Raw -Encoding UTF8 -LiteralPath $KeyFile
    $keyMatch = [regex]::Match($note, '일반 인증키\s*\r?\n\s*(\S+)')
    if (-not $keyMatch.Success) { throw 'The key file must contain a key on the line after 일반 인증키.' }
    $apiKey = $keyMatch.Groups[1].Value
}
if (-not $apiKey) { throw 'Set the provider service key environment variable or provide -KeyFile.' }
# 이미 인코딩된 인증키의 이중 인코딩 방지
$encodedKey = [uri]::EscapeDataString([uri]::UnescapeDataString($apiKey.Trim()))
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $PSScriptRoot "../data/raw/$sourceName" }
$runDirectory = Join-Path $OutputDirectory ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runDirectory -Force | Out-Null

function Save-ApiResponse {
    param([string]$Operation, [string]$Query, [string]$FileName)
    $targetPath = Join-Path $runDirectory "response-$FileName"
    $requestUrl = "$baseUrl/$Operation" + "?serviceKey=$encodedKey&$Query"
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            Invoke-WebRequest -Uri $requestUrl -OutFile $targetPath -TimeoutSec 60 -ErrorAction Stop
            break
        } catch {
            # 요청 한도 초과 시 남은 상세 조회도 중단
            if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 429) {
                throw 'API rate/quota limit reached (HTTP 429). Stop and check the portal request allowance.'
            }
            if ($attempt -eq 3) {
                throw "Request failed for $Operation after 3 attempts. Check network access, API approval and the saved key."
            }
            Start-Sleep -Seconds ($attempt * 2)
        }
    }
    try {
        [xml]$responseXml = Get-Content -Raw -Encoding UTF8 -LiteralPath $targetPath
    } catch {
        throw "The response in $FileName is not XML. Inspect the saved file."
    }
    $code = $responseXml.SelectSingleNode('//resultCode')
    if (-not $code -or $code.InnerText -notin @('0', '00')) {
        throw "API returned an unsuccessful response in $FileName. Inspect the saved file."
    }
    # 오류 응답이 적재되지 않도록 검증 후에만 파일명에서 response- 제거
    Move-Item -LiteralPath $targetPath -Destination (Join-Path $runDirectory $FileName)
    return ,$responseXml
}

$seenIds = [System.Collections.Generic.HashSet[string]]::new()
$savedDetails = 0
$failedIds = @()
for ($page = $StartPage; $page -lt ($StartPage + $Pages); $page++) {
    $listQuery = "pageNo=$page&numOfRows=$PageSize"
    if ($Provider -eq 'national') { $listQuery += '&callTp=L&srchKeyCode=001' }
    $list = Save-ApiResponse $listOperation $listQuery "list-$page.xml"
    $ids = $list.SelectNodes('//servId')
    if ($ids.Count -eq 0) { break }
    foreach ($id in $ids) {
        $serviceId = $id.InnerText.Trim()
        if (-not $seenIds.Add($serviceId)) { continue }
        if ($serviceId -notmatch '^[A-Za-z0-9_-]+$') { throw 'Unexpected service ID in list response.' }
        Start-Sleep -Milliseconds 500
        $detailQuery = "servId=$serviceId"
        if ($Provider -eq 'national') { $detailQuery += '&callTp=D' }
        try {
            $null = Save-ApiResponse $detailOperation $detailQuery "detail-$serviceId.xml"
        } catch {
            if ($_.Exception.Message -like 'API rate/quota limit reached*') { throw }
            $failedIds += $serviceId
            Write-Warning "Detail $serviceId failed after retries. Continuing with the next service."
            continue
        }
        $savedDetails++
        Write-Host "Saved detail $serviceId"
    }
    Write-Host "Saved list page $page"
    $total = $list.SelectSingleNode('//totalCount')
    if ($total -and ($page * $PageSize) -ge [int]$total.InnerText) { break }
}
Write-Host "Finished. Details saved: $savedDetails. Output: $runDirectory"
if ($failedIds.Count -gt 0) {
    ConvertTo-Json -InputObject $failedIds | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $runDirectory 'failed-service-ids.json')
    throw "$($failedIds.Count) details failed. See failed-service-ids.json in the output directory."
}

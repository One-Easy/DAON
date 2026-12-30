function Test-WelfareAgeMonth {
    param([string]$Text, [System.Text.RegularExpressions.Match]$Hit)

    # 생후 월령과 세·개월 혼합 범위는 연령 표현으로 유지
    if ($Hit.Value -match '생후|세') { return $true }
    $left = $Text.Substring(0, $Hit.Index)
    $right = $Text.Substring($Hit.Index + $Hit.Length)
    # 월령과 무관한 기간은 앞뒤 단서로 구분
    $periodBefore = @(
        '발급일로부터|출생일로부터|출산일|분만 후|접수일로부터|신청 전|발급'
        '누적 이용기간\s*:\s*(?:신규 및)?|경력이|임신기간|훈련기간|단위기간'
        '최근|직전|÷|매|이후|\d+년'
    ) -join '|'
    if ($left -match "(?:$periodBefore)\s*$") { return $false }
    $periodAfter = @(
        '상\s*거주|(?:관내\s*)?주민등록|거주|주소|전부터|이전부터|의 전입'
        '근로|복무|취업|성실 상환|요양|고용|치료|운영|장기\s*(?:휴학|실업)|사업자등록'
        '이 경과|간 지급|을 수혜|\(회\)|부터 요양|이고 계획된 훈련|의 휴업'
        '이내(?:에)?\s*(?:재원|신청|발행|시작|통원|대출)|간\s*월|~\s*\d+년'
        '\(\d+일\)\s*이상\s*거주|\(\d+주\).{0,12}태아'
    ) -join '|'
    if ($right -match "^\s*(?:$periodAfter)") { return $false }
    if ($left -match '해당자\s*/\s*$' -and $right -match '^\s*\(.+암\)') { return $false }
    return $true
}

function Get-WelfareConditions {
    param([System.Xml.XmlElement]$Detail, [string]$TargetField)

    $ageConditions = @()
    $incomeConditions = @()
    # 지원금 비율을 소득 기준으로 오인하지 않도록 자격 항목만 검사
    foreach ($field in @($TargetField, 'slctCritCn')) {
        $text = [System.Net.WebUtility]::HtmlDecode([string]$Detail.$field)
        $text = $text -replace '\s+', ' '
        $agePattern = '(?<!\d)(?:만\s*|생후\s*)?\d{1,3}\s*(?:(?:세|개월)(?:\s*(?:이상|초과|이하|미만))?\s*[~～∼\-]\s*(?:만\s*)?\d{1,3}\s*(?:세|개월)|[~～∼\-]\s*(?:만\s*)?\d{1,3}\s*(?:세|개월)|(?:세|개월))(?:\s*(?:이상|초과|이하|미만))?'
        # 연령이 누구에게 적용되는지 검수할 수 있도록 주변 문구도 보관
        foreach ($match in [regex]::Matches($text, $agePattern)) {
            # '1세대'의 '1세'와 신청·거주 기간 제외
            if ($match.Value.EndsWith('세') -and $text.Substring($match.Index + $match.Length).StartsWith('대')) { continue }
            if ($match.Value.Contains('개월') -and !(Test-WelfareAgeMonth $text $match)) { continue }
            $start = [Math]::Max(0, $match.Index - 80)
            $length = [Math]::Min($text.Length - $start, $match.Length + 160)
            $ageConditions += [pscustomobject]@{
                expression = $match.Value
                values = @([regex]::Matches($match.Value, '\d+') | ForEach-Object { [int]$_.Value })
                units = @([regex]::Matches($match.Value, '세|개월') | ForEach-Object Value | Select-Object -Unique)
                source_field = $field
                evidence = $text.Substring($start, $length)
                review_status = 'needs_review'
            }
        }
        $incomePattern = '(?:기준\s*)?중위\s*소득\s*(?:수준\s*)?(?:의\s*)?(?:(?<den>\d+)\s*분의\s*(?<num>\d+(?:\.\d+)?)(?<mixed>\s*[%％])?|(?<percentage>\d{1,3}(?:\.\d+)?)\s*[%％])(?:\s*(?<op>이상|초과|이하|미만|이내))?(?:\s*(?<sep>[~～∼-]|(?<=이상)|(?<=초과))\s*(?<upper>\d{1,3}(?:\.\d+)?)\s*[%％](?:\s*(?<upperOp>이하|미만|이내))?)?'
        foreach ($match in [regex]::Matches($text, $incomePattern)) {
            $g = $match.Groups
            $pct = $null
            $upper = $null
            $ambiguous = $g['mixed'].Success
            # '100분의 50%'처럼 단위가 겹치면 원문만 보관
            if ($g['den'].Success) {
                $den = [decimal]$g['den'].Value
                if ($den -eq 0) { $ambiguous = $true }
                if (!$ambiguous) { $pct = 100 * [decimal]$g['num'].Value / $den }
            } else {
                $pct = [decimal]$g['percentage'].Value
            }
            if ($g['upper'].Success) { $upper = [decimal]$g['upper'].Value }
            $start = [Math]::Max(0, $match.Index - 80)
            $length = [Math]::Min($text.Length - $start, $match.Length + 160)
            $incomeConditions += [pscustomobject]@{
                expression = $match.Value
                median_income_pct = $pct
                comparison = $g['op'].Value
                upper_pct = $upper
                upper_comparison = $g['upperOp'].Value
                ambiguous = $ambiguous
                source_field = $field
                evidence = $text.Substring($start, $length)
                review_status = 'needs_review'
            }
        }
    }
    return [pscustomobject]@{ age = $ageConditions; income = $incomeConditions }
}

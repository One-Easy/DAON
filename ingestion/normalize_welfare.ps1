function Get-WelfareConditions {
    param([System.Xml.XmlElement]$Detail, [string]$TargetField)

    $ageConditions = @()
    $incomeConditions = @()
    # Read eligibility fields only. Payment descriptions may contain unrelated percentages.
    foreach ($field in @($TargetField, 'slctCritCn')) {
        $text = [System.Net.WebUtility]::HtmlDecode([string]$Detail.$field)
        $text = $text -replace '\s+', ' '
        $agePattern = '(?<!\d)(?:만\s*|생후\s*)?\d{1,3}\s*(?:(?:세|개월)(?:\s*(?:이상|초과|이하|미만))?\s*[~～∼\-]\s*(?:만\s*)?\d{1,3}\s*(?:세|개월)|[~～∼\-]\s*(?:만\s*)?\d{1,3}\s*(?:세|개월)|(?:세|개월))(?:\s*(?:이상|초과|이하|미만))?'
        foreach ($match in [regex]::Matches($text, $agePattern)) {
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
        $incomePattern = '(?:기준\s*)?중위\s*소득\s*(?:의\s*)?(?<percentage>\d{1,3}(?:\.\d+)?)\s*%(?:\s*(?:이상|초과|이하|미만))?'
        foreach ($match in [regex]::Matches($text, $incomePattern)) {
            $start = [Math]::Max(0, $match.Index - 80)
            $length = [Math]::Min($text.Length - $start, $match.Length + 160)
            $incomeConditions += [pscustomobject]@{
                expression = $match.Value
                median_income_pct = [decimal]::Parse($match.Groups['percentage'].Value, [cultureinfo]::InvariantCulture)
                source_field = $field
                evidence = $text.Substring($start, $length)
                review_status = 'needs_review'
            }
        }
    }
    return [pscustomobject]@{ age = $ageConditions; income = $incomeConditions }
}

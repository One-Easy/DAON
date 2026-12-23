param(
    [ValidateRange(1, 100000)][int]$StartPage = 1,
    [ValidateRange(1, 1000)][int]$Pages = 1,
    [ValidateRange(1, 100)][int]$PageSize = 10,
    [string]$KeyFile,
    [string]$OutputDirectory
)

& (Join-Path $PSScriptRoot 'fetch_local_welfare.ps1') -Provider national @PSBoundParameters

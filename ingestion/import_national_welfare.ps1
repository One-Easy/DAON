param(
    [Parameter(Mandatory)][string]$InputDirectory,
    [switch]$ValidateOnly
)

& (Join-Path $PSScriptRoot 'import_local_welfare.ps1') -Provider national @PSBoundParameters

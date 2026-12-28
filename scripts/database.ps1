[CmdletBinding()]
param(
    [Parameter(Mandatory, Position=0)]
    [ValidateSet('backup','restore')][string]$Action,
    [string]$File = 'backups/daon_db.dump',
    [ValidatePattern('^[a-z][a-z0-9_]{0,50}$')][string]$Database = 'daon_team'
)
$ErrorActionPreference = 'Stop'

function Invoke-DaonCompose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit $LASTEXITCODE)." }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
$tmp = '/tmp/daon-' + [guid]::NewGuid().ToString('N') + '.dump'
$cleanup = $false
try {
    $path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($File)
    $sum = "$path.sha256"
    if ($Action -eq 'backup') {
        if ((Test-Path -LiteralPath $path) -or (Test-Path -LiteralPath $sum)) {
            throw 'Backup already exists. Choose a new -File path.'
        }
        if (!(Test-Path .env)) { throw 'Configure the source .env first.' }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
    } else {
        $expected = (Get-Content -Raw -LiteralPath $sum).Trim()
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash -ne $expected) {
            throw 'Checksum mismatch. Request the matching dump and checksum.'
        }
        if (!(Test-Path .env)) {
            $password = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
            $envText = (Get-Content -Raw .env.example).Replace('change-this-local-password', $password)
            New-Item -Path .env -ItemType File -Value $envText | Out-Null
            Write-Host 'Created local .env. Keep it private.'
        }
    }

    Invoke-DaonCompose up -d --wait --no-recreate db
    $cleanup = $true
    if ($Action -eq 'backup') {
        Invoke-DaonCompose exec -T db sh -ec 'umask 077; pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl --no-comments --no-security-labels -f "$1"' sh $tmp
        Invoke-DaonCompose exec -T db pg_restore --list $tmp | Out-Null
        Invoke-DaonCompose cp "db:$tmp" $path
        (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash | Set-Content -Encoding ascii -LiteralPath $sum
        Write-Host "Saved $path and $sum"
    } else {
        # createdb fails if the target exists. Never drop or truncate an existing DB.
        Invoke-DaonCompose cp $path "db:$tmp"
        Invoke-DaonCompose exec -T db pg_restore --list $tmp | Out-Null
        Invoke-DaonCompose exec -T db sh -ec 'createdb -U "$POSTGRES_USER" -T template0 "$1"' sh $Database
        Invoke-DaonCompose exec -T db sh -ec 'pg_restore -U "$POSTGRES_USER" -d "$1" --no-owner --no-acl --exit-on-error --single-transaction "$2"' sh $Database $tmp
        Invoke-DaonCompose exec -T db sh -ec 'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -c "$2"' sh $Database 'SELECT current_database(), (SELECT count(*) FROM services) AS services, (SELECT count(*) FROM documents) AS documents, (SELECT count(*) FROM chunks) AS chunks;'
    }
} finally {
    if ($cleanup) {
        & docker compose exec -T db unlink $tmp 2>$null
    }
    Pop-Location
}

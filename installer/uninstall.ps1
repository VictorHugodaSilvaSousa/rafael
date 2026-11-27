<#
.SYNOPSIS
    Remove o Rafael. Por padrão os seus DADOS são mantidos.

.DESCRIPTION
    powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-RemoveData] [-Yes]

    - Remove a pasta do programa somente se ela contém o marcador rafael-install.json
      (proteção contra apagar a pasta errada).
    - Remove os atalhos e a entrada no PATH criados pelo instalador.
    - Os dados (%LOCALAPPDATA%\Rafael: banco, sessões, auditoria) só são apagados com
      -RemoveData, e mesmo assim após confirmação digitada (a menos que -Yes).
#>
[CmdletBinding()]
param(
    [string]$InstallDir = '',
    [switch]$RemoveData,
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA 'Rafael'),
    [switch]$Yes
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not $InstallDir) {
    $InstallDir = if (Test-Path (Join-Path $PSScriptRoot 'rafael-install.json')) { $PSScriptRoot }
                  else { Join-Path $env:LOCALAPPDATA 'Programs\Rafael' }
}
$marker = Join-Path $InstallDir 'rafael-install.json'
if (-not (Test-Path $marker)) {
    Write-Host "Nenhuma instalação do Rafael encontrada em $InstallDir (marcador ausente). Nada foi removido." -ForegroundColor Yellow
    exit 1
}
$manifest = Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json

if (-not $Yes) {
    $answer = Read-Host "Remover o programa Rafael de $InstallDir ? (s/N)"
    if ($answer -notmatch '^(s|sim|y|yes)$') { Write-Host 'Cancelado.'; exit 0 }
}

foreach ($shortcut in @($manifest.shortcuts)) {
    if ($shortcut -and (Test-Path -LiteralPath $shortcut)) { Remove-Item -LiteralPath $shortcut -Force }
}
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Rafael'
if ((Test-Path $menu) -and @(Get-ChildItem -LiteralPath $menu -Force).Count -eq 0) {
    Remove-Item -LiteralPath $menu -Force
}

if ($manifest.path_added) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if ($userPath) {
        $kept = $userPath.Split(';') | Where-Object { $_ -and $_ -ne $InstallDir }
        [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), 'User')
    }
}

# O próprio script pode estar dentro da pasta: o Windows permite apagar o .ps1 em execução.
Remove-Item -LiteralPath $InstallDir -Recurse -Force
Write-Host "Programa removido de $InstallDir." -ForegroundColor Green

if ($RemoveData) {
    if (-not (Test-Path -LiteralPath (Join-Path $DataDir 'rafael.db'))) {
        Write-Host "Nenhum dado do Rafael em $DataDir." -ForegroundColor Yellow
        exit 0
    }
    $confirmed = $Yes
    if (-not $Yes) {
        Write-Host "ATENÇÃO: isto apaga PERMANENTEMENTE notas, lembretes, sessões e auditoria em $DataDir" -ForegroundColor Red
        $confirmed = (Read-Host 'Digite APAGAR para confirmar') -ceq 'APAGAR'
    }
    if ($confirmed) {
        Remove-Item -LiteralPath $DataDir -Recurse -Force
        Write-Host 'Dados removidos.' -ForegroundColor Green
    } else {
        Write-Host "Dados mantidos em $DataDir."
    }
} else {
    Write-Host "Seus dados foram mantidos em $DataDir (use -RemoveData para apagá-los)."
}

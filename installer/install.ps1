<#
.SYNOPSIS
    Instala o Rafael para o usuário atual (sem privilégios de administrador).

.DESCRIPTION
    Rode a partir da pasta extraída do pacote (rafael-<versão>.zip):

        powershell -ExecutionPolicy Bypass -File .\install.ps1

    O que este script faz:
      1. confere o SHA256 de cada arquivo do pacote (SHA256SUMS);
      2. encontra um Python 3.11+ já instalado (não baixa Python);
      3. cria um ambiente isolado em <InstallDir>\venv;
      4. instala as dependências SOMENTE com hashes conferidos (pip --require-hashes);
      5. instala o wheel do Rafael (já conferido no passo 1), sem dependências extras;
      6. cria o lançador rafael.cmd e, se pedido, atalhos no Menu Iniciar;
      7. roda "rafael init", que mostra o segredo de login UMA vez.

    O que este script NÃO faz: não usa Invoke-Expression, não baixa scripts, não altera o
    PATH (a menos que -AddToPath seja passado) e não toca nos seus dados, que ficam em
    %LOCALAPPDATA%\Rafael, separados do programa.

.PARAMETER InstallDir
    Pasta do programa. Padrão: %LOCALAPPDATA%\Programs\Rafael

.PARAMETER Python
    Caminho de um python.exe específico (3.11+). Padrão: procura "py -3" e depois "python".

.PARAMETER NoShortcut
    Não cria atalhos no Menu Iniciar.

.PARAMETER AddToPath
    Adiciona a pasta do programa ao PATH do usuário (para usar "rafael" em qualquer terminal).

.PARAMETER SkipInit
    Não roda "rafael init" ao final.

.PARAMETER SemVoz
    Não instala o reconhecimento de fala local (faster-whisper, ~150 MB). Sem ele, o chat
    por texto funciona normalmente; só a conversa por voz fica indisponível.
#>
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\Rafael'),
    [string]$Python = '',
    [switch]$NoShortcut,
    [switch]$AddToPath,
    [switch]$SkipInit,
    [switch]$SemVoz
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Bundle = $PSScriptRoot
$MarkerName = 'rafael-install.json'

function Write-Step([string]$Text) { Write-Host "==> $Text" -ForegroundColor Cyan }
function Fail([string]$Text) { Write-Host "ERRO: $Text" -ForegroundColor Red; exit 1 }

function Invoke-Checked([string]$Exe, [string[]]$Arguments, [string]$What) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { Fail "$What falhou (código $LASTEXITCODE)." }
}

# ------------------------------------------------------------------ 1. integridade do pacote
Write-Step 'Conferindo a integridade do pacote (SHA256SUMS)'
$sumsFile = Join-Path $Bundle 'SHA256SUMS'
if (-not (Test-Path $sumsFile)) { Fail "SHA256SUMS não encontrado em $Bundle. Use um pacote gerado por 'tasks.py dist'." }
$expected = @{}
foreach ($line in Get-Content $sumsFile) {
    if ($line -match '^([0-9a-f]{64})\s+\*?(.+)$') { $expected[$Matches[2].Trim()] = $Matches[1] }
}
if ($expected.Count -eq 0) { Fail 'SHA256SUMS vazio ou inválido.' }
foreach ($name in $expected.Keys) {
    $path = Join-Path $Bundle $name
    if (-not (Test-Path $path)) { Fail "arquivo do pacote ausente: $name" }
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant()
    if ($actual -ne $expected[$name]) { Fail "checksum não confere: $name (pacote corrompido ou alterado)" }
}
$wheels = @($expected.Keys | Where-Object { $_ -like 'rafael-*.whl' })
if ($wheels.Count -ne 1) { Fail 'o pacote deve conter exatamente um rafael-*.whl.' }
$wheel = Join-Path $Bundle $wheels[0]
# voice.lock = runtime.lock + reconhecimento de fala local (faster-whisper), tudo com hashes.
$lockName = if ($SemVoz) { 'runtime.lock' } else { 'voice.lock' }
$lock = Join-Path $Bundle $lockName
if (-not $expected.ContainsKey($lockName)) { Fail "$lockName ausente do SHA256SUMS." }
Write-Host "    $($expected.Count) arquivos conferidos."

# ------------------------------------------------------------------ 2. Python
Write-Step 'Procurando Python 3.11 ou superior'
$candidates = @()
if ($Python) { $candidates += ,@($Python) }
else {
    if (Get-Command py -ErrorAction SilentlyContinue) { $candidates += ,@('py', '-3') }
    if (Get-Command python -ErrorAction SilentlyContinue) { $candidates += ,@('python') }
}
$pythonCmd = $null
foreach ($candidate in $candidates) {
    $exe = $candidate[0]
    $prefix = @($candidate | Select-Object -Skip 1)
    try {
        $ok = & $exe @prefix -c 'import sys; print(int(sys.version_info >= (3, 11)))' 2>$null
    } catch { continue }
    if ($LASTEXITCODE -eq 0 -and "$ok".Trim() -eq '1') {
        $real = & $exe @prefix -c 'import sys; print(sys.executable)'
        $pythonCmd = "$real".Trim()
        break
    }
}
if (-not $pythonCmd) {
    Fail 'Python 3.11+ não encontrado. Instale em https://www.python.org/downloads/ (marque "Add python.exe to PATH") ou use -Python C:\caminho\python.exe'
}
$pyVersion = & $pythonCmd -c 'import platform; print(platform.python_version())'
Write-Host "    usando $pythonCmd ($pyVersion)"

# ------------------------------------------------------------------ 3. pasta de instalação
Write-Step "Preparando $InstallDir"
$marker = Join-Path $InstallDir $MarkerName
if (Test-Path $InstallDir) {
    $existing = @(Get-ChildItem -LiteralPath $InstallDir -Force)
    if ($existing.Count -gt 0 -and -not (Test-Path $marker)) {
        Fail "$InstallDir já existe e não é uma instalação do Rafael. Escolha outra pasta com -InstallDir."
    }
}
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$venv = Join-Path $InstallDir 'venv'
if (Test-Path $venv) {
    Write-Host '    instalação anterior encontrada: recriando o ambiente (seus dados não são afetados)'
    Remove-Item -LiteralPath $venv -Recurse -Force
}
Invoke-Checked $pythonCmd @('-m', 'venv', $venv) 'criação do ambiente virtual'
$venvPython = Join-Path $venv 'Scripts\python.exe'

# ------------------------------------------------------------------ 4/5. dependências e Rafael
Write-Step "Instalando dependências (somente versões e hashes do $lockName)"
$pipCommon = @('-m', 'pip', '--disable-pip-version-check', '--no-input', 'install', '--quiet')
Invoke-Checked $venvPython ($pipCommon + @('--require-hashes', '--only-binary', ':all:', '-r', $lock)) 'instalação das dependências'

Write-Step 'Instalando o Rafael'
Invoke-Checked $venvPython ($pipCommon + @('--no-deps', '--no-index', $wheel)) 'instalação do Rafael'
$rafaelExe = Join-Path $venv 'Scripts\rafael.exe'
$version = (& $rafaelExe --version).Trim()
Write-Host "    $version"

# ------------------------------------------------------------------ 6. lançador, desinstalador, atalhos
Write-Step 'Criando lançador e desinstalador'
$launcher = Join-Path $InstallDir 'rafael.cmd'
Set-Content -LiteralPath $launcher -Encoding ASCII -Value @(
    '@echo off',
    '"%~dp0venv\Scripts\rafael.exe" %*'
)
$startCmd = Join-Path $InstallDir 'Iniciar Rafael.cmd'
Set-Content -LiteralPath $startCmd -Encoding ASCII -Value @(
    '@echo off',
    'title Rafael',
    'echo Abra http://127.0.0.1:8765 no navegador. Feche esta janela para parar o Rafael.',
    '"%~dp0venv\Scripts\rafael.exe" dev',
    'pause'
)
Copy-Item -LiteralPath (Join-Path $Bundle 'uninstall.ps1') -Destination $InstallDir -Force

$shortcuts = @()
if (-not $NoShortcut) {
    $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Rafael'
    New-Item -ItemType Directory -Force -Path $menu | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    $items = @(
        @{ Name = 'Rafael.lnk'; Target = $startCmd; Args = ''; Desc = 'Inicia o assistente Rafael' },
        @{ Name = 'Desinstalar Rafael.lnk'; Target = 'powershell.exe';
           Args = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $InstallDir 'uninstall.ps1')`"";
           Desc = 'Remove o programa (mantém seus dados)' }
    )
    foreach ($item in $items) {
        $lnkPath = Join-Path $menu $item.Name
        $lnk = $shell.CreateShortcut($lnkPath)
        $lnk.TargetPath = $item.Target
        $lnk.Arguments = $item.Args
        $lnk.WorkingDirectory = $InstallDir
        $lnk.Description = $item.Desc
        $lnk.Save()
        $shortcuts += $lnkPath
    }
    $url = Join-Path $menu 'Painel do Rafael.url'
    Set-Content -LiteralPath $url -Encoding ASCII -Value @('[InternetShortcut]', 'URL=http://127.0.0.1:8765/')
    $shortcuts += $url
    Write-Host "    atalhos em: $menu"
}

$pathAdded = $false
if ($AddToPath) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @()
    if ($userPath) { $parts = $userPath.Split(';') | Where-Object { $_ } }
    if ($parts -notcontains $InstallDir) {
        [Environment]::SetEnvironmentVariable('Path', (($parts + $InstallDir) -join ';'), 'User')
        $pathAdded = $true
        Write-Host '    pasta adicionada ao PATH do usuário (abra um novo terminal para usar "rafael")'
    }
}

$manifest = [ordered]@{
    product      = 'rafael'
    version      = $version
    installed_at = (Get-Date).ToUniversalTime().ToString('o')
    python       = $pythonCmd
    install_dir  = $InstallDir
    shortcuts    = $shortcuts
    path_added   = $pathAdded
}
$manifest | ConvertTo-Json | Set-Content -LiteralPath $marker -Encoding UTF8

# ------------------------------------------------------------------ 7. inicialização
if (-not $SkipInit) {
    Write-Step 'Inicializando (banco local e segredo de login)'
    $previousLevel = $env:RAFAEL_LOG_LEVEL
    $env:RAFAEL_LOG_LEVEL = 'WARNING'  # só a mensagem do segredo, sem logs de diagnóstico
    try { & $rafaelExe init } finally { $env:RAFAEL_LOG_LEVEL = $previousLevel }
    if ($LASTEXITCODE -ne 0) { Fail "'rafael init' falhou." }
}

$dataDir = if ($env:RAFAEL_DATA_DIR) { $env:RAFAEL_DATA_DIR } else { Join-Path $env:LOCALAPPDATA 'Rafael' }
$userConfig = Join-Path $dataDir 'rafael.env'
if (-not (Test-Path -LiteralPath $userConfig)) {
    New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
    Set-Content -LiteralPath $userConfig -Encoding UTF8 -Value @(
        '# Configuração do Rafael. Linhas com # são ignoradas.',
        '# Depois de editar, feche e abra o Rafael de novo.',
        '',
        '# Conversa livre com modelo local (instale o Ollama e rode: ollama pull qwen2.5:3b)',
        '# RAFAEL_LLM_PROVIDER=ollama',
        '# RAFAEL_LLM_MODEL=qwen2.5:3b',
        '',
        '# Pastas que o Rafael pode listar e mover para a Lixeira (nome -> caminho):',
        '# RAFAEL_FILE_ROOTS={"documentos": "C:/Users/SEU_USUARIO/Documents"}',
        '',
        '# Mensagens: só para os contatos listados aqui (sempre com sua aprovação).',
        '# RAFAEL_SMTP_HOST=smtp.gmail.com',
        '# RAFAEL_SMTP_USERNAME=voce@gmail.com',
        '# RAFAEL_SMTP_PASSWORD=sua-senha-de-app',
        '# RAFAEL_SMTP_FROM=voce@gmail.com',
        '# RAFAEL_EMAIL_CONTACTS={"mae": "mae@example.com"}',
        '# RAFAEL_TELEGRAM_BOT_TOKEN=token-do-BotFather',
        '# RAFAEL_TELEGRAM_CONTACTS={"eu": "123456789"}',
        '# RAFAEL_DISCORD_WEBHOOKS={"geral": "https://discord.com/api/webhooks/..."}',
        '',
        '# Desligar todas as ações sensíveis (Lixeira, desligar, programas, mensagens):',
        '# RAFAEL_SENSITIVE_ACTIONS_ENABLED=false'
    )
}
Write-Host ''
Write-Host 'Rafael instalado.' -ForegroundColor Green
Write-Host "  Programa: $InstallDir"
Write-Host "  Dados:    $dataDir  (não são removidos ao desinstalar)"
Write-Host "  Config:   $userConfig"
if ($shortcuts.Count -gt 0) { Write-Host '  Iniciar:  Menu Iniciar > Rafael > Rafael' }
else { Write-Host "  Iniciar:  `"$startCmd`"" }
Write-Host '  Painel:   http://127.0.0.1:8765'

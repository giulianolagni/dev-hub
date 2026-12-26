<#
.SYNOPSIS
    Sobe o Dev Hub em http://127.0.0.1:3333.
.PARAMETER Rebuild
    Refaz o build do frontend antes de iniciar.
.PARAMETER NoBrowser
    Não abre o navegador.
#>
param(
    [switch]$Rebuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'

$url = 'http://127.0.0.1:3333'
$healthUrl = "$url/api/health"

# Falhas de programas externos não disparam exceção: é preciso conferir o código de saída.
function Assert-ExitCode {
    param([string]$Step)
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao $Step (código $LASTEXITCODE)."
    }
}

function Test-DevHubRunning {
    try {
        $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
        return $health.service -eq 'dev-hub'
    }
    catch {
        return $false
    }
}

$exitCode = 0
$browserJob = $null
Push-Location -LiteralPath $PSScriptRoot
try {
    if (Test-DevHubRunning) {
        Write-Host "O Dev Hub já está em execução em $url." -ForegroundColor Green
        if ($Rebuild) {
            Write-Warning 'Para refazer o build, encerre o servidor atual e rode novamente.'
        }
        if (-not $NoBrowser) {
            Start-Process $url
        }
        return
    }

    if (-not (Test-Path '.venv\Scripts\uvicorn.exe')) {
        Write-Host 'Preparando o ambiente Python (.venv)...' -ForegroundColor Cyan
        if (-not (Test-Path '.venv\Scripts\python.exe')) {
            if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
                throw 'Python não encontrado. Instale o Python 3.11 ou superior.'
            }
            & python -m venv .venv
            Assert-ExitCode 'criar o ambiente virtual'
        }
        & '.venv\Scripts\pip.exe' install -e backend
        Assert-ExitCode 'instalar o backend'
    }

    if ($Rebuild -or -not (Test-Path 'frontend\dist\index.html')) {
        if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
            throw 'npm não encontrado. Instale o Node.js.'
        }
        Push-Location 'frontend'
        try {
            if (-not (Test-Path 'node_modules')) {
                Write-Host 'Instalando dependências do frontend...' -ForegroundColor Cyan
                & npm.cmd install
                Assert-ExitCode 'instalar as dependências do frontend'
            }
            Write-Host 'Compilando o frontend...' -ForegroundColor Cyan
            & npm.cmd run build
            Assert-ExitCode 'compilar o frontend'
        }
        finally {
            Pop-Location
        }
    }

    if (-not $NoBrowser) {
        $browserJob = Start-Job -ArgumentList $url, $healthUrl -ScriptBlock {
            param($url, $healthUrl)
            $deadline = (Get-Date).AddSeconds(20)
            while ((Get-Date) -lt $deadline) {
                try {
                    $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
                    if ($health.service -eq 'dev-hub') {
                        Start-Process $url
                        return
                    }
                }
                catch { }
                Start-Sleep -Milliseconds 500
            }
        }
    }

    Write-Host ''
    Write-Host "Dev Hub em $url" -ForegroundColor Green
    Write-Host 'Pressione Ctrl+C para encerrar.'
    Write-Host ''

    # O uvicorn escreve os logs em stderr, o que não é um erro.
    $ErrorActionPreference = 'Continue'
    & '.venv\Scripts\uvicorn.exe' app.main:app --app-dir backend --host 127.0.0.1 --port 3333
    # -1073741510 (0xC000013A) é o encerramento por Ctrl+C.
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1073741510) {
        Write-Host "O servidor encerrou com erro (código $LASTEXITCODE)." -ForegroundColor Red
        $exitCode = $LASTEXITCODE
    }
}
catch {
    Write-Host "Erro: $($_.Exception.Message)" -ForegroundColor Red
    $exitCode = 1
}
finally {
    if ($browserJob) {
        Remove-Job -Job $browserJob -Force
    }
    Pop-Location
}
exit $exitCode

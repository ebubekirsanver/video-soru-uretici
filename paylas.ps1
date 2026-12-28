# Paylasim modu: uygulamayi birkac kisilik gecici denemeye acar (ayrinti: docs/paylasim.md).
#
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1            yeni davet koduyla baslatir
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1 -AyniKod   onceki davet kodunu kullanir
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1 -Yerel     tunel acmadan yalnizca bu bilgisayarda dener
#   -DenetimsizDevam                                                 paket denetimi yapilamadiysa (or. internet yok) yine de baslatir
#
# Durdurmak icin Ctrl+C. Yalnizca bu betigin baslattigi surecler kapatilir.
# Bu dosya ASCII karakterlerle yazilir: Windows PowerShell 5.1, BOM'suz UTF-8 dosyayi yanlis okur.
param([switch]$AyniKod, [switch]$Yerel, [switch]$DenetimsizDevam)

$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$data = Join-Path $backend 'data'                 # git disinda
$logs = Join-Path $data 'paylasim-gunluk'
$codeFile = Join-Path $data 'paylasim-kodu.txt'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$next = Join-Path $frontend 'node_modules\next\dist\bin\next'

$script:started = @()     # baslattigimiz surecler
$script:family = @()      # onlarin actigi alt surecler (kimlik ve baslama zamani)
$oldEnv = @{}
$exitCode = 0

function Stop-WithMessage([string]$text) { throw "PAYLAS: $text" }

function Set-ShareEnv([string]$name, [string]$value) {
    # Ayarlar .env dosyasindan once gelir; cikista eski degerler geri konur
    if (-not $oldEnv.ContainsKey($name)) { $oldEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
    [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}

function Assert-PortFree([int]$port) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
        Stop-WithMessage "$port portu dolu: $($owner.ProcessName) (surec kimligi $($listener.OwningProcess)). Onu kendiniz kapatip yeniden deneyin."
    }
}

function Assert-PackagesSafe([string]$npm) {
    # Bilinen yuksek ya da kritik acik varken disariya acilmaz. npm iki durumda da 1 ile ciktigi icin
    # acik ile "denetim yapilamadi" cikis kodundan degil, JSON yanitindan ayirt edilir
    Write-Host 'Paketler bilinen guvenlik aciklari icin denetleniyor...'
    $outFile = Join-Path $logs 'denetim.json'
    $null = Start-Process -FilePath $npm -WorkingDirectory $frontend -NoNewWindow -PassThru -Wait `
        -ArgumentList 'audit --omit=dev --audit-level=high --json --fetch-timeout=30000 --fetch-retries=1' `
        -RedirectStandardOutput $outFile -RedirectStandardError (Join-Path $logs 'denetim-hata.log')
    $counts = $null
    try {
        $report = [IO.File]::ReadAllText($outFile) | ConvertFrom-Json
        $counts = $report.metadata.vulnerabilities
    } catch { }
    if ($null -eq $counts -or $null -eq $counts.high -or $null -eq $counts.critical) {
        $text = "Paket denetimi yapilamadi (internet ya da npm sunucusu sorunu olabilir); acik olup olmadigi bilinmiyor. Ayrinti: $logs\denetim-hata.log"
        if (-not $DenetimsizDevam) { Stop-WithMessage "$text`nYine de baslatmak icin -DenetimsizDevam ekleyin." }
        Write-Host "UYARI: $text" -ForegroundColor Yellow
        return
    }
    if ($counts.high + $counts.critical -gt 0) {
        $names = @($report.vulnerabilities.PSObject.Properties.Value | Where-Object { 'high', 'critical' -contains $_.severity } |
            ForEach-Object { "$($_.name) ($($_.severity))" }) -join ', '
        Stop-WithMessage "Paketlerde bilinen guvenlik acigi var: $names. Paylasim baslatilmadi. Ayrinti: frontend klasorunde npm audit --omit=dev"
    }
}

function Start-Part([string]$name, [string]$file, [string]$arguments, [string]$folder) {
    # Ayni konsolda calisir: pencere carpidan kapatilirsa surecler de kapanir
    $process = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $folder -NoNewWindow -PassThru `
        -RedirectStandardOutput (Join-Path $logs "$name.log") -RedirectStandardError (Join-Path $logs "$name-hata.log")
    $null = $process.Handle
    $script:started += [pscustomobject]@{ Name = $name; Process = $process }
}

function Assert-Running {
    foreach ($part in $script:started) {
        if ($part.Process.HasExited) { Stop-WithMessage "$($part.Name) durdu. Gunluk: $logs\$($part.Name)-hata.log" }
    }
}

function Wait-Address([string]$address, [int]$seconds) {
    $limit = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $limit) {
        Assert-Running
        try {
            if ((Invoke-WebRequest -Uri $address -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) { return }
        } catch { }
        Start-Sleep -Milliseconds 700
    }
    Stop-WithMessage "$address $seconds saniyede yanit vermedi. Gunlukler: $logs"
}

function Save-Family {
    $all = @(Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, CreationDate)
    $ids = @($script:started | ForEach-Object { $_.Process.Id })
    $found = @()
    while ($ids.Count -gt 0) {
        $children = @($all | Where-Object { $ids -contains $_.ParentProcessId -and $found.ProcessId -notcontains $_.ProcessId })
        $found += $children
        $ids = @($children | ForEach-Object { $_.ProcessId })
    }
    $script:family = $found
}

function Stop-Started {
    foreach ($part in $script:started) {
        if (-not $part.Process.HasExited) { $part.Process.Kill() }
    }
    # Ana surec once kapandiysa kalan alt surecler; kimlik baskasina gecmis olmasin diye baslama zamani da tutmali
    foreach ($child in $script:family) {
        $now = Get-CimInstance Win32_Process -Filter "ProcessId = $($child.ProcessId)" -ErrorAction SilentlyContinue
        if ($now -and $now.CreationDate -eq $child.CreationDate) { Stop-Process -Id $child.ProcessId -Force -ErrorAction SilentlyContinue }
    }
}

try {
    # --- Denetimler ---
    $cloudflared = $null
    if (-not $Yerel) {
        $cloudflared = Get-Command cloudflared -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cloudflared) {
            Stop-WithMessage "cloudflared kurulu degil. Kurmak icin: winget install --id Cloudflare.cloudflared  (sonra yeni bir PowerShell penceresi acin)"
        }
    }
    $node = Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $node) { Stop-WithMessage 'Node.js bulunamadi.' }
    $npm = Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $npm) { Stop-WithMessage 'npm bulunamadi.' }
    if (-not (Test-Path -LiteralPath $python)) { Stop-WithMessage 'backend\.venv bulunamadi.' }
    if (-not (Test-Path -LiteralPath $next)) { Stop-WithMessage 'frontend\node_modules yok; frontend klasorunde npm install calistirin.' }
    Assert-PortFree 3000
    Assert-PortFree 8000
    New-Item -ItemType Directory -Force -Path $logs | Out-Null
    Assert-PackagesSafe $npm.Source

    # --- Davet kodu ---  (-cmatch: Turkce Windows'ta harf duyarsiz eslesme 'I' harfini A-Z saymaz)
    $code = ''
    if ($AyniKod) {
        if (Test-Path -LiteralPath $codeFile) { $code = ([IO.File]::ReadAllText($codeFile)).Trim() }
        if ($code -cnotmatch '^[A-Za-z0-9_-]{43}$') { Stop-WithMessage 'Onceki davet kodu bulunamadi; -AyniKod olmadan baslatin.' }
    } else {
        $bytes = New-Object byte[] 32
        $random = [Security.Cryptography.RandomNumberGenerator]::Create()
        $random.GetBytes($bytes)
        $random.Dispose()
        $code = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
        [IO.File]::WriteAllText($codeFile, $code)
    }

    # --- Ayarlar: ayri veritabani ve ayri calistirma kayitlari ---
    Set-ShareEnv 'SHARE_MODE' 'true'
    Set-ShareEnv 'SHARE_CODE' $code
    Set-ShareEnv 'APP_DB' (Join-Path $data 'paylasim.db')
    Set-ShareEnv 'RUNS_DIR' (Join-Path $data 'paylasim-runs')
    Set-ShareEnv 'PYTHONUTF8' '1'

    # --- Baslatma ---
    Write-Host 'Arayuz derleniyor (yaklasik 1 dakika)...'
    Push-Location -LiteralPath $frontend
    try { & $node.Source $next build } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Arayuz derlenemedi.' }

    Write-Host 'Sunucular baslatiliyor...'
    Start-Part 'backend' $python '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' $backend
    Wait-Address 'http://127.0.0.1:8000/health' 120
    Start-Part 'arayuz' $node.Source "`"$next`" start -H 127.0.0.1 -p 3000" $frontend
    Wait-Address 'http://127.0.0.1:3000/health' 60
    Save-Family

    $address = 'http://localhost:3000'
    if (-not $Yerel) {
        Write-Host 'Tunel aciliyor...'
        Start-Part 'tunel' $cloudflared.Source 'tunnel --no-autoupdate --url http://127.0.0.1:3000' $data
        $address = $null
        $limit = (Get-Date).AddSeconds(60)
        while (-not $address -and (Get-Date) -lt $limit) {
            Start-Sleep -Milliseconds 700
            Assert-Running
            foreach ($file in 'tunel-hata.log', 'tunel.log') {
                $text = Get-Content -LiteralPath (Join-Path $logs $file) -Raw -ErrorAction SilentlyContinue
                # api.trycloudflare.com cloudflared'in kendi hata iletilerinde gecer, tunel adresi degildir
                if ($text -cmatch 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com') { $address = $Matches[0]; break }
            }
        }
        if (-not $address) { Stop-WithMessage "Tunel adresi 60 saniyede alinamadi. Gunluk: $logs\tunel-hata.log" }
        Save-Family
    }

    Write-Host ''
    Write-Host 'Davet baglantisi (yalnizca guvendiginiz kisilere gonderin):' -ForegroundColor Green
    Write-Host "$address/davet#$code"
    Write-Host ''
    if ($Yerel) { Write-Host 'Yerel deneme: tunel acilmadi, adres yalnizca bu bilgisayarda calisir.' }
    else { Write-Host 'Adresin acilmasi birkac saniye surebilir.' }
    Write-Host 'Durdurmak icin Ctrl+C.'

    while ($true) {
        Start-Sleep -Seconds 2
        Assert-Running
    }
} catch {
    $exitCode = 1
    $message = $_.Exception.Message
    Write-Host ''
    Write-Host ($message -replace '^PAYLAS: ', '') -ForegroundColor Red
} finally {
    # Ctrl+C'de de calisir
    if ($script:started.Count -gt 0) {
        Stop-Started
        Write-Host 'Bu betigin baslattigi surecler kapatildi.'
    }
    foreach ($name in $oldEnv.Keys) { [Environment]::SetEnvironmentVariable($name, $oldEnv[$name], 'Process') }
}
exit $exitCode

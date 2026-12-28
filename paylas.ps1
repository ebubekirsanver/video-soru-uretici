# Paylasim modu: uygulamayi birkac kisilik gecici denemeye acar (ayrinti: docs/paylasim.md).
#
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1            yeni davet koduyla baslatir
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1 -AyniKod   onceki davet kodunu kullanir
#   powershell -ExecutionPolicy Bypass -File .\paylas.ps1 -Yerel     tunel acmadan yalnizca bu bilgisayarda dener
#   -Tunel cloudflare                                                Tailscale yerine Cloudflare gecici tuneli
#   -DenetimsizDevam                                                 paket denetimi yapilamadiysa (or. internet yok) yine de baslatir
#
# Durdurmak icin Ctrl+C. Yalnizca bu betigin baslattigi surecler kapatilir.
# Bu dosya ASCII karakterlerle yazilir: Windows PowerShell 5.1, BOM'suz UTF-8 dosyayi yanlis okur.
param([switch]$AyniKod, [switch]$Yerel, [switch]$DenetimsizDevam, [ValidateSet('tailscale', 'cloudflare')][string]$Tunel = 'tailscale')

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
$script:funnelStarted = $false   # Funnel'i bu betik mi baslatti
$target = 'http://127.0.0.1:3000'   # tunelin gordugu tek adres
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

# --- Tailscale ---

function Invoke-Tailscale([string]$arguments) {
    # Ciktiyi dondurur; komut basarisizsa hata verir
    $info = New-Object Diagnostics.ProcessStartInfo $tailscale, $arguments
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    $process = [Diagnostics.Process]::Start($info)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(20000)) { $process.Kill(); throw "tailscale $arguments 20 saniyede yanit vermedi" }
    if ($process.ExitCode -ne 0) { throw "tailscale $arguments basarisiz: $($err.Result.Trim())" }
    return $out.Result.Trim()
}

function Get-Fields($object) {
    if ($null -eq $object) { return @() }
    return @($object.PSObject.Properties)
}

function Get-ServeEntries {
    # Var olan serve / funnel ayarlari. Duz metin ciktisi on planda calisan Funnel'i gostermez, bu yuzden JSON okunur
    $text = Invoke-Tailscale 'funnel status --json'
    if (-not $text) { throw 'tailscale funnel status bos yanit verdi' }
    $root = $text | ConvertFrom-Json
    $entries = @()
    $configs = @([pscustomobject]@{ Kind = 'arka planda'; Config = $root })
    foreach ($field in Get-Fields $root.Foreground) { $configs += [pscustomobject]@{ Kind = 'on planda'; Config = $field.Value } }
    foreach ($field in Get-Fields $root.Services) { $configs += [pscustomobject]@{ Kind = "servis $($field.Name)"; Config = $field.Value } }
    foreach ($item in $configs) {
        foreach ($site in Get-Fields $item.Config.Web) {
            $funnel = $false
            foreach ($allowed in Get-Fields $item.Config.AllowFunnel) { if ($allowed.Name -ceq $site.Name) { $funnel = [bool]$allowed.Value } }
            foreach ($handler in Get-Fields $site.Value.Handlers) {
                $scope = if ($funnel) { 'internete acik' } else { 'yalnizca Tailscale aginda' }
                $entries += [pscustomobject]@{
                    Site = $site.Name; Path = $handler.Name; Proxy = [string]$handler.Value.Proxy; Funnel = $funnel
                    Text = "https://$($site.Name)$($handler.Name) -> $($handler.Value.Proxy)$($handler.Value.Path)$($handler.Value.Text) ($scope, $($item.Kind))"
                }
            }
        }
        foreach ($port in Get-Fields $item.Config.TCP) {
            if (-not $port.Value.HTTPS -and -not $port.Value.HTTP) {
                $entries += [pscustomobject]@{ Site = ''; Path = ''; Proxy = ''; Funnel = $false; Text = "TCP $($port.Name) -> $($port.Value.TCPForward) ($($item.Kind))" }
            }
        }
    }
    # Taninmayan bir ayar varsa "ayar yok" sayilmasin
    if ($entries.Count -eq 0 -and @(Get-Fields $root | Where-Object { @(Get-Fields $_.Value).Count -gt 0 }).Count -gt 0) {
        $entries += [pscustomobject]@{ Site = ''; Path = ''; Proxy = ''; Funnel = $false; Text = 'taninmayan bir ayar (tailscale funnel status --json)' }
    }
    return $entries
}

function Assert-NoServeConfig {
    $existing = @(Get-ServeEntries)
    if ($existing.Count -gt 0) {
        $list = ($existing | ForEach-Object { "  $($_.Text)" }) -join "`n"
        Stop-WithMessage ("Tailscale'de zaten acik bir paylasim ayari var; bu betik ona dokunmaz:`n$list`n" +
            "'on planda' yaziyorsa onu acan pencerede Ctrl+C yapin. 'arka planda' yaziyorsa ve gereksizse: tailscale funnel reset (butun paylasim ayarlarini siler).")
    }
}

function Find-Tailscale {
    $command = Get-Command tailscale -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    # Kurulumdan once acilmis pencerede PATH eskidir
    $installed = "$env:ProgramFiles\Tailscale\tailscale.exe"
    if (Test-Path -LiteralPath $installed) { return $installed }
    return $null
}

function Get-TailscaleName {
    # Bagliysa cihazin adresini dondurur, degilse nedenini yazip durur
    try { $status = Invoke-Tailscale 'status --json' | ConvertFrom-Json }
    catch { Stop-WithMessage "Tailscale durumu okunamadi; Tailscale uygulamasi acik mi? $($_.Exception.Message)" }
    if ($status.BackendState -ceq 'NeedsLogin') { Stop-WithMessage 'Tailscale girisi yapilmamis. Tailscale uygulamasindan ya da "tailscale up" ile giris yapin.' }
    if ($status.BackendState -cne 'Running') { Stop-WithMessage "Tailscale bagli degil (durum: $($status.BackendState)). Baglanmak icin: tailscale up" }
    if (-not $status.Self.Online) { Stop-WithMessage 'Tailscale acik ama sunucusuna ulasamiyor; internet baglantisini denetleyin.' }
    $name = ([string]$status.Self.DNSName).TrimEnd('.')
    if (-not $name) { Stop-WithMessage 'Tailscale cihaz adresi bos; yonetim sayfasinda MagicDNS acik mi?' }
    return $name
}

function Get-OurFunnel {
    # Baslarken hic ayar yoktu; bu adresten bizim sunucumuza giden ayar bu betigindir
    return @(Get-ServeEntries | Where-Object { $_.Site -ceq "${tailName}:443" -and $_.Path -ceq '/' -and $_.Proxy -ceq $target })
}

function Start-Funnel {
    Assert-NoServeConfig   # derleme surerken acilmis olabilir
    $script:funnelStarted = $true
    # On planda: surec bitince Tailscale ayari kendisi kaldirir (--bg kullanilmaz, o kalici olur)
    Start-Part 'tunel' $tailscale "funnel $target" $data
    $limit = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $limit) {
        Start-Sleep -Milliseconds 700
        $text = @('tunel.log', 'tunel-hata.log' | ForEach-Object { Get-Content -LiteralPath (Join-Path $logs $_) -Raw -ErrorAction SilentlyContinue }) -join "`n"
        if ($text -cmatch 'https://login\.tailscale\.com/\S+') {
            Stop-WithMessage "Funnel bu Tailscale hesabinda acik degil. Su adresten acip betigi yeniden calistirin:`n$($Matches[0])"
        }
        Assert-Running
        if (@(Get-OurFunnel | Where-Object { $_.Funnel }).Count -gt 0) { return }
    }
    Stop-WithMessage "Funnel 60 saniyede acilmadi. Gunluk: $logs\tunel-hata.log"
}

function Confirm-FunnelClosed {
    # Surec sonlandirildiktan sonra adresin gercekten kapandigini denetler; kalan ayar varsa yalnizca onu kapatir
    try {
        $left = @()
        foreach ($attempt in 1..6) {
            $left = @(Get-OurFunnel)
            if ($left.Count -eq 0) { Write-Host 'Funnel kapandi (tailscale funnel status ile denetlendi).'; return $true }
            Start-Sleep -Seconds 1
        }
        Write-Host 'Funnel ayari hala duruyor, kapatiliyor...'
        try { $null = Invoke-Tailscale 'funnel --https=443 --set-path=/ off' } catch { Write-Host $_.Exception.Message }
        $left = @(Get-OurFunnel)
        if ($left.Count -eq 0) { Write-Host 'Funnel kapandi (tailscale funnel status ile denetlendi).'; return $true }
        $reason = "Funnel KAPATILAMADI: $($left[0].Text)"
    } catch {
        $reason = "Funnel'in kapandigi DENETLENEMEDI: $($_.Exception.Message)"
    }
    Write-Host $reason -ForegroundColor Red
    Write-Host 'Elle denetleyin:  tailscale funnel status --json' -ForegroundColor Red
    Write-Host 'Elle kapatin:     tailscale funnel --https=443 off   (kapanmazsa: tailscale funnel reset)' -ForegroundColor Red
    return $false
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
    # Ana sureci bitmis eskiler de listede kalir
    $script:family = @($script:family | Where-Object { $found.ProcessId -notcontains $_.ProcessId }) + $found
}

function Stop-Started {
    try { Save-Family } catch { }   # hata tunel acilirken olduysa alt surecler henuz kaydedilmemistir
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
    $tailscale = Find-Tailscale
    $tailName = $null
    if ($Yerel) {
        # Acik kalmis bir Funnel 3000'e bakiyorsa "yerel" deneme de internete acilirdi
        $open = @()
        if ($tailscale) { try { $open = @(Get-ServeEntries | Where-Object { $_.Proxy -cmatch ':3000(/|$)' }) } catch { } }
        if ($open.Count -gt 0) { Stop-WithMessage "Tailscale 3000 portunu zaten disariya aciyor:`n  $($open[0].Text)`nYerel denemeden once onu acan pencerede Ctrl+C yapin." }
    } elseif ($Tunel -eq 'tailscale') {
        if (-not $tailscale) {
            Stop-WithMessage "Tailscale kurulu degil. Kurmak icin: winget install --id Tailscale.Tailscale  (sonra giris yapin ve yeni bir PowerShell penceresi acin)"
        }
        $tailName = Get-TailscaleName
        try { Assert-NoServeConfig } catch {
            if ($_.Exception.Message -clike 'PAYLAS: *') { throw }
            Stop-WithMessage "Tailscale paylasim ayarlari okunamadi: $($_.Exception.Message)"
        }
    } else {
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
    if (-not $Yerel -and $Tunel -eq 'tailscale') {
        Write-Host 'Tunel aciliyor (Tailscale Funnel)...'
        Start-Funnel
        $address = "https://$tailName"
        Save-Family
    } elseif (-not $Yerel) {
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
    else {
        Write-Host 'Adresin acilmasi biraz surebilir. Tarayici sertifika uyarisi verirse devam etmeyin (docs/paylasim.md).'
    }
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
    if ($script:funnelStarted -and -not (Confirm-FunnelClosed)) { $exitCode = 1 }
    foreach ($name in $oldEnv.Keys) { [Environment]::SetEnvironmentVariable($name, $oldEnv[$name], 'Process') }
}
exit $exitCode

$ErrorActionPreference = "Continue"
Set-Location C:\Users\user\Athena

Get-CimInstance Win32_Process -Filter "Name='ssh.exe'" | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2

Remove-Item var\tunnel.log, var\tunnel.err.log -Force -ErrorAction SilentlyContinue

Start-Process -FilePath "ssh.exe" `
    -ArgumentList '-o','StrictHostKeyChecking=no','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3','-R','80:127.0.0.1:8000','serveo.net' `
    -RedirectStandardOutput var\tunnel.log -RedirectStandardError var\tunnel.err.log `
    -WindowStyle Hidden | Out-Null

Start-Sleep -Seconds 18

$url = $null
foreach ($i in 1..6) {
    $url = ((Get-Content var\tunnel.log, var\tunnel.err.log -ErrorAction SilentlyContinue) |
        Select-String -Pattern 'https://[a-z0-9-]+\.serveousercontent\.com' -AllMatches |
        ForEach-Object { $_.Matches.Value } | Select-Object -First 1)
    if ($url) { break }
    Start-Sleep -Seconds 5
}

if (-not $url) {
    Write-Output "NO_URL"
    Get-Content var\tunnel.err.log -Tail 8 -ErrorAction SilentlyContinue
    exit 1
}

Write-Output "URL=$url"
Set-Content -Path var\tunnel-url.txt -Value $url -Encoding ASCII

for ($i = 1; $i -le 4; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "$url/health" -UseBasicParsing -TimeoutSec 25
        Write-Output "health $i = $($r.StatusCode)"
    } catch {
        Write-Output "health $i = FAIL"
    }
    Start-Sleep -Seconds 3
}

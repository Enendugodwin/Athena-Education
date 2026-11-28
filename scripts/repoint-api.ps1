$ErrorActionPreference = "Continue"
Set-Location C:\Users\user\Athena

$url = (Get-Content var\tunnel-url.txt).Trim()
Write-Output "tunnel = $url"

# 1. Signed asset URLs must point at the public tunnel, not localhost.
$envPath = "C:\Users\user\Athena\backend\.env"
$lines = Get-Content $envPath
$lines = $lines | ForEach-Object {
    if ($_ -match '^PUBLIC_API_URL=') { "PUBLIC_API_URL=$url" } else { $_ }
}
[System.IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding($false)))

# 2. Restart the API so it picks up the new value.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
Start-Process -FilePath "C:\Users\user\Athena\backend\.venv\Scripts\python.exe" `
    -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' `
    -WorkingDirectory 'C:\Users\user\Athena\backend' -WindowStyle Hidden `
    -RedirectStandardOutput C:\Users\user\Athena\var\api.log `
    -RedirectStandardError C:\Users\user\Athena\var\api.err.log | Out-Null
Start-Sleep -Seconds 10

try {
    $r = Invoke-WebRequest http://127.0.0.1:8000/health -UseBasicParsing -TimeoutSec 20
    Write-Output "local api = $($r.StatusCode)"
} catch {
    Write-Output "local api = DOWN"
}

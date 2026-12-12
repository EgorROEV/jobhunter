# Admin screenshots for the listing.
# Run outside the sandbox (normal PowerShell), from the repo root:
#   powershell -ExecutionPolicy Bypass -File docs/sale/make-screenshots.ps1
# Renders docs/preview/*.html to real PNG files with headless Chrome or Edge.

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$preview = Join-Path $root 'docs/preview'
$out = Join-Path $root 'docs/sale/screens'
New-Item -ItemType Directory -Force -Path $out | Out-Null

$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $chrome) {
    Write-Error 'Chrome or Edge not found. Open docs/preview/*.html in a browser and capture screens manually (Win+Shift+S).'
    exit 1
}

$profile = Join-Path $env:TEMP ('autoresume-shots-' + [guid]::NewGuid().ToString('N'))
$pages = @('admin-dashboard', 'admin-users', 'admin-payments', 'admin-logs', 'admin-settings', 'admin-login')

foreach ($page in $pages) {
    $html = Join-Path $preview "$page.html"
    $png = Join-Path $out "$page.png"
    $url = 'file:///' + ($html -replace '\\', '/')
    & $chrome --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 `
        --window-size=1440,1000 --user-data-dir="$profile" `
        --screenshot="$png" $url 2>$null | Out-Null
    if (Test-Path $png) { Write-Output "ok   $page.png" } else { Write-Output "fail $page" }
}

Remove-Item -Recurse -Force $profile -ErrorAction SilentlyContinue
Write-Output "Saved to: $out"

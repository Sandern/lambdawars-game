# Consistent primary-monitor launch for Frontline / agent monitoring.
# Borderless 1920x1080, no intro video, pinned to top-left of primary display.

$GameRoot = "C:\Program Files (x86)\Steam\steamapps\common\Lambda Wars"
$Exe = Join-Path $GameRoot "lambdawars.exe"

if (-not (Test-Path $Exe)) {
    throw "Game exe not found: $Exe"
}

Get-Process lambdawars -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

# Source-style flags. -novid skips intro; -x/-y pin to primary top-left.
# If Windows DPI scaling makes the client look smaller than 1920x1080,
# set display scale to 100% for that monitor or add -dpi_aware if supported.
$args = @(
    "-novid",
    "-windowed",
    "-noborder",
    "-w", "1920",
    "-h", "1080",
    "-x", "0",
    "-y", "0"
)

Start-Process -FilePath $Exe -WorkingDirectory $GameRoot -ArgumentList $args
Write-Host "Launched: $Exe $($args -join ' ')"

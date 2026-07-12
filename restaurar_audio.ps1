# Restaurar audio normal de Windows
# Busca el primer dispositivo NO VB-CABLE y abre configuracion de sonido

$ErrorActionPreference = "SilentlyContinue"

Write-Host "=== Dispositivos de reproduccion (Salida) ===" -ForegroundColor Cyan
$render = Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
$idx = 0
foreach ($dev in $render) {
    $name = (Get-ItemProperty "$($dev.PSPath)\Properties" -Name "{a45c254e-df1c-4efd-8020-67d146a850e0},2")."{a45c254e-df1c-4efd-8020-67d146a850e0},2"
    if ($name) {
        $tag = if ($name -like "*CABLE*") { " [VB-CABLE]" } else { "" }
        if (-not $tag) { $realOut = $dev.PSChildName; $realOutName = $name }
        Write-Host "  $idx. $name$tag" -ForegroundColor $(if ($tag) { "Red" } else { "Green" })
        $idx++
    }
}

Write-Host ""
Write-Host "=== Dispositivos de grabacion (Entrada) ===" -ForegroundColor Cyan
$capture = Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture"
$idx = 0
foreach ($dev in $capture) {
    $name = (Get-ItemProperty "$($dev.PSPath)\Properties" -Name "{a45c254e-df1c-4efd-8020-67d146a850e0},2")."{a45c254e-df1c-4efd-8020-67d146a850e0},2"
    if ($name) {
        $tag = if ($name -like "*CABLE*") { " [VB-CABLE]" } else { "" }
        if (-not $tag) { $realIn = $dev.PSChildName; $realInName = $name }
        Write-Host "  $idx. $name$tag" -ForegroundColor $(if ($tag) { "Red" } else { "Green" })
        $idx++
    }
}

Write-Host ""
if ($realOutName) { Write-Host "Salida recomendada: $realOutName" -ForegroundColor Yellow }
if ($realInName) { Write-Host "Entrada recomendada: $realInName" -ForegroundColor Yellow }

Write-Host ""
Write-Host "Abriendo panel de sonido..." -ForegroundColor Green
Write-Host "1. En la pestana Reproduccion, selecciona el dispositivo recomendado" -ForegroundColor Gray
Write-Host "2. Clic en 'Establecer predeterminado' -> Aceptar" -ForegroundColor Gray
Write-Host "3. Repite en la pestana Grabacion" -ForegroundColor Gray
Start-Process rundll32.exe -ArgumentList "shell32.dll,Control_RunDLL mmsys.cpl,,0"

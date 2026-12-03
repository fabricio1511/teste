# Grava as versoes LEDBOOT (LED piscando 10 s no boot) por OTA, uma placa por vez.
# Cada senha OTA e lida do config_local.h local da placa e passada direto ao espota (nao aparece na tela).
# Antes de rodar: sessao dos membros desligada (Desligar sinais), fontes dos servos e PCA desligadas,
# cada ESP so nos 5 V (sem USB junto) e reiniciado, para iniciar em manutencao.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File gravar_ledboot_ota_2026_11_27.ps1 [-Somente cabeca,tronco,...]
param([string[]]$Somente)

$espota = "$env:LOCALAPPDATA\Arduino15\packages\esp32\hardware\esp32\3.3.12\tools\espota.exe"
$dev = 'C:\Robertron\melhorias-motion-control\firmware'
$cam = 'C:\PROJETO TCC - ROBÔ HUMANOIDE (Chat GPT)\robo_humanoide\firmware\cam_esquerda\robertao_cam_esquerda_V4_3_LEDBOOT_2026_11_27'
$placas = @(
  @{id='braco_d'; nome='Braco direito';   ip='192.168.3.109'; pasta="$dev\bracos\ROBERTAO_BRACO_DIREITO_V6_5_LEDBOOT_2026_11_27"; chave='ROBERTAO_OTA_SENHA'},
  @{id='braco_e'; nome='Braco esquerdo';  ip='192.168.3.112'; pasta="$dev\bracos\ROBERTAO_BRACO_ESQUERDO_V7_5_LEDBOOT_2026_11_27"; chave='ROBERTAO_OTA_SENHA'},
  @{id='tronco';  nome='Tronco';          ip='192.168.3.110'; pasta="$dev\tronco\ROBERTAO_TRONCO_V6_8_LEDBOOT_2026_11_27"; chave='ROBERTAO_OTA_SENHA'},
  @{id='cabeca';  nome='Cabeca';          ip='192.168.3.107'; pasta="$dev\cabeca\ROBERTAO_CABECA_V5_31_LEDBOOT_2026_11_27"; chave='ROBERTAO_OTA_SENHA'},
  @{id='camera';  nome='Camera esquerda'; ip='192.168.3.21';  pasta=$cam; chave='ROBERTAO_OTA_PASSWORD'}
)
if (-not (Test-Path $espota)) { Write-Host "espota.exe nao encontrado em $espota"; exit 1 }
foreach ($p in $placas) {
  if ($Somente -and ($Somente -notcontains $p.id)) { continue }
  $n = Split-Path $p.pasta -Leaf
  $bin = Join-Path $p.pasta "build\$n.ino.bin"
  if (-not (Test-Path $bin)) { Write-Host "Binario ausente: $bin"; exit 1 }
  $m = Select-String -Path (Join-Path $p.pasta 'config_local.h') -Pattern ('#define\s+' + $p.chave + '\s+"([^"]*)"')
  if (-not $m) { Write-Host "Senha OTA nao encontrada para $($p.nome)"; exit 1 }
  Write-Host ""
  Write-Host "== $($p.nome) ($($p.ip)) -> $n"
  & $espota -i $p.ip -p 3232 -a $m.Matches[0].Groups[1].Value -f $bin -r
  if ($LASTEXITCODE -ne 0) {
    Write-Host "FALHOU em $($p.nome) (codigo $LASTEXITCODE). Parando aqui: as placas seguintes nao foram gravadas."
    exit $LASTEXITCODE
  }
  Write-Host "OK: $($p.nome). Aguardando 20 s para ela reiniciar (o LED deve piscar por 10 s)..."
  Start-Sleep -Seconds 20
}
Write-Host ""
Write-Host "Gravacao concluida. Avise no chat para a conferencia das versoes."

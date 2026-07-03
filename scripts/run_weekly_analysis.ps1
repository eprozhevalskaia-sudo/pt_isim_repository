$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$LogDir = Join-Path $ProjectRoot "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$Timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm"
$LogPath = Join-Path $LogDir "weekly_analysis_$Timestamp.log"

$CommandArgs = @("-m", "ptisim_competitive_bot", "weekly", "--scan")
$EnvPath = Join-Path $ProjectRoot ".env"

if (Test-Path $EnvPath) {
    $EnvText = Get-Content $EnvPath -Raw
    $HasTelegramToken = $EnvText -match "(?m)^TELEGRAM_BOT_TOKEN=.+"
    $HasTelegramChat = $EnvText -match "(?m)^TELEGRAM_CHAT_ID=.+"
    $HasOpenAiKey = $EnvText -match "(?m)^OPENAI_API_KEY=.+"
    if ($HasOpenAiKey) {
        $CommandArgs += "--openai-brief"
        $CommandArgs += "--news-brief"
    }
    if ($HasTelegramToken -and $HasTelegramChat) {
        $CommandArgs += "--send-telegram"
    }
}

python @CommandArgs *> $LogPath

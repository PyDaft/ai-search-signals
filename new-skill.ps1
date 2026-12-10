# new-skill.ps1: set up a new skill repo in one step.
# Usage (from PowerShell):  .\new-skill.ps1 my-skill-name
# Before running, put BRIEF.md and CLAUDE.md for the skill in your Downloads folder
# (or pass -BriefDir to point elsewhere).

param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$Root = "$HOME\Claude\Claudegtmskills",
    [string]$BriefDir = "$HOME\Downloads"
)

$ErrorActionPreference = "Stop"

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }

# 1. Check tools
Step "Checking tools"
foreach ($tool in @("git", "gh", "py")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool is not installed or not on PATH. Install it, open a new PowerShell window and run this script again."
    }
}
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { throw "GitHub CLI is not logged in. Run: gh auth login" }

# 2. Folder
Step "Creating folder"
$dir = Join-Path $Root $Name
if (Test-Path $dir) { Write-Host "Folder already exists: $dir (reusing it)" }
else { New-Item -ItemType Directory -Path $dir | Out-Null }
Set-Location $dir

# 3. Brief and CLAUDE.md: take the newest matching file from the brief folder
Step "Copying BRIEF.md and CLAUDE.md"
foreach ($pair in @(@("*BRIEF*.md", "BRIEF.md"), @("CLAUDE*.md", "CLAUDE.md"))) {
    $src = Get-ChildItem -Path $BriefDir -Filter $pair[0] -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($src) { Copy-Item $src.FullName (Join-Path $dir $pair[1]) -Force; Write-Host "  $($pair[1]) <- $($src.Name)" }
    else { Write-Host "  No $($pair[0]) found in $BriefDir; add $($pair[1]) by hand later." -ForegroundColor Yellow }
}

# 4. Python environment
Step "Creating Python venv"
if (-not (Test-Path ".venv")) { py -3.12 -m venv .venv }

# 5. .gitignore
Step "Writing .gitignore"
Set-Content .gitignore ".env`n.venv/`n__pycache__/`nruns/*`n!runs/demo/" -Encoding utf8

# 6. .env from user-level keys (set once with setx, see below)
Step "Writing .env from your saved keys"
$lines = @()
foreach ($k in @("GEMINI_API_KEY", "PERPLEXITY_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")) {
    $v = [Environment]::GetEnvironmentVariable($k, "User")
    if ($v) { $lines += "$k=$v"; Write-Host "  $k found" }
}
if ($lines.Count -gt 0) { Set-Content .env ($lines -join "`n") -Encoding utf8 }
else { Write-Host "  No saved keys. Save one once with: setx GEMINI_API_KEY your-key" -ForegroundColor Yellow }

# 7. Git and GitHub
Step "Git and GitHub"
if (-not (Test-Path ".git")) { git init | Out-Null }
git branch -M main
git add .gitignore
if (Test-Path "BRIEF.md") { git add BRIEF.md }
if (Test-Path "CLAUDE.md") { git add CLAUDE.md }
$staged = git diff --cached --name-only
if ($staged -match "\.env$") { throw ".env is staged. Stopping before anything is committed." }
git commit -m "Set up $Name" | Out-Null

$exists = $false
gh repo view "$Name" *> $null
if ($LASTEXITCODE -eq 0) { $exists = $true }
if ($exists) {
    Write-Host "  Repo $Name already exists on GitHub; connecting to it."
    if (-not ((git remote) -contains "origin")) {
        $user = gh api user --jq .login
        git remote add origin "https://github.com/$user/$Name.git"
    }
    git push -u origin main
} else {
    gh repo create $Name --public --source=. --remote=origin --push
}

Step "Done"
Write-Host "Folder: $dir"
Write-Host "Next: open this folder in the Claude desktop app (Code tab, Local), pick Sonnet, and send:"
Write-Host "  Read CLAUDE.md and BRIEF.md, then start checkpoint 1." -ForegroundColor Green

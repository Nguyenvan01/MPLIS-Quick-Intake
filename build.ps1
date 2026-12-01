# Build trên Windows:  powershell -ExecutionPolicy Bypass -File build.ps1 0.1.0
param([string]$Version = "0.1.0")
$ErrorActionPreference = "Stop"
# pwsh 7.3+: lệnh ngoài trả mã lỗi cũng dừng. Bản cũ không hiểu biến này nên vẫn kiểm $LASTEXITCODE sau từng lệnh.
$PSNativeCommandUseErrorActionPreference = $true
function Dung-NeuLoi { if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }

uv sync --locked --all-groups
Dung-NeuLoi
uv run pytest -q
Dung-NeuLoi

# Tải Chromium vào trong gói playwright để PyInstaller mang theo; máy dùng không cần cài trình duyệt.
$env:PLAYWRIGHT_BROWSERS_PATH = "0"
uv run playwright install chromium
Dung-NeuLoi

# --onedir: khởi động nhanh, ít bị antivirus báo nhầm.
# --collect-all playwright: kèm driver Node và Chromium vừa tải.
uv run pyinstaller --noconfirm --clean --onedir --windowed `
  --name NhapPhieuMPLIS `
  --paths src `
  --add-data "config;config" `
  --add-data "assets;assets" `
  --icon assets\icon\NhapPhieuMPLIS.ico `
  --collect-all playwright `
  --collect-submodules keyring.backends `
  run_app.py
Dung-NeuLoi

iscc /DAppVersion=$Version installer\setup.iss
Dung-NeuLoi
Write-Host "Xong: installer\Output\NhapPhieuMPLIS-Setup-$Version.exe"

@echo off
cd /d "%~dp0"
python -m pip install -U -r requirements.txt pyinstaller==6.22.3 || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "YT-Downloader" --icon icon.ico ^
  --add-data "icon.ico;." --add-data "icon.png;." ^
  --collect-data customtkinter ^
  --hidden-import yt_dlp_ejs --collect-data yt_dlp_ejs ^
  yt_downloader.py || exit /b 1
echo.
echo Done: dist\YT-Downloader.exe

Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe artwork.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:rav.ico /out:rav.exe Launcher.cs
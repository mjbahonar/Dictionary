# Makes "Dictionary" shortcuts with the app's icon: one in this folder and one in the Start menu.
# Run it through "Add to Start menu.bat". After moving this folder, run it again.
$ErrorActionPreference = 'Stop'
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
& $python -c "import bs4"
if ($LASTEXITCODE -ne 0) { throw "First run: pip install -r requirements.txt" }

$shell = New-Object -ComObject WScript.Shell
foreach ($folder in $PSScriptRoot, [Environment]::GetFolderPath('Programs')) {
    $path = Join-Path $folder 'Dictionary.lnk'
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $python
    $link.Arguments = '"' + (Join-Path $PSScriptRoot 'main.py') + '"'
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = (Join-Path $PSScriptRoot 'dictionary\dictionary.ico') + ',0'
    $link.Description = 'Offline dictionary'
    $link.WindowStyle = 7  # The console window starts minimized; closing it closes the dictionary.
    $link.Save()
    Write-Host "Made: $path"
}

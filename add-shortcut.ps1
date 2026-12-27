# Makes "Dictionary" shortcuts with the app's icon: in this folder and in the Start menu, or only in -Folder.
# -Remove takes it away again. "Add to Start menu.bat" and the page's Settings run it.
# After moving this folder, run it again.
param([string]$Folder = '', [string]$Python = '', [switch]$Remove)
$ErrorActionPreference = 'Stop'
trap { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }
if (-not $Python) { $Python = (Get-Command python -CommandType Application | Select-Object -First 1).Source }
$main = Join-Path $PSScriptRoot 'main.py'
$folders = if ($Folder) { @($Folder) } else { @($PSScriptRoot, [Environment]::GetFolderPath('Programs')) }

$shell = New-Object -ComObject WScript.Shell
foreach ($place in $folders) {
    $path = Join-Path $place 'Dictionary.lnk'
    if ((Test-Path -LiteralPath $path) -and ($shell.CreateShortcut($path).Arguments -notlike '*main.py"')) {
        throw "Another program's shortcut has this name: $path"
    }
    if ($Remove) {
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path; Write-Host "Removed: $path" }
        continue
    }
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $Python
    $link.Arguments = '"' + $main + '"'
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = (Join-Path $PSScriptRoot 'dictionary\dictionary.ico') + ',0'
    $link.Description = 'Offline dictionary'
    $link.WindowStyle = 7  # The console window starts minimized; closing it closes the dictionary.
    $link.Save()
    Write-Host "Made: $path"
}

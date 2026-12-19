# Optional integration for a closed Blueprint-only copy of the A3PS project.
[CmdletBinding(SupportsShouldProcess=$true,ConfirmImpact='High')]
param([Parameter(Mandatory=$true)][string]$ProjectDir)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $ProjectDir).Path
$src=Join-Path $PSScriptRoot 'A3PS'
$project=Join-Path $root 'A3PS.uproject'
$engine=Join-Path $root 'Config/DefaultEngine.ini'
$game=Join-Path $root 'Config/DefaultGame.ini'
foreach ($f in @($project,$engine,$game,(Join-Path $root 'Content/IS/Level/LV_AIAgentStudio.umap'))){
 if (!(Test-Path -LiteralPath $f -PathType Leaf)){throw "Missing $f"}
}
$desc=Get-Content -Raw -LiteralPath $project | ConvertFrom-Json
if ($desc.EngineAssociation -ne '5.8' -or $desc.Modules -or (Test-Path -LiteralPath "$root/Source") -or (Test-Path -LiteralPath "$root/Binaries")){throw "Requires Blueprint-only A3PS 5.8 without Source or Binaries. No changes made."}
$cfg=[IO.File]::ReadAllText($engine)
$gameCfg=[IO.File]::ReadAllText($game)
$section='[/Script/EngineSettings.GameMapsSettings]'
if (!$cfg.Contains($section) -or $cfg -match 'GameModeMapPrefixes=.*LV_AIAgentStudio'){throw "Check existing map rules before merging."}
if (Get-Process -Name UnrealEditor -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowTitle -like '*A3PS*'}){throw 'Save and close the A3PS editor before integration.'}
if (!$PSCmdlet.ShouldProcess($root,'Back up settings and add the A3PS C++ runtime for LV_AIAgentStudio')){return}
$backup=Join-Path $root ('Saved/A3PS-Backup-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
Copy-Item -LiteralPath $engine,$game,$project -Destination $backup
Write-Output "Original project and config files backed up to $backup"
$desc | Add-Member -MemberType NoteProperty -Name Modules -Value @([pscustomobject]@{Name='A3PS';Type='Runtime';LoadingPhase='Default'})
$cfg=$cfg.Replace($section,($section + "`r`n" + '+GameModeMapPrefixes=(Name="LV_AIAgentStudio",GameMode="/Script/A3PS.StudioMode")'))
$gameCfg+="`r`n[/Script/UnrealEd.ProjectPackagingSettings]`r`n"
$gameCfg+='+DirectoriesToAlwaysCook=(Path="/Engine/BasicShapes")'+"`r`n"+'+DirectoriesToAlwaysCook=(Path="/Game/IS")'+"`r`n"
Copy-Item -LiteralPath "$src/Source","$src/Binaries" -Destination $root -Recurse
$utf=New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($engine,$cfg,$utf)
[IO.File]::WriteAllText($game,$gameCfg,$utf)
[IO.File]::WriteAllText($project,($desc|ConvertTo-Json -Depth 25),$utf)
Write-Output "Open A3PS, load /Game/IS/Level/LV_AIAgentStudio and press Play."


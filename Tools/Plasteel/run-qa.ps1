param(
    [string]$BaselineQa = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-holosignboard-20261111\qa',
    [string]$WorkDir = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-plasteel-20261115\qa'
)
$ErrorActionPreference = 'Stop'
$allowed = [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-plasteel-20261115\')
$WorkDir = [IO.Path]::GetFullPath($WorkDir)
if (!$WorkDir.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw "WorkDir must be under $allowed" }
New-Item -ItemType Directory -Force $WorkDir | Out-Null
$baseline = @(& pwsh -NoProfile -File (Join-Path $PSScriptRoot '..\Changfen\run-qa.ps1') -BaselineQa $BaselineQa -WorkDir $WorkDir 2>&1)
$baseline | Set-Content (Join-Path $WorkDir 'baseline.log') -Encoding utf8
if ($LASTEXITCODE -ne 0) { $baseline | Write-Output; throw 'Changfen baseline failed' }
$oldPass = @($baseline | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
if ($oldPass.Count -ne 1273) { throw "Expected 1273 baseline checks, got $($oldPass.Count)" }
Write-Output 'Baseline: all 1,273 existing checks passed.'
$project = Join-Path $WorkDir 'QA.csproj'
$text = Get-Content $project -Raw
$refs = '<Compile Include="' + (Join-Path $PSScriptRoot 'Plasteel.cs') + '" />' +
    '<Reference Include="Fortified"><HintPath>A:\SteamLibrary\steamapps\workshop\content\294100\3498575851\1.7\Assemblies\Fortified.dll</HintPath></Reference>' +
    '<Reference Include="UFRecipes"><HintPath>A:\SteamLibrary\steamapps\workshop\content\294100\3651799915\1.7\Assemblies\UFRecipes.dll</HintPath></Reference>' +
    '<Reference Include="Milira"><HintPath>A:\SteamLibrary\steamapps\workshop\content\294100\3256974620\1.6\Assemblies\Milira.dll</HintPath></Reference>' +
    '<Reference Include="0MultiplayerAPI"><HintPath>A:\SteamLibrary\steamapps\workshop\content\294100\3498575851\1.7\Assemblies\0MultiplayerAPI.dll</HintPath></Reference>'
$text = $text.Replace('<ItemGroup>', '<ItemGroup>' + $refs)
Set-Content $project $text -Encoding utf8
$program = Join-Path $WorkDir 'Program.cs'
$text = (Get-Content $program -Raw).Replace('        Console.WriteLine("QA passed:', "        TestPlasteel();`n        Console.WriteLine(`"QA passed:")
Set-Content $program $text -Encoding utf8
$env:EXPERIMENT_QA_CASE = 'all'
$env:REPROGRAM_QA_CASE = 'all'
$env:SHOP_QA_CASE = 'all'
$result = @(dotnet run --project $project -c Release -warnaserror 2>&1)
$exit = $LASTEXITCODE
$result | Set-Content (Join-Path $WorkDir 'plasteel.log') -Encoding utf8
$result | Write-Output
if ($exit -ne 0) { throw 'Plasteel QA failed' }
$allPass = @($result | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
for ($i = 0; $i -lt $oldPass.Count; $i++) {
    if ($allPass[$i] -cne $oldPass[$i]) { throw "Baseline order/text changed at check $($i + 1)" }
}
if ($allPass.Count -lt 1648) { throw 'Original 1,648-check suite is incomplete' }
$original = [Text.Encoding]::UTF8.GetBytes(($allPass[0..1647] -join "`n"))
$digest = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($original))
if ($digest -cne '28CD9B1BF254CB9CB488A2DDAD51113F8A4B422D35732B73B4B5B35F7108A5EF') {
    throw 'Original 1,648-check order or assertion text changed'
}
Write-Output "QA TOTAL: $($allPass.Count) PASS (1648 unchanged baseline + $($allPass.Count - 1648) legacy-save checks)."

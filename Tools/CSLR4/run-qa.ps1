param(
    [string]$BaselineQa = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-holosignboard-20261111\qa',
    [string]$WorkDir = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-cslr4-20261201\qa',
    [switch]$Standalone,
    [switch]$SkipModBuild
)
$ErrorActionPreference = 'Stop'
$allowedRoots = @(
    [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-cslr4-20261201\'),
    [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-matte-opt\')
)
$WorkDir = [IO.Path]::GetFullPath($WorkDir)
if (!($allowedRoots | Where-Object { $WorkDir.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) })) {
    throw "WorkDir must be under $($allowedRoots -join ' or ')"
}
New-Item -ItemType Directory -Force $WorkDir | Out-Null
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
if (!$SkipModBuild) {
    dotnet build (Join-Path $root 'Source\AyameICCT\AyameICCT.csproj') -c Release -warnaserror
    if ($LASTEXITCODE -ne 0) { throw 'Mod Release build failed' }
}
$project = Join-Path $WorkDir 'QA.csproj'
$oldPass = @()
if (!$Standalone) {
    if (!(Test-Path (Join-Path $BaselineQa 'QA.csproj'))) {
        Write-Warning "Historical 1,912-check source project is missing: $BaselineQa. Falling back to the independent CS/LR4 suite; no historical-baseline claim will be made."
        $Standalone = $true
    }
}
if (!$Standalone) {
    # Keep the original Plasteel files untouched. Only this temporary QA copy learns the new optional loadAfter entry.
    $tempTools = Join-Path $WorkDir 'baseline-tools\Plasteel'
    New-Item -ItemType Directory -Force $tempTools | Out-Null
    Copy-Item (Join-Path $PSScriptRoot '..\Plasteel\Plasteel.cs') $tempTools -Force
    $plasteelSource = Join-Path $tempTools 'Plasteel.cs'
    $text = Get-Content $plasteelSource -Raw
    $text = $text.Replace('"Ancot.MiliraRace" }),', '"Ancot.MiliraRace", "IssacZhuang.MuzzleFlash" }),')
    Set-Content $plasteelSource $text -Encoding utf8
    $plasteelRunner = Join-Path $tempTools 'run-qa.ps1'
    Copy-Item (Join-Path $PSScriptRoot '..\Plasteel\run-qa.ps1') $plasteelRunner -Force
    $text = Get-Content $plasteelRunner -Raw
    $text = $text.Replace("Join-Path `$PSScriptRoot '..\Changfen\run-qa.ps1'", "'" + (Join-Path $root 'Tools\Changfen\run-qa.ps1') + "'")
    $text = $text.Replace('starcct-plasteel-20261115', 'starcct-cslr4-20261201')
    Set-Content $plasteelRunner $text -Encoding utf8
    $baseline = @(& pwsh -NoProfile -File $plasteelRunner -BaselineQa $BaselineQa -WorkDir $WorkDir 2>&1)
    $baseline | Set-Content (Join-Path $WorkDir 'baseline.log') -Encoding utf8
    if ($LASTEXITCODE -ne 0) { $baseline | Write-Output; throw 'Plasteel 1,912-check baseline failed' }
    $oldPass = @($baseline | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
    if ($oldPass.Count -ne 1912) { throw "Expected 1912 baseline checks, got $($oldPass.Count)" }
    Write-Output 'Baseline: all 1,912 existing checks passed in original order and text.'
    $text = Get-Content $project -Raw
    $refs = '<PropertyGroup><DefineConstants>$(DefineConstants);BASELINE_QA</DefineConstants></PropertyGroup>' +
        '<ItemGroup><Compile Include="' + (Join-Path $PSScriptRoot 'CSLR4.cs') + '" /></ItemGroup>'
    $text = $text.Replace('<ItemGroup>', $refs + '<ItemGroup>')
    Set-Content $project $text -Encoding utf8
    $program = Join-Path $WorkDir 'Program.cs'
    $text = (Get-Content $program -Raw).Replace('        Console.WriteLine("QA passed:', "        TestCSLR4();`n        Console.WriteLine(`"QA passed:")
    Set-Content $program $text -Encoding utf8
    $env:EXPERIMENT_QA_CASE = 'all'
    $env:REPROGRAM_QA_CASE = 'all'
    $env:SHOP_QA_CASE = 'all'
    $result = @(dotnet run --project $project -c Release -warnaserror 2>&1)
    $exit = $LASTEXITCODE
}
else {
    $game = 'A:\SteamLibrary\steamapps\common\RimWorld'
    $harmony = 'A:\SteamLibrary\steamapps\workshop\content\294100\2009463077\1.7\Assemblies\0Harmony.dll'
    $cecil = 'C:\Users\A1337\.nuget\packages\mono.cecil\0.11.6\lib\netstandard2.0\Mono.Cecil.dll'
    $cs = @'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <Nullable>disable</Nullable>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <GenerateDependencyFile>false</GenerateDependencyFile>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="__CS__" />
    <Reference Include="Assembly-CSharp"><HintPath>__GAME__\Assembly-CSharp.dll</HintPath></Reference>
    <Reference Include="UnityStubs"><HintPath>__GAME__\UnityStubs.dll</HintPath></Reference>
    <Reference Include="Waylith"><HintPath>__GAME__\Waylith.dll</HintPath></Reference>
    <Reference Include="0Harmony"><HintPath>__HARMONY__</HintPath></Reference>
    <Reference Include="AyameICCT"><HintPath>__MOD__</HintPath></Reference>
    <Reference Include="Mono.Cecil"><HintPath>__CECIL__</HintPath></Reference>
  </ItemGroup>
</Project>
'@
    $cs = $cs.Replace('__CS__', (Join-Path $PSScriptRoot 'CSLR4.cs')).Replace('__GAME__', $game).Replace('__HARMONY__', $harmony).Replace('__MOD__', (Join-Path $root 'Assemblies\AyameICCT.dll')).Replace('__CECIL__', $cecil)
    Set-Content $project $cs -Encoding utf8
    $build = @(dotnet build $project -c Release -warnaserror -nr:false /p:UseSharedCompilation=false 2>&1)
    $build | Set-Content (Join-Path $WorkDir 'standalone-build.log') -Encoding utf8
    if ($LASTEXITCODE -ne 0) { $build | Write-Output; throw 'Standalone CS/LR4 QA build failed' }
    $output = Join-Path $WorkDir 'bin\Release\net10.0'
    # The game's private runtime host must not shadow the installed .NET 10 shared framework.
    Copy-Item (Join-Path $game '*.dll') $output -Exclude 'hostfxr.dll', 'hostpolicy.dll', 'coreclr.dll', 'clrjit.dll' -Force
    Add-Type -Path $cecil
    $reader = New-Object Mono.Cecil.ReaderParameters
    $reader.ReadWrite = $true
    $resolver = New-Object Mono.Cecil.DefaultAssemblyResolver
    $resolver.AddSearchDirectory($output)
    $resolver.AddSearchDirectory($game)
    $reader.AssemblyResolver = $resolver
    $gameCopy = Join-Path $output 'Assembly-CSharp.dll'
    $assembly = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($gameCopy, $reader)
    try {
        foreach ($name in 'Verse.ModsConfig', 'Verse.ModLister') {
            $type = $assembly.MainModule.GetType($name)
            $cctor = $type.Methods | Where-Object { $_.IsConstructor -and $_.IsStatic } | Select-Object -First 1
            if ($null -ne $cctor) {
                $cctor.Body.Instructions.Clear()
                $cctor.Body.ExceptionHandlers.Clear()
                $cctor.Body.Variables.Clear()
                $cctor.Body.Instructions.Add([Mono.Cecil.Cil.Instruction]::Create([Mono.Cecil.Cil.OpCodes]::Ret))
            }
        }
        $assembly.Write($gameCopy + '.patched')
    }
    finally {
        $assembly.Dispose()
    }
    Move-Item ($gameCopy + '.patched') $gameCopy -Force
    $result = @(dotnet (Join-Path $output 'QA.dll') 2>&1)
    $exit = $LASTEXITCODE
    Write-Output 'Standalone: independent CS/LR4 checks only; historical baseline not executed.'
}
$result | Set-Content (Join-Path $WorkDir 'cslr4.log') -Encoding utf8
$result | Write-Output
if ($exit -ne 0) { throw 'CS/LR4 QA failed' }
$allPass = @($result | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
for ($i = 0; $i -lt $oldPass.Count; $i++) {
    if ($allPass[$i] -cne $oldPass[$i]) { throw "Baseline order/text changed at check $($i + 1)" }
}
$python = @'
from pathlib import Path
from PIL import Image
import hashlib
root = Path(r"G:\dev\starcct")
cases = [
    (root / "Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png", (512, 512), "9BA28CCC007D24587E0D69BB495D841AA8A51518CA3C924647CD00F6FA566126"),
    (root / "Textures/UI/Icons/CSLR4_Mode_Scout.png", (256, 256), "7AD1F94FBE55EAB963F695DF3784C681A3EDB0238E09813F3BD7CBAC7E609FC8"),
    (root / "Textures/UI/Icons/CSLR4_Mode_Precision.png", (256, 256), "1272B8DAD8251BAC15458338B8F2578F8B4917DDD9BC7C258F0D287CC9BB0CCB"),
]
for path, size, expected in cases:
    assert path.is_file(), path
    im = Image.open(path)
    assert im.size == size and im.mode == "RGBA", (path, im.size, im.mode)
    print(f"PASS: cslr4 texture {path.name} is {size[0]}x{size[1]} RGBA")
    pixels = list(im.getdata())
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if a == 0), path
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if 0 < a < 255), path
    print(f"PASS: cslr4 texture {path.name} transparent and antialiased edge pixels are black-matted")
    digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    assert digest == expected, (path, digest)
    print(f"PASS: cslr4 texture {path.name} SHA256 {digest}")
'@
$textureResult = @(& py -3.15 -c $python 2>&1)
$textureResult | Set-Content (Join-Path $WorkDir 'textures.log') -Encoding utf8
$textureResult | Write-Output
if ($LASTEXITCODE -ne 0) { throw 'CS/LR4 texture QA failed' }
$texturePass = @($textureResult | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
if ($texturePass.Count -ne 9) { throw "Expected 9 texture checks, got $($texturePass.Count)" }
$total = $allPass.Count + $texturePass.Count
if (!$Standalone) {
    Write-Output "QA TOTAL: $total PASS (1912 unchanged baseline + $($total - 1912) CS/LR4 checks)."
}
else {
    Write-Output "QA TOTAL: $total PASS (standalone CS/LR4 checks; no historical-baseline claim)."
}

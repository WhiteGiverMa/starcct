param(
    [string]$WorkDir = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-lingxingbr\qa',
    [switch]$SkipModBuild
)
$ErrorActionPreference = 'Stop'
$allowed = [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-lingxingbr\')
$WorkDir = [IO.Path]::GetFullPath($WorkDir)
if (!$WorkDir.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw "WorkDir must be under $allowed" }
New-Item -ItemType Directory -Force $WorkDir | Out-Null
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
if (!$SkipModBuild) {
    dotnet build (Join-Path $root 'Source\AyameICCT\AyameICCT.csproj') -c Release -warnaserror -nr:false /p:UseSharedCompilation=false
    if ($LASTEXITCODE -ne 0) { throw 'Mod Release build failed' }
}

$game = 'A:\SteamLibrary\steamapps\common\RimWorld'
$harmony = 'A:\SteamLibrary\steamapps\workshop\content\294100\2009463077\1.7\Assemblies\0Harmony.dll'
$cecil = 'C:\Users\A1337\.nuget\packages\mono.cecil\0.11.6\lib\netstandard2.0\Mono.Cecil.dll'
$project = Join-Path $WorkDir 'QA.csproj'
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
$cs = $cs.Replace('__CS__', (Join-Path $PSScriptRoot 'LingxingBR.cs')).Replace('__GAME__', $game).Replace('__HARMONY__', $harmony).Replace('__MOD__', (Join-Path $root 'Assemblies\AyameICCT.dll')).Replace('__CECIL__', $cecil)
Set-Content $project $cs -Encoding utf8
$build = @(dotnet build $project -c Release -warnaserror -nr:false /p:UseSharedCompilation=false 2>&1)
$build | Set-Content (Join-Path $WorkDir 'standalone-build.log') -Encoding utf8
if ($LASTEXITCODE -ne 0) { $build | Write-Output; throw 'Standalone LingxingBR QA build failed' }

$output = Join-Path $WorkDir 'bin\Release\net10.0'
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
$result | Set-Content (Join-Path $WorkDir 'lingxingbr.log') -Encoding utf8
$result | Write-Output
if ($exit -ne 0) { throw 'LingxingBR C# QA failed' }
$csharpPass = @($result | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
Write-Output "Standalone C# checks: $($csharpPass.Count) PASS."

$python = @'
from pathlib import Path
import hashlib
import xml.etree.ElementTree as ET
from PIL import Image
import numpy as np

root = Path(r"G:\dev\starcct")
cases = [
    (root / "Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png", (512, 512), "E95C0FE78D71712CAE804BF93CA47A32D1E607D78DA30C1576C30B3086EA53F2"),
    (root / "Textures/UI/Icons/LingxingBR_Mode_Semi.png", (256, 256), "26BDBC67AF4278C9B0B4A5C7FC55F8051D476E63B312568FDE18DFD677ADB10F"),
]
for path, size, expected in cases:
    assert path.is_file(), path
    im = Image.open(path)
    assert im.size == size and im.mode == "RGBA", (path, im.size, im.mode)
    print(f"PASS: lingxingbr texture {path.name} is {size[0]}x{size[1]} RGBA")
    pixels = list(im.getdata())
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if a == 0), path
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if 0 < a < 255), path
    print(f"PASS: lingxingbr texture {path.name} transparent and antialiased edge pixels are black-matted")
    digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    assert digest == expected, (path, digest)
    print(f"PASS: lingxingbr texture {path.name} SHA256 {digest}")

def get_draw_size(xml_rel, def_name):
    tree = ET.parse(root / xml_rel)
    for td in tree.findall(".//ThingDef"):
        if td.findtext("defName") == def_name:
            return float(td.findtext("graphicData/drawSize"))
    raise AssertionError(f"Missing {def_name} in {xml_rel}")

def get_bbox_w_ratio(tex_rel):
    im = Image.open(root / tex_rel).convert("RGBA")
    arr = np.array(im)
    xs = np.where(arr[..., 3] > 0)[1]
    return (int(xs.max()) - int(xs.min()) + 1) / im.size[0]

ds_lx = get_draw_size("Defs/ThingDefs/AyameICCT_Weapons_LingxingBR.xml", "AyameICCT_LingxingBR")
ds_cs = get_draw_size("Defs/ThingDefs/AyameICCT_Weapons_CSLR4.xml", "AyameICCT_CSLR4_SniperRifle")
eff_lx = ds_lx * get_bbox_w_ratio("Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png")
eff_cs = ds_cs * get_bbox_w_ratio("Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png")
ratio = eff_lx / eff_cs
target_ratio = 745.0 / 1100.0
assert abs(ratio - target_ratio) <= 0.015, (ratio, target_ratio)
print(f"PASS: effective rendered length ratio LingxingBR ({eff_lx:.4f}c) / CSLR4 ({eff_cs:.4f}c) = {ratio:.4f} within 1.5% of real QBZ-95/CSLR4 ({target_ratio:.4f})")
'@
$textureResult = @(& py -3.15 -c $python 2>&1)
$textureResult | Set-Content (Join-Path $WorkDir 'textures.log') -Encoding utf8
$textureResult | Write-Output
if ($LASTEXITCODE -ne 0) { throw 'LingxingBR texture/scale QA failed' }
$texturePass = @($textureResult | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
if ($texturePass.Count -ne 7) { throw "Expected 7 texture/scale checks, got $($texturePass.Count)" }
Write-Output "LINGXINGBR QA TOTAL: $($csharpPass.Count + $texturePass.Count) PASS ($($csharpPass.Count) C# + $($texturePass.Count) texture/scale)."

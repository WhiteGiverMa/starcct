param(
    [string]$WorkDir = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-redgun105mm\qa'
)
$ErrorActionPreference = 'Stop'
$allowed = [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-redgun105mm\')
$WorkDir = [IO.Path]::GetFullPath($WorkDir)
if (!$WorkDir.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw "WorkDir must be under $allowed" }
New-Item -ItemType Directory -Force $WorkDir | Out-Null
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
dotnet build (Join-Path $root 'Source\AyameICCT\AyameICCT.csproj') -c Release -warnaserror -nr:false /p:UseSharedCompilation=false
if ($LASTEXITCODE -ne 0) { throw 'Mod Release build failed' }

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
$cs = $cs.Replace('__CS__', (Join-Path $PSScriptRoot 'RedGun105mm.cs')).Replace('__GAME__', $game).Replace('__HARMONY__', $harmony).Replace('__MOD__', (Join-Path $root 'Assemblies\AyameICCT.dll')).Replace('__CECIL__', $cecil)
Set-Content $project $cs -Encoding utf8
$build = @(dotnet build $project -c Release -warnaserror -nr:false /p:UseSharedCompilation=false 2>&1)
$build | Set-Content (Join-Path $WorkDir 'standalone-build.log') -Encoding utf8
if ($LASTEXITCODE -ne 0) { $build | Write-Output; throw 'Standalone Red Cannon QA build failed' }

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
$result | Set-Content (Join-Path $WorkDir 'redgun.log') -Encoding utf8
$result | Write-Output
if ($exit -ne 0) { throw 'Red Cannon QA failed' }
$csharpPass = @($result | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
Write-Output "Standalone C# checks: $($csharpPass.Count) PASS."

$python = @'
from pathlib import Path
from PIL import Image
import hashlib
root = Path(r"G:\dev\starcct")
cases = [
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_BlackIron.png", (1024, 1024), "5E7D1A35CF569F9C544865EE1A9EF65CE3A1D97C0BF7D8568D648FAB51355F77"),
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_GreenCamo.png", (1024, 1024), "EC27F26C4BD78F43C6B96C151BE421B37354F4582F0323148310095F4CB39FE4"),
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo.png", (1024, 1024), "F4DE8EB6414318EC595B60E984063A5298C22D5B2CB89BE2384F6AC6EDAEFE8F"),
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_BlackIron_NoEmblem.png", (1024, 1024), "BC683442298698EA7F6896B4867C141FCE0DB7C501E1E722A4A40BDF5AF3CDB0"),
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_GreenCamo_NoEmblem.png", (1024, 1024), "0FBC03BE46A2EAEF2BCC10F2A2B6DBF9BBCA5250B5BADE53A4C0F1FFBC3E54E5"),
    (root / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo_NoEmblem.png", (1024, 1024), "88B9B04C690F484C1FDC78C616126A6A2B70A30845657C4CD0B48F78D06BC369"),
    (root / "Textures/UI/Icons/RedGun_Ammo_HEAT.png", (256, 256), "FFCD152566A287676A6A11CA852799243664A4F08E6D202476C040115A627726"),
    (root / "Textures/UI/Icons/RedGun_Ammo_HE.png", (256, 256), "559DDEF58179AF08CB46EB59A839CF0561CDEE453B7DD01D7363B26893F17966"),
    (root / "Textures/UI/Icons/RedGun_Emblem_None.png", (256, 256), "6D5D6390BF01349A5C9C0976139BC919B176AA9FF6F48E16D3B039677B5A216E"),
    (root / "Textures/UI/Icons/RedGun_Emblem_RedStar.png", (256, 256), "B8D370FE46B1E83B15189F2E2DCB02C8B816EA69816D1EB63B36902698A555FA"),
    (root / "Textures/UI/Icons/RedGun_Style_BlackIron.png", (256, 256), "DE2BCBD4EB4CD9D43EEC6AEFF22233B357E2BE16E9EACA3D68FA6DAD58E37F52"),
    (root / "Textures/UI/Icons/RedGun_Style_GreenCamo.png", (256, 256), "B65CB442E5437F7D6C69ED3A9039189B03CA86CF69800768E32F1A2D74F5C5E9"),
    (root / "Textures/UI/Icons/RedGun_Style_ParadeCamo.png", (256, 256), "8079503F75BEDCA3FF5322D4EED837F18E7EB08BF0F3B2AAA657AE2592DB8B93"),
]
for path, size, expected in cases:
    assert path.is_file(), path
    im = Image.open(path)
    assert im.size == size and im.mode == "RGBA", (path, im.size, im.mode)
    print(f"PASS: redgun texture {path.name} is {size[0]}x{size[1]} RGBA")
    pixels = list(im.getdata())
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if a == 0), path
    assert all(r == 0 and g == 0 and b == 0 for r, g, b, a in pixels if 0 < a < 255), path
    print(f"PASS: redgun texture {path.name} transparent and antialiased edge pixels are black-matted")
    digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    assert digest == expected, (path, digest)
    print(f"PASS: redgun texture {path.name} SHA256 {digest}")

for paint in ("BlackIron", "GreenCamo", "ParadeCamo"):
    emblem = Image.open(root / f"Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_{paint}.png").convert("RGBA")
    plain = Image.open(root / f"Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_{paint}_NoEmblem.png").convert("RGBA")
    points = []
    for y in range(1024):
        for x in range(1024):
            a = emblem.getpixel((x, y))
            b = plain.getpixel((x, y))
            if max(abs(a[i] - b[i]) for i in range(4)) > 8:
                points.append((x, y))
    assert points, paint
    cx = sum(x for x, y in points) / len(points)
    cy_image = sum(y for x, y in points) / len(points)
    cy_unity = 1023 - cy_image
    assert abs(cx - 304) <= 1 and abs(cy_unity - 517) <= 1, (paint, cx, cy_unity)
    print(f"PASS: redgun texture {paint} red-star centroid converts to Unity ({cx:.2f},{cy_unity:.2f}) within 1px of (304,517)")
'@
$textureResult = @(& py -3.15 -c $python 2>&1)
$textureResult | Set-Content (Join-Path $WorkDir 'textures.log') -Encoding utf8
$textureResult | Write-Output
if ($LASTEXITCODE -ne 0) { throw 'Red Cannon texture QA failed' }
$texturePass = @($textureResult | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
if ($texturePass.Count -ne 42) { throw "Expected 42 texture checks, got $($texturePass.Count)" }
Write-Output "REDGUN QA TOTAL: $($csharpPass.Count + $texturePass.Count) PASS ($($csharpPass.Count) C# + $($texturePass.Count) texture)."

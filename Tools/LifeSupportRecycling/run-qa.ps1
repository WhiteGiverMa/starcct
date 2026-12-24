param(
    [string]$WorkDir = 'C:\Users\A1337\AppData\Local\Temp\opencode\starcct-lifesupport\qa'
)
$ErrorActionPreference = 'Stop'
$allowed = [IO.Path]::GetFullPath('C:\Users\A1337\AppData\Local\Temp\opencode\starcct-lifesupport\')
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
$cs = $cs.Replace('__CS__', (Join-Path $PSScriptRoot 'LifeSupportRecycling.cs')).Replace('__GAME__', $game).Replace('__HARMONY__', $harmony).Replace('__MOD__', (Join-Path $root 'Assemblies\AyameICCT.dll')).Replace('__CECIL__', $cecil)
Set-Content $project $cs -Encoding utf8
$build = @(dotnet build $project -c Release -warnaserror -nr:false /p:UseSharedCompilation=false 2>&1)
$build | Set-Content (Join-Path $WorkDir 'standalone-build.log') -Encoding utf8
if ($LASTEXITCODE -ne 0) { $build | Write-Output; throw 'Standalone LifeSupportRecycling QA build failed' }

$output = Join-Path $WorkDir 'bin\Release\net10.0'
Copy-Item (Join-Path $game '*.dll') $output -Exclude 'hostfxr.dll', 'hostpolicy.dll', 'coreclr.dll', 'clrjit.dll' -Force
Copy-Item (Join-Path $root 'Assemblies\AyameICCT.dll') $output -Force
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
    foreach ($name in 'Verse.ModsConfig', 'Verse.ModLister', 'Verse.WorldComponent_GravshipController') {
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
$result = @(dotnet (Join-Path $output 'QA.dll') $root $WorkDir 2>&1)
$exit = $LASTEXITCODE
$result | Set-Content (Join-Path $WorkDir 'lifesupport.log') -Encoding utf8
$result | Write-Output
if ($exit -ne 0) { throw 'LifeSupportRecycling QA failed' }
$csharpPass = @($result | ForEach-Object { "$_" } | Where-Object { $_.StartsWith('PASS: ') })
Write-Output "LIFE SUPPORT RECYCLING QA TOTAL: $($csharpPass.Count) PASS."

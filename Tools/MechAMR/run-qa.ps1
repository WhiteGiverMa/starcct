$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$passCount = 0

function Assert-Check([bool]$Condition, [string]$Message) {
    if (-not $Condition) {
        throw "FAIL: $Message"
    }
    $script:passCount++
    Write-Output "PASS: $Message"
}

function Assert-Num([string]$ActualText, [double]$Expected, [string]$Message) {
    $val = [double]::Parse($ActualText.Trim(), [System.Globalization.CultureInfo]::InvariantCulture)
    Assert-Check ([Math]::Abs($val - $Expected) -lt 1e-6) "$Message (expected $Expected, got $val)"
}

# 1. Verify Defs/ThingDefs/AyameICCT_Weapons_MechAMR.xml
$weaponFile = Join-Path $root 'Defs\ThingDefs\AyameICCT_Weapons_MechAMR.xml'
Assert-Check (Test-Path $weaponFile) 'AyameICCT_Weapons_MechAMR.xml exists'
[xml]$wDoc = Get-Content $weaponFile -Raw -Encoding utf8

$bullets = @{}
$weapons = @{}
foreach ($td in $wDoc.SelectNodes('/Defs/ThingDef')) {
    $dn = $td.SelectSingleNode('defName')?.InnerText?.Trim()
    if ([string]::IsNullOrEmpty($dn)) { continue }
    if ($dn -like 'AyameICCT_Bullet_*') {
        $bullets[$dn] = $td
    } else {
        $weapons[$dn] = $td
    }
}

Assert-Check ($bullets.Count -eq 3) "Exactly 3 MechAMR bullet ThingDefs (got $($bullets.Count))"
Assert-Check ($weapons.Count -eq 6) "Exactly 6 MechAMR weapon ThingDefs (got $($weapons.Count))"

$expectedBullets = @{
    'AyameICCT_Bullet_127x108mm' = @{ damage = 28; stop = 4; ap = 0.48 }
    'AyameICCT_Bullet_145x114mm' = @{ damage = 32; stop = 5; ap = 0.52 }
    'AyameICCT_Bullet_20x102mm'  = @{ damage = 38; stop = 6; ap = 0.55 }
}
foreach ($kv in $expectedBullets.GetEnumerator()) {
    $b = $bullets[$kv.Key]
    Assert-Check ($null -ne $b) "Bullet $($kv.Key) exists"
    $proj = $b.SelectSingleNode('projectile')
    Assert-Num $proj.SelectSingleNode('damageAmountBase').InnerText $kv.Value.damage "$($kv.Key) damage"
    Assert-Num $proj.SelectSingleNode('stoppingPower').InnerText $kv.Value.stop "$($kv.Key) stoppingPower"
    Assert-Num $proj.SelectSingleNode('armorPenetrationBase').InnerText $kv.Value.ap "$($kv.Key) armorPenetrationBase"
}

$expectedWeaponSpecs = @(
    @{ def='AyameICCT_MWM_AMR'; mounted=$false; bullet='AyameICCT_Bullet_127x108mm'; mass=14.8; hp=200; cd=1.8; accT=0.40; accS=0.85; accM=0.85; accL=0.85; range=46; warmup=2.2; drawSize=1.90; recoil=0.09375; returnTicks=18; req=$false; work=84000 },
    @{ def='AyameICCT_MWM_AMR_Mounted'; mounted=$true; bullet='AyameICCT_Bullet_127x108mm'; mass=14.8; hp=200; cd=1.8; accT=0.40; accS=0.85; accM=0.85; accL=0.85; range=46; warmup=2.2; drawSize=1.90; recoil=0.09375; returnTicks=18; req=$false; work=84000 },
    @{ def='AyameICCT_MWH_HeavyAMR'; mounted=$false; bullet='AyameICCT_Bullet_145x114mm'; mass=18.9; hp=200; cd=1.9; accT=0.38; accS=0.89; accM=0.89; accL=0.89; range=48; warmup=2.4; drawSize=2.10; recoil=0.109375; returnTicks=20; req=$true; minBody=1.1; minMov=1.10; minMan=1.10; work=90000 },
    @{ def='AyameICCT_MWH_HeavyAMR_Mounted'; mounted=$true; bullet='AyameICCT_Bullet_145x114mm'; mass=18.9; hp=200; cd=1.9; accT=0.38; accS=0.89; accM=0.89; accL=0.89; range=48; warmup=2.4; drawSize=2.10; recoil=0.109375; returnTicks=20; req=$true; minBody=1.1; minMov=1.10; minMan=1.10; work=90000 },
    @{ def='AyameICCT_MWSAC_Autocannon'; mounted=$false; bullet='AyameICCT_Bullet_20x102mm'; mass=22; hp=200; cd=2.0; accT=0.36; accS=0.93; accM=0.93; accL=0.93; range=50; warmup=2.8; drawSize=2.30; recoil=0.1171875; returnTicks=24; req=$true; minBody=1.4; minMov=1.25; minMan=1.25; work=102000 },
    @{ def='AyameICCT_MWSAC_Autocannon_Mounted'; mounted=$true; bullet='AyameICCT_Bullet_20x102mm'; mass=22; hp=200; cd=2.0; accT=0.36; accS=0.93; accM=0.93; accL=0.93; range=50; warmup=2.8; drawSize=2.30; recoil=0.1171875; returnTicks=24; req=$true; minBody=1.4; minMov=1.25; minMan=1.25; work=102000 }
)

foreach ($spec in $expectedWeaponSpecs) {
    $dn = $spec.def
    $td = $weapons[$dn]
    Assert-Check ($null -ne $td) "Weapon $dn exists"
    $sb = $td.SelectSingleNode('statBases')
    Assert-Num $sb.SelectSingleNode('Mass').InnerText $spec.mass "$dn Mass"
    Assert-Num $sb.SelectSingleNode('MaxHitPoints').InnerText $spec.hp "$dn MaxHitPoints"
    Assert-Num $sb.SelectSingleNode('RangedWeapon_Cooldown').InnerText $spec.cd "$dn Cooldown"
    Assert-Num $sb.SelectSingleNode('AccuracyTouch').InnerText $spec.accT "$dn AccuracyTouch"
    Assert-Num $sb.SelectSingleNode('AccuracyShort').InnerText $spec.accS "$dn AccuracyShort"
    Assert-Num $sb.SelectSingleNode('AccuracyMedium').InnerText $spec.accM "$dn AccuracyMedium"
    Assert-Num $sb.SelectSingleNode('AccuracyLong').InnerText $spec.accL "$dn AccuracyLong"
    if (-not $spec.mounted) {
        Assert-Num $sb.SelectSingleNode('WorkToMake').InnerText $spec.work "$dn WorkToMake"
    }

    $verb = $td.SelectSingleNode('verbs/li')
    Assert-Check ($verb.SelectSingleNode('defaultProjectile').InnerText.Trim() -eq $spec.bullet) "$dn projectile = $($spec.bullet)"
    Assert-Num $verb.SelectSingleNode('range').InnerText $spec.range "$dn range"
    Assert-Num $verb.SelectSingleNode('warmupTime').InnerText $spec.warmup "$dn warmupTime"

    $gd = $td.SelectSingleNode('graphicData')
    Assert-Num $gd.SelectSingleNode('drawSize').InnerText $spec.drawSize "$dn drawSize"

    $recoilComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_LongRecoilBarrel']")
    Assert-Check ($null -ne $recoilComp) "$dn declares CompProperties_LongRecoilBarrel"
    Assert-Num $recoilComp.SelectSingleNode('maxRecoilFraction').InnerText $spec.recoil "$dn maxRecoilFraction"
    Assert-Num $recoilComp.SelectSingleNode('returnTicks').InnerText $spec.returnTicks "$dn returnTicks"

    $poComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_PrecisionOverflow']")
    Assert-Check ($null -ne $poComp) "$dn declares CompProperties_PrecisionOverflow"
    $ifcComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_InformationFireControl']")
    Assert-Check ($null -ne $ifcComp) "$dn declares CompProperties_InformationFireControl"
    $styleComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_WeaponStyleVariants']")
    Assert-Check ($null -ne $styleComp) "$dn declares CompProperties_WeaponStyleVariants"

    $reqComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_EquipmentRequirement']")
    if ($spec.req) {
        Assert-Check ($null -ne $reqComp) "$dn declares CompProperties_EquipmentRequirement"
        Assert-Num $reqComp.SelectSingleNode('minBodySize').InnerText $spec.minBody "$dn minBodySize"
        Assert-Num $reqComp.SelectSingleNode('minMoving').InnerText $spec.minMov "$dn minMoving"
        Assert-Num $reqComp.SelectSingleNode('minManipulation').InnerText $spec.minMan "$dn minManipulation"
    } else {
        Assert-Check ($null -eq $reqComp) "$dn has no equipment requirement"
    }

    if ($spec.mounted) {
        Assert-Check ($td.SelectSingleNode('tradeability')?.InnerText?.Trim() -eq 'None') "$dn tradeability = None"
        Assert-Check ($null -eq $td.SelectSingleNode('recipeMaker')) "$dn has no recipeMaker"
    }
    $costNode = $td.SelectSingleNode('costList')
    Assert-Check ($null -ne $costNode -and $costNode.ChildNodes.Count -gt 0) "$dn defines costList for smelting"
}

# 2. Verify Styles (18 ThingStyleDefs for the 6 weapons x 3 liveries) & 54 formal PNGs
[xml]$styleDoc = Get-Content (Join-Path $root 'Defs\ThingStyleDefs\AyameICCT_WeaponStyles.xml') -Raw -Encoding utf8
$styleMap = @{}
foreach ($sd in $styleDoc.SelectNodes('/Defs/ThingStyleDef')) {
    $dn = $sd.SelectSingleNode('defName')?.InnerText?.Trim()
    if ($dn) { $styleMap[$dn] = $sd }
}

$texRoot = Join-Path $root 'Textures'
$checkedPngs = New-Object System.Collections.Generic.HashSet[string]
foreach ($spec in $expectedWeaponSpecs) {
    $td = $weapons[$spec.def]
    $svComp = $td.SelectSingleNode("comps/li[@Class='AyameICCT.CompProperties_WeaponStyleVariants']")
    $prefix = $svComp.SelectSingleNode('styleDefPrefix').InnerText.Trim()
    $paints = @($svComp.SelectNodes('paints/li/key') | ForEach-Object { $_.InnerText.Trim() })
    Assert-Check ($paints.Count -eq 3) "$($spec.def) exposes 3 livery paints"
    foreach ($pk in $paints) {
        $sref = $prefix + $pk
        Assert-Check ($styleMap.ContainsKey($sref)) "Style $sref exists in AyameICCT_WeaponStyles.xml"
        $tp = $styleMap[$sref].SelectSingleNode('graphicData/texPath').InnerText.Trim()
        foreach ($suffix in @('', '_Chassis', '_Barrel')) {
            $pngPath = Join-Path $texRoot (($tp + $suffix).Replace('/', '\') + '.png')
            Assert-Check (Test-Path $pngPath) "Texture exists: $tp$suffix.png"
            [void]$checkedPngs.Add($pngPath)
        }
    }
}
Assert-Check ($checkedPngs.Count -eq 54) "All 54 formal MechAMR PNG layers verified (got $($checkedPngs.Count))"

# 3. Verify PNG dimensions & rimworld-sprite-taste AA hygiene via Python
$pyCheck = @'
import sys, pathlib
from PIL import Image
root = pathlib.Path(sys.argv[1])
pngs = sorted(root.glob("*.png"))
assert len(pngs) == 54, f"Expected 54 PNGs, got {len(pngs)}"
bad = []
for p in pngs:
    im = Image.open(p).convert("RGBA")
    if im.size != (512, 512):
        bad.append((p.name, "size", im.size))
        continue
    px = im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata()
    trans_rgb_nonzero = sum(1 for r, g, b, a in px if a == 0 and (r or g or b))
    semi_nonblack = sum(1 for r, g, b, a in px if 0 < a < 255 and (r > 30 or g > 30 or b > 30))
    if trans_rgb_nonzero > 0 or semi_nonblack > 0:
        bad.append((p.name, trans_rgb_nonzero, semi_nonblack))
if bad:
    print("BAD:", bad[:10])
    sys.exit(1)
print(f"PNG_OK: {len(pngs)} files, all 512x512, trans_rgb_nonzero=0, semi_nonblack=0")
'@
$pyOut = & python -c $pyCheck (Join-Path $root 'Textures\Things\Item\Equipment\WeaponRanged\MechAMR')
Assert-Check ($LASTEXITCODE -eq 0) "Python AA hygiene check: $pyOut"

# 4. Verify Recipes (3 craftable handheld recipes, 0 recipes for Mounted variants)
[xml]$recDoc = Get-Content (Join-Path $root 'Defs\RecipeDefs\AyameICCT_Recipes_Weapons.xml') -Raw -Encoding utf8
$recipeMap = @{}
foreach ($rd in $recDoc.SelectNodes('/Defs/RecipeDef')) {
    $dn = $rd.SelectSingleNode('defName')?.InnerText?.Trim()
    if ($dn) { $recipeMap[$dn] = $rd }
}
$expectedRecipes = @{
    'AyameICCT_Make_MWM_AMR'          = @{ product='AyameICCT_MWM_AMR'; work=84000 }
    'AyameICCT_Make_MWH_HeavyAMR'     = @{ product='AyameICCT_MWH_HeavyAMR'; work=90000 }
    'AyameICCT_Make_MWSAC_Autocannon' = @{ product='AyameICCT_MWSAC_Autocannon'; work=102000 }
}
foreach ($kv in $expectedRecipes.GetEnumerator()) {
    $rd = $recipeMap[$kv.Key]
    Assert-Check ($null -ne $rd) "Recipe $($kv.Key) exists"
    Assert-Num $rd.SelectSingleNode('workAmount').InnerText $kv.Value.work "$($kv.Key) workAmount"
    Assert-Check ($rd.SelectSingleNode("products/$($kv.Value.product)").InnerText.Trim() -eq '1') "$($kv.Key) produces $($kv.Value.product)"
    $users = @($rd.SelectNodes('recipeUsers/li') | ForEach-Object { $_.InnerText.Trim() })
    Assert-Check (($users -contains 'TableMachining') -and ($users -contains 'DMS_TableMachinePrinter')) "$($kv.Key) supports TableMachining + DMS_TableMachinePrinter"
    $aeroDefs = @($rd.SelectNodes('ingredients/li/filter/thingDefs/li') | ForEach-Object { $_.InnerText.Trim() })
    Assert-Check (($aeroDefs -contains 'Plasteel') -and ($aeroDefs -contains 'Tungsteel')) "$($kv.Key) allows Plasteel + optional Tungsteel"
}
foreach ($rd in $recDoc.SelectNodes('/Defs/RecipeDef')) {
    $prodNames = @($rd.SelectNodes('products/*') | ForEach-Object { $_.Name })
    foreach ($pn in $prodNames) {
        Assert-Check (-not ($pn -like '*_Mounted')) "No crafting recipe produces mounted weapon $pn"
    }
}

# 5. Verify MuzzleFlash patch covers all 6 new weapons
[xml]$mfDoc = Get-Content (Join-Path $root 'Patches\AyameICCT_MuzzleFlash.xml') -Raw -Encoding utf8
$mfXpaths = @($mfDoc.SelectNodes('//xpath') | ForEach-Object { $_.InnerText.Trim() })
foreach ($spec in $expectedWeaponSpecs) {
    Assert-Check (($mfXpaths | Where-Object { $_ -like "*$($spec.def)*" }).Count -ge 1) "MuzzleFlash patch covers $($spec.def)"
}

# 6. Verify C# compiled math (EvaluateRecoilProgress & GetWorldBackwardAxis) via Reflection
$rwRoot = 'A:\SteamLibrary\steamapps\common\RimWorld'
$harmonyDir = 'A:\SteamLibrary\steamapps\workshop\content\294100\2009463077\1.7\Assemblies'
$dllPath = Join-Path $root 'Assemblies\AyameICCT.dll'
Assert-Check (Test-Path $dllPath) 'Assemblies\AyameICCT.dll exists'

$asmResolver = [System.ResolveEventHandler]{
    param($s, $e)
    $name = (New-Object System.Reflection.AssemblyName($e.Name)).Name + '.dll'
    foreach ($dir in @($rwRoot, $harmonyDir)) {
        $cand = Join-Path $dir $name
        if (Test-Path $cand) { return [System.Reflection.Assembly]::LoadFrom($cand) }
    }
    return $null
}
[System.AppDomain]::CurrentDomain.add_AssemblyResolve($asmResolver)
try {
    $asm = [System.Reflection.Assembly]::LoadFrom($dllPath)
    $recoilType = $asm.GetType('AyameICCT.CompLongRecoilBarrel')
    Assert-Check ($null -ne $recoilType) 'AyameICCT.CompLongRecoilBarrel type loads via reflection'

    $evalMethod = $recoilType.GetMethod('EvaluateRecoilProgress', [System.Reflection.BindingFlags]'Public,Static')
    Assert-Check ($null -ne $evalMethod) 'EvaluateRecoilProgress static method exists'

    $pNeg = [float]$evalMethod.Invoke($null, @([int]-1, [int]2, [int]18))
    $p0   = [float]$evalMethod.Invoke($null, @([int]0,  [int]2, [int]18))
    $p1   = [float]$evalMethod.Invoke($null, @([int]1,  [int]2, [int]18))
    $p2   = [float]$evalMethod.Invoke($null, @([int]2,  [int]2, [int]18))
    $p11  = [float]$evalMethod.Invoke($null, @([int]11, [int]2, [int]18))
    $p20  = [float]$evalMethod.Invoke($null, @([int]20, [int]2, [int]18))
    $p30  = [float]$evalMethod.Invoke($null, @([int]30, [int]2, [int]18))

    Assert-Check ([Math]::Abs($pNeg) -lt 1e-5) "EvaluateRecoilProgress(-1) == 0 (got $pNeg)"
    Assert-Check ($p0 -gt 0.45 -and $p0 -lt 0.75) "EvaluateRecoilProgress(0) snappy retract ($p0)"
    Assert-Check ($p1 -gt $p0 -and $p1 -le 1.0) "EvaluateRecoilProgress(1) increases ($p1)"
    Assert-Check ([Math]::Abs($p2 - 1.0) -lt 1e-5) "EvaluateRecoilProgress(retractTicks) == 1.0 (got $p2)"
    Assert-Check ($p11 -gt 0.05 -and $p11 -lt 0.50) "EvaluateRecoilProgress(mid-return) smooth ease-out ($p11)"
    Assert-Check ([Math]::Abs($p20) -lt 1e-5) "EvaluateRecoilProgress(retract+return) == 0 (got $p20)"
    Assert-Check ([Math]::Abs($p30) -lt 1e-5) "EvaluateRecoilProgress(after return) == 0 (got $p30)"

    $axisMethod = $recoilType.GetMethod('GetWorldBackwardAxis', [System.Reflection.BindingFlags]'Public,Static')
    Assert-Check ($null -ne $axisMethod) 'GetWorldBackwardAxis static method exists'
    $unityAsm = [System.Reflection.Assembly]::LoadFrom((Join-Path $rwRoot 'UnityStubs.dll'))
    $quatType = $unityAsm.GetType('UnityEngine.Quaternion')
    $angleAxis = $quatType.GetMethod('AngleAxis', [System.Reflection.BindingFlags]'Public,Static')
    $vec3Type = $unityAsm.GetType('UnityEngine.Vector3')
    $upVec = $vec3Type.GetProperty('up', [System.Reflection.BindingFlags]'Public,Static').GetValue($null)

    # Normal plane10 at 0 deg (facing East/+X): backward is (-1, 0, 0)
    $q0 = $angleAxis.Invoke($null, @([float]0.0, $upVec))
    $v0 = $axisMethod.Invoke($null, @($q0, $false))
    Assert-Check ([Math]::Abs($v0.x - (-1.0)) -lt 1e-4 -and [Math]::Abs($v0.z) -lt 1e-4) "0 deg non-flipped backward = (-1,0,0)"

    # Flipped plane10Flip at 0 deg (facing West/-X due to X-flip): backward is (+1, 0, 0)
    $v0f = $axisMethod.Invoke($null, @($q0, $true))
    Assert-Check ([Math]::Abs($v0f.x - 1.0) -lt 1e-4 -and [Math]::Abs($v0f.z) -lt 1e-4) "0 deg flipped backward = (+1,0,0)"

    # 90 deg rotation around +Y (facing South/-Z): backward is (0, 0, +1)
    $q90 = $angleAxis.Invoke($null, @([float]90.0, $upVec))
    $v90 = $axisMethod.Invoke($null, @($q90, $false))
    Assert-Check ([Math]::Abs($v90.x) -lt 1e-4 -and [Math]::Abs($v90.z - 1.0) -lt 1e-4) "90 deg non-flipped backward = (0,0,+1)"

    $reqRulesType = $asm.GetType('AyameICCT.EquipmentRequirementRules')
    Assert-Check ($null -ne $reqRulesType) 'AyameICCT.EquipmentRequirementRules type loads via reflection'
} finally {
    [System.AppDomain]::CurrentDomain.remove_AssemblyResolve($asmResolver)
}

Write-Output "MECHAMR QA TOTAL: $passCount PASS."

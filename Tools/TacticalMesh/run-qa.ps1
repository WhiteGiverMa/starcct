#requires -Version 7.6
[CmdletBinding()]
param([string]$GameRoot = 'A:\SteamLibrary\steamapps\common\RimWorld')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$game = [Reflection.Assembly]::LoadFrom("$GameRoot/Assembly-CSharp.dll")
$mod = [Reflection.Assembly]::LoadFrom("$root/Assemblies/AyameICCT.dll")
$flags = [Reflection.BindingFlags]'Public, NonPublic, Instance, Static, DeclaredOnly'
function Assert-Mesh($ok, $message) { if (!$ok) { throw $message } }
function Read-MeshXml($file) {
    $doc = [xml]::new()
    $doc.XmlResolver = $null
    $doc.Load($file)
    return $doc
}
function Resolve-MeshType([string]$name) {
    if ($name.StartsWith('AyameICCT.')) { return $mod.GetType($name, $true) }
    foreach ($ns in '','Verse.','RimWorld.','Verse.AI.','Verse.Sound.','RimWorld.Planet.') {
        $type = $game.GetType($ns + $name)
        if ($type) { return $type }
    }
    throw "Unknown game class $name"
}
function Assert-MeshFields($node, $type) {
    foreach ($field in $node.SelectNodes('*')) {
        $cursor = $type
        while ($cursor -and !$cursor.GetField($field.LocalName, $flags)) { $cursor = $cursor.BaseType }
        Assert-Mesh $cursor "Unknown XML field $($type.FullName).$($field.LocalName)"
    }
}

$defs = @{}
$parents = @{}
$local = @{}
$types = [Collections.Generic.HashSet[string]]::new()
$tactical = @()
$documents = @{}
$patch = $null
foreach ($dir in "$GameRoot/Data/Core/Defs","$GameRoot/Data/Biotech/Defs","$root/Defs","$root/Patches") {
    foreach ($f in Get-ChildItem -LiteralPath $dir -Recurse -File -Filter '*.xml') {
        $doc = Read-MeshXml $f.FullName
        foreach ($n in $doc.SelectNodes('/Defs/*')) {
            $type = $n.LocalName
            if ($n.HasAttribute('Name')) { $parents["$type/$($n.GetAttribute('Name'))"] = $true }
            if (!$n.defName) { continue }
            $id = "$type/$($n.defName)"
            $defs[$id] = $n
            if ($dir.StartsWith($root)) {
                Assert-Mesh (!$local.ContainsKey($id)) "Duplicate $id"
                $local[$id] = $n
                if ($f.Name -like '*Tactical*') { $tactical += $n }
            }
        }
        if (!$dir.StartsWith($root)) { continue }
        $documents[$f.FullName] = $doc
        if ($f.Name -eq 'AyameICCT_TacticalMesh.xml') { $patch = $doc }
        foreach ($attr in $doc.SelectNodes('//@Class')) {
            # Optional legacy integration, loaded only by its own PatchOperationFindMod.
            if ($attr.Value -eq 'MuzzleFlash.MuzzleFlashProps' -and $f.Name -eq 'AyameICCT_MuzzleFlash.xml') { continue }
            [void]$types.Add($attr.Value)
        }
        foreach ($field in $doc.SelectNodes('//*[not(*)]')) {
            if ($field.LocalName -cmatch 'Class$' -and $field.LocalName -ne 'mechWeightClass' -or
                $field.ParentNode.LocalName -in 'inspectorTabs','placeWorkers') { [void]$types.Add($field.InnerText) }
        }
    }
}
foreach ($type in $types) { [void](Resolve-MeshType $type) }
$hooks = @{
    Pawn_MechanitorTracker = 'get_TotalBandwidth','get_TotalAvailableControlGroups','get_CanControlMechs',
        'Notify_ControlGroupAmountMayChanged','Notify_BandwidthChanged','CanCommandTo','DrawCommandRadius'
    MechanitorUtility = 'CanDraftMech','InMechanitorCommandRange','GetOverseer'
    Pawn_DraftController = 'set_Drafted'
    Pawn = 'GetGizmos','GetInspectString'
    WorkModeDrawer_Escort = 'GetTargetForLine'
    TransferableUIUtility = 'DrawOverseerIcon'
    Dialog_FormCaravan = 'ShouldShowWarningForMechWithoutMechanitor','Notify_TransferablesChanged'
    CaravanExitMapUtility = 'FindCaravanToJoinFor'
}
foreach ($class in $hooks.Keys) {
    $target = Resolve-MeshType $class
    foreach ($method in $hooks[$class]) {
        Assert-Mesh ($target.GetMethod($method, $flags)) "Unknown or ambiguous hook $class.$method"
    }
}
$bill = Resolve-MeshType Bill
Assert-Mesh ($bill.GetMethod('IsFixedOrAllowedIngredient',[type[]]@((Resolve-MeshType Thing)))) 'Missing bill instance filter'
'Mechanitor, draft, caravan and bill hook targets OK'
foreach ($ref in $mod.GetReferencedAssemblies()) {
    Assert-Mesh ($ref.Name -match '^(System(\.|$)|netstandard$|Assembly-CSharp$|UnityStubs$|Waylith$|0Harmony$)') "Unexpected dependency $ref"
}
foreach ($id in $local.Keys) {
    $n = $local[$id]
    if ($n.HasAttribute('ParentName')) {
        $base = "$($n.LocalName)/$($n.GetAttribute('ParentName'))"
        Assert-Mesh $parents[$base] "Missing parent $base in $id"
    }
}
"XML OK ($($documents.Count) mod files), reflection OK ($($types.Count) classes)"
function Assert-MeshRef($type, $name) {
    Assert-Mesh ($defs.ContainsKey("$type/$name")) "Unresolved $type/$name"
}
$references = @{
    'race[not(*)]'='ThingDef'; 'body'='BodyDef'; 'renderTree'='PawnRenderTreeDef'
    'thinkTreeMain'='ThinkTreeDef'; 'mechWeightClass'='MechWeightClassDef'
    'lifeStageAges/li/def'='LifeStageDef'; 'mechEnabledWorkTypes/li'='WorkTypeDef'
    'modExtensions/li/kind'='PawnKindDef'; 'minifiedDef'='ThingDef'; 'defaultProjectile'='ThingDef'
    'researchPrerequisites/li'='ResearchProjectDef'; 'designationCategory'='DesignationCategoryDef'
    'thingCategories/li|categories/li'='ThingCategoryDef'; 'recipeUsers/li|thingDefs/li'='ThingDef'
    'workSkill'='SkillDef'; 'workSpeedStat'='StatDef'; 'capacities/li'='ToolCapacityDef'
    'specialFiltersToAllow/li|specialFiltersToDisallow/li|forceHiddenSpecialFilters/li'='SpecialThingFilterDef'
    'bodyPartGroups/li'='BodyPartGroupDef'; 'layers/li'='ApparelLayerDef'
    'tagDef'='PawnRenderNodeTagDef'; 'soundCast|soundCastTail'='SoundDef'
}
Assert-Mesh ($tactical.Count -eq 21) "Unexpected tactical def count $($tactical.Count)"
foreach ($n in $tactical) {
    Assert-Mesh ($n.MayRequire -eq 'Ludeon.RimWorld.Biotech') "Missing Biotech gate on $($n.defName)"
    Assert-MeshFields $n (Resolve-MeshType $n.LocalName)
    foreach ($pair in $references.GetEnumerator()) {
        foreach ($ref in $n.SelectNodes('.//' + $pair.Key.Replace('|','|.//'))) { Assert-MeshRef $pair.Value $ref.InnerText }
    }
    foreach ($field in $n.SelectNodes('statBases/*|equippedStatOffsets/*')) { Assert-MeshRef StatDef $field.LocalName }
    foreach ($field in $n.SelectNodes('costList/*|butcherProducts/*|smeltProducts/*|products/*')) { Assert-MeshRef ThingDef $field.LocalName }
    foreach ($field in $n.SelectNodes('race[*]|apparel|graphicData|.//bodyGraphicData|.//*[@Class]')) {
        $class = switch ($field.LocalName) {
            race {'RaceProperties'} apparel {'ApparelProperties'} graphicData {'GraphicData'}
            bodyGraphicData {'GraphicData'} default {$field.GetAttribute('Class')}
        }
        Assert-MeshFields $field (Resolve-MeshType $class)
    }
    foreach ($entry in $n.SelectNodes('verbs/li')) { Assert-MeshFields $entry (Resolve-MeshType VerbProperties) }
    foreach ($entry in $n.SelectNodes('tools/li')) { Assert-MeshFields $entry (Resolve-MeshType Tool) }
    foreach ($entry in $n.SelectNodes('root//children/li[not(@Class)]')) { Assert-MeshFields $entry (Resolve-MeshType PawnRenderNodeProperties) }
    if ($n.LocalName -eq 'RecipeDef') {
        Assert-Mesh ($n.ingredients.li.Count -gt 0 -and $n.recipeUsers.li -eq 'AyameICCT_TacticalCommandBench') "Bad recipe $($n.defName)"
        foreach ($item in $n.SelectNodes('ingredients/li')) {
            Assert-Mesh ([float]$item.SelectSingleNode('count').InnerText -gt 0) "Invalid count in $($n.defName)"
            foreach ($def in $item.SelectNodes('filter/thingDefs/li|filter/categories/li')) {
                Assert-Mesh ($n.SelectSingleNode("fixedIngredientFilter/$($def.ParentNode.LocalName)/li[text()='$($def.InnerText)']")) "Ingredient filtered out in $($n.defName)"
            }
        }
        if ($n.workerClass -eq 'AyameICCT.AssemblyWorker') {
            if ($n.defName -eq 'AyameICCT_Refurbish_ReprogrammedMech') {
                foreach ($path in 'ingredients/li/filter','fixedIngredientFilter','defaultIngredientFilter') {
                    Assert-Mesh ($n.SelectSingleNode("$path/specialFiltersToAllow/li[text()='AllowCorpsesMechFriendly']")) "Friendly corpses blocked by $path"
                }
            } else { Assert-MeshRef PawnKindDef $n.modExtensions.li.kind }
        } else { Assert-Mesh ($n.SelectSingleNode('products/*[text()="1"]')) "Missing product $($n.defName)" }
    }
}
foreach ($id in 'ThinkTreeDef/Mechanoid','WorkGiverDef/DoBillsMachiningTable','MechWorkModeDef/Escort') {
    Assert-Mesh $defs[$id] "Missing $id"
}
$targets = Read-MeshXml ([IO.Path]::GetFullPath("$GameRoot/Data/Core/Defs/ThinkTreeDefs/Mechanoid.xml"))
foreach ($id in 'WorkGiverDef/DoBillsMachiningTable','MechWorkModeDef/Escort') {
    [void]$targets.DocumentElement.AppendChild($targets.ImportNode($defs[$id],$true))
}
Assert-Mesh ($patch.SelectNodes('//xpath').Count -eq 3) 'Missing patch targets'
foreach ($xp in $patch.SelectNodes('//xpath')) {
    Assert-Mesh ($targets.SelectNodes($xp.InnerText).Count -eq 1) "Bad patch XPath $($xp.InnerText)"
}
Assert-Mesh ($patch.SelectSingleNode('//li[@Class="PatchOperationInsert" and order="Prepend"]/value/li[@Class="AyameICCT.JobGiver_TacticalCombat"]')) 'Missing tactical job giver'
Assert-MeshRef ThingDef $patch.SelectSingleNode('//li[@Class="PatchOperationAdd"]/value/li').InnerText
foreach ($name in 'Gun_AssaultRifle','AyameICCT_Apparel_TacticalFastHelmet','AyameICCT_Apparel_TacticalCommsRig') { Assert-MeshRef ThingDef $name }
"Cross-references OK ($($tactical.Count) tactical defs, 3 patch targets)"

$paths = [Collections.Generic.HashSet[string]]::new()
function Add-MeshDirections($path) { foreach ($dir in 'south','north','east') { [void]$paths.Add($path + '_' + $dir) } }
$bench = 'Things/Building/TacticalCommandBench/TacticalCommandBench'
$pending = @('south','north','east','west','MenuIcon') | ForEach-Object { $bench + '_' + $_ }
foreach ($path in $pending) { [void]$paths.Add($path) }
foreach ($n in $tactical) {
    foreach ($p in $n.SelectNodes('.//texPath|.//wornGraphicPath|.//iconPath|.//uiIconPath')) {
        if ($p.LocalName -eq 'wornGraphicPath' -or $p.ParentNode.graphicClass -eq 'Graphic_Multi' -or $p.ParentNode.workerClass -eq 'PawnRenderNodeWorker_Body') {
            Add-MeshDirections $p.InnerText
        } else { [void]$paths.Add($p.InnerText) }
    }
}
foreach ($paint in 'BlackIron','GreenCamo','RedWhiteMecha','DesertCamo') { Add-MeshDirections "Things/Pawn/Mech/IndustrialPikeman/$paint" }
foreach ($shape in 'Male','Female','Thin','Fat','Hulk') { Add-MeshDirections "Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_$shape" }
Add-MeshDirections 'Things/Pawn/Mech/HumanoidSoldier/Head'
foreach ($icon in 'SetAnchor','TransferOverseer','Overwatch','Assault') { [void]$paths.Add("UI/Icons/WorkMode/$icon") }
$missing = 0
foreach ($path in $paths) {
    $file = "$root/Textures/$path.png"
    if (!(Test-Path -LiteralPath $file -PathType Leaf) -and $path -cin $pending) {
        Write-Warning "Pending building texture $path"; $missing++; continue
    }
    Assert-Mesh (Test-Path -LiteralPath $file -PathType Leaf) "Missing $file"
    $bytes = [IO.File]::ReadAllBytes($file)
    Assert-Mesh ($bytes.Length -gt 32 -and [Convert]::ToHexString($bytes,0,8) -eq '89504E470D0A1A0A') "Invalid PNG $file"
}
"Textures OK ($($paths.Count - $missing) PNGs, $missing pending)"

$lang = @{}
foreach ($locale in 'English','ChineseSimplified') {
    $entries = @{}
    foreach ($file in Get-ChildItem "$root/Languages/$locale" -Filter '*.xml' -Recurse -File) {
        $doc = Read-MeshXml $file.FullName
        foreach ($entry in $doc.SelectNodes('/LanguageData/*')) {
            $key = "$($file.Directory.Name)/$($entry.LocalName)"
            Assert-Mesh (!$entries.ContainsKey($key)) "Duplicate $locale $key"
            $entries[$key] = $entry.InnerText
        }
    }
    $lang[$locale] = $entries
}
foreach ($key in @($lang.English.Keys) + @($lang.ChineseSimplified.Keys) | Sort-Object -Unique) {
    Assert-Mesh ($lang.English.ContainsKey($key) -and $lang.ChineseSimplified.ContainsKey($key)) "Translation mismatch $key"
    if ($key -like 'Keyed/ICCT_*') {
        $en = [regex]::Matches($lang.English[$key],'\{\d+\}').Value | Sort-Object
        $zh = [regex]::Matches($lang.ChineseSimplified[$key],'\{\d+\}').Value | Sort-Object
        Assert-Mesh (($en -join '') -eq ($zh -join '')) "Placeholders differ for $key"
    }
}
foreach ($n in $tactical) {
    foreach ($field in 'label','description','jobString','tools/li/label') {
        if (!$n.SelectSingleNode($field)) { continue }
        $key = "$($n.LocalName)/$($n.defName).$($field.Replace('tools/li/label','tools.0.label'))"
        foreach ($locale in $lang.Keys) { Assert-Mesh $lang[$locale][$key] "Missing $locale $key" }
    }
}
foreach ($k in 'MeshName','MeshStatus','OverCapacity','Transfer','NoMechanitor','Anchor','Escort','Drop','Paint','BlackIron','GreenCamo','DesertCamo','RedWhiteMecha','RefitFailed','TransferDesc','AnchorDesc','EscortDesc','DropDesc','PaintDesc') {
    Assert-Mesh $lang.English["Keyed/ICCT_$k"] "Missing ICCT_$k"
}
"Localization OK ($($lang.English.Count) matching English and ChineseSimplified keys)"
'Tactical Mesh offline QA passed.'

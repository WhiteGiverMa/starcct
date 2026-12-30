#requires -Version 7.6
[CmdletBinding()]
param([string]$GameRoot = 'A:\SteamLibrary\steamapps\common\RimWorld')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
[void][Reflection.Assembly]::LoadFrom("$GameRoot/UnityStubs.dll")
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
        if ($f.Name -eq 'UD_TacticalMesh.xml') { $patch = $doc }
        foreach ($attr in $doc.SelectNodes('//@Class')) {
            # Optional legacy integration, loaded only by its own PatchOperationFindMod.
            if ($attr.Value -eq 'MuzzleFlash.MuzzleFlashProps' -and $f.Name -eq 'UD_MuzzleFlash.xml') { continue }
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
    RestUtility = 'IsCharging'
    Need_MechEnergy = 'get_FallPerDay'
    JobGiver_GetEnergy = 'ShouldAutoRecharge'
    JobGiver_GetEnergy_Charger = 'TryGiveJob'
    Building_MechCharger = 'get_WasteProducedPerTick'
    'AyameICCT.JobDriver_NewEnergyCharge' = 'TryMakePreToilReservations','MakeNewToils','ExposeData'
    'AyameICCT.FloatMenuOptionProvider_NewEnergyCharge' = 'GetSingleOptionFor'
    'AyameICCT.Building_NewEnergyCharger' = 'DrawAt','GetInspectString'
    'AyameICCT.JobDriver_ReprogramMech' = 'Plan','TryMakePreToilReservations'
    Pawn_EquipmentTracker = 'AddEquipment','TryDropEquipment','TryTransferEquipmentToContainer'
    JobDriver_Equip = 'TryMakePreToilReservations'
    'AyameICCT.PikemanHullWorker' = 'GetGraphic','PostDraw','Socket'
    'AyameICCT.WorldComponent_TacticalMesh' = 'ExposeData'
    'AyameICCT.CompTacticalBandNode' = 'CompTick','PostExposeData','PostDraw','CompInspectStringExtra','CompGetGizmosExtra'
    'AyameICCT.Projectile_CIWSProximity' = 'TickInterval','get_UpdateRateTicks'
    'AyameICCT.CompUltralightCIWS' = 'PostExposeData','AmmoCommand'
    Pawn_DraftController = 'set_Drafted'
    Pawn = 'GetGizmos','GetInspectString','get_IsColonistPlayerControlled'
    StatWorker = 'IsDisabledFor'
    ITab_Pawn_Character = 'get_IsVisible','get_PawnToShowInfoAbout'
    CompApparelVerbOwner = 'CreateVerbTargetCommand'
    Ability = 'GizmoDisabled'
    ITab_Pawn_Gear = 'get_CanControl','get_CanControlColonist','get_SelPawnForGear','InterfaceDrop'
    FloatMenuOptionProvider = 'SelectedPawnValid'
    'AyameICCT.SoldierApparel' = 'IsSoldier','IsControlledSoldier','CanControlApparelVerb'
    'AyameICCT.SoldierReload' = 'get_MechanoidCanDo','AppliesInt'
    'AyameICCT.SoldierPatches' = 'InstallOptional','StatDisabled','HideCharacterTab','AllowSoldierApparelVerb','AbilityOffline','GearTabControl','BlockDropCIWS'
    'AyameICCT.CompMultiWeapon' = 'CompTick','PostExposeData','CompGetGizmosExtra','GetSlot'
    'AyameICCT.CompVOG40Ammo' = 'PostExposeData','GetSlotGizmos'
    'AyameICCT.CaptainEquip' = 'get_MechanoidCanDo','AppliesInt'
    'AyameICCT.CaptainPatches' = 'InstallOptional','CanEquip','CanAdd','GearTabControl'
    'AyameICCT.CaptainHullWorker' = 'PostDraw','LeftSocket','RightSocket'
    'AyameICCT.CaptainWeaponFilter' = 'CanEquip','ResetCache'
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
Assert-Mesh ((Resolve-MeshType Need).GetField('pawn',$flags)) 'Missing energy need owner'
Assert-Mesh (!(Resolve-MeshType AyameICCT.SoldierApparel).GetMethod('Drop',$flags)) 'Legacy SoldierApparel.Drop should be removed'
'Mechanitor, draft, gear, charging, caravan and bill hook targets OK'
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
    'modExtensions/li/kind'='PawnKindDef'; 'minifiedDef'='ThingDef'; 'defaultProjectile|proximityProjectile|empProjectile|weaponDef'='ThingDef'; 'damageDef|secondaryDamageDef'='DamageDef'
    'researchPrerequisites/li'='ResearchProjectDef'; 'designationCategory'='DesignationCategoryDef'
    'thingCategories/li|categories/li'='ThingCategoryDef'; 'recipeUsers/li|thingDefs/li'='ThingDef'
    'workSkill'='SkillDef'; 'workSpeedStat'='StatDef'; 'capacities/li'='ToolCapacityDef'
    'specialFiltersToAllow/li|specialFiltersToDisallow/li|forceHiddenSpecialFilters/li'='SpecialThingFilterDef'
    'bodyPartGroups/li'='BodyPartGroupDef'; 'layers/li'='ApparelLayerDef'
    'tagDef'='PawnRenderNodeTagDef'; 'soundCast|soundCastTail'='SoundDef'
}
Assert-Mesh ($tactical.Count -eq 38) "Unexpected tactical def count $($tactical.Count)"
foreach ($n in $tactical) {
    Assert-Mesh ($n.MayRequire -eq 'Ludeon.RimWorld.Biotech') "Missing Biotech gate on $($n.defName)"
    Assert-MeshFields $n (Resolve-MeshType $n.LocalName)
    foreach ($pair in $references.GetEnumerator()) {
        foreach ($ref in $n.SelectNodes('.//' + $pair.Key.Replace('|','|.//'))) {
            if ($ref.InnerText -ceq 'Tungsteel' -and $ref.MayRequire -ceq 'Aoba.DeadManSwitch.Core') { continue }
            Assert-MeshRef $pair.Value $ref.InnerText
        }
    }
    foreach ($field in $n.SelectNodes('statBases/*|equippedStatOffsets/*')) { Assert-MeshRef StatDef $field.LocalName }
    foreach ($field in $n.SelectNodes('costList/*|butcherProducts/*|smeltProducts/*|products/*')) { Assert-MeshRef ThingDef $field.LocalName }
    foreach ($field in $n.SelectNodes('race[*]|apparel|projectile|graphicData|.//bodyGraphicData|.//*[@Class]')) {
        $class = switch ($field.LocalName) {
            projectile {'ProjectileProperties'} race {'RaceProperties'} apparel {'ApparelProperties'} graphicData {'GraphicData'}
            bodyGraphicData {'GraphicData'} default {$field.GetAttribute('Class')}
        }
        Assert-MeshFields $field (Resolve-MeshType $class)
    }
    foreach ($entry in $n.SelectNodes('verbs/li')) { Assert-MeshFields $entry (Resolve-MeshType VerbProperties) }
    foreach ($entry in $n.SelectNodes('tools/li')) { Assert-MeshFields $entry (Resolve-MeshType Tool) }
    foreach ($entry in $n.SelectNodes('root//children/li[not(@Class)]')) { Assert-MeshFields $entry (Resolve-MeshType PawnRenderNodeProperties) }
    if ($n.LocalName -eq 'RecipeDef') {
        Assert-Mesh ($n.ingredients.li.Count -gt 0 -and $n.recipeUsers.li -eq 'UD_TacticalCommandBench') "Bad recipe $($n.defName)"
        foreach ($item in $n.SelectNodes('ingredients/li')) {
            Assert-Mesh ([float]$item.SelectSingleNode('count').InnerText -gt 0) "Invalid count in $($n.defName)"
            foreach ($def in $item.SelectNodes('filter/thingDefs/li|filter/categories/li')) {
                Assert-Mesh ($n.SelectSingleNode("fixedIngredientFilter/$($def.ParentNode.LocalName)/li[text()='$($def.InnerText)']")) "Ingredient filtered out in $($n.defName)"
            }
        }
        if ($n.workerClass -eq 'AyameICCT.AssemblyWorker') {
            if ($n.defName -eq 'UD_Refurbish_ReprogrammedMech') {
                foreach ($path in 'ingredients/li/filter','fixedIngredientFilter','defaultIngredientFilter') {
                    Assert-Mesh ($n.SelectSingleNode("$path/specialFiltersToAllow/li[text()='AllowCorpsesMechFriendly']")) "Friendly corpses blocked by $path"
                }
            } else { Assert-MeshRef PawnKindDef $n.modExtensions.li.kind }
        } else { Assert-Mesh ($n.SelectSingleNode('products/*[text()="1"]')) "Missing product $($n.defName)" }
    }
}
foreach ($id in 'ThinkTreeDef/Mechanoid','WorkGiverDef/DoBillsMachiningTable','MechWorkModeDef/Escort','StatDef/WastepacksPerRecharge','StatDef/CarryingCapacity') {
    Assert-Mesh $defs[$id] "Missing $id"
}
$targets = Read-MeshXml ([IO.Path]::GetFullPath("$GameRoot/Data/Core/Defs/ThinkTreeDefs/Mechanoid.xml"))
foreach ($id in 'WorkGiverDef/DoBillsMachiningTable','MechWorkModeDef/Escort','StatDef/WastepacksPerRecharge','StatDef/CarryingCapacity') {
    [void]$targets.DocumentElement.AppendChild($targets.ImportNode($defs[$id],$true))
}
Assert-Mesh ($patch.SelectNodes('//xpath').Count -eq 6) 'Missing patch targets'
foreach ($xp in $patch.SelectNodes('//xpath')) {
    Assert-Mesh ($targets.SelectNodes($xp.InnerText).Count -eq 1) "Bad patch XPath $($xp.InnerText)"
}
Assert-Mesh ($patch.SelectSingleNode('//li[@Class="PatchOperationInsert" and order="Prepend"]/value/li[@Class="AyameICCT.JobGiver_TacticalCombat"]')) 'Missing tactical job giver'
Assert-MeshRef ThingDef $patch.SelectSingleNode('//li[@Class="PatchOperationAdd"]/value/li[not(@Class)]').InnerText
foreach ($name in 'UD_Gun_UltralightCIWS','UD_Apparel_TacticalFastHelmet','UD_Apparel_TacticalCommsRig') { Assert-MeshRef ThingDef $name }
"Cross-references OK ($($tactical.Count) tactical defs, 6 patch targets)"

$dog = $local['ThingDef/UD_Mech_RoboDog']
$soldier = $local['ThingDef/UD_Mech_HumanoidSoldier']
Assert-Mesh ($dog.statBases.MoveSpeed -eq '5' -and $dog.statBases.CarryingCapacity -eq '120' -and
    $dog.race.mechFixedSkillLevel -eq '6' -and ($dog.race.mechEnabledWorkTypes.li -join ',') -eq 'Hauling') 'Incorrect robodog stats'
Assert-Mesh (($soldier.race.mechEnabledWorkTypes.li -join ',') -eq 'Hauling,Cleaning,BasicWorker,Crafting') 'Incorrect cosmoneer work types'
Assert-Mesh ($patch.SelectSingleNode('//li[contains(xpath,"CarryingCapacity")]/value/li[@Class="AyameICCT.StatPart_RoboDogCargo"]')) 'Missing cargo module'
$dogDef = [Runtime.CompilerServices.RuntimeHelpers]::GetUninitializedObject([Verse.ThingDef])
[Verse.Def].GetField('defName').SetValue($dogDef,$dog.defName)
[Verse.ThingDef].GetField('category').SetValue($dogDef,[Verse.ThingCategory]::Pawn)
$dogRace = [Runtime.CompilerServices.RuntimeHelpers]::GetUninitializedObject([Verse.RaceProperties])
$dogRace.baseBodySize = [float]$dog.race.baseBodySize
[Verse.ThingDef].GetField('race').SetValue($dogDef,$dogRace)
$dogRequest = [RimWorld.StatRequest]::For($dogDef,$null,[RimWorld.QualityCategory]::Normal)
$capacity = [float]$dog.statBases.CarryingCapacity
[RimWorld.StatPart_BodySize]::new().TransformValue($dogRequest,[ref]$capacity)
[AyameICCT.StatPart_RoboDogCargo]::new().TransformValue($dogRequest,[ref]$capacity)
Assert-Mesh ([math]::Abs($capacity - 120) -lt 0.001) "Unexpected effective carrying capacity $capacity"
$plans = @{
    RoboDog = '45,0,125,4,0,0'
    HumanoidSoldier_Bare = '75,75,225,12,1,0'
    HumanoidSoldier_Subcore = '75,25,225,6,0,1'
    IndustrialPikeman = '90,220,250,20,1,0'
    IndustrialPikeman_Subcore = '90,160,250,14,0,1'
    Captain = '85,200,240,18,1,0'
    Captain_Subcore = '85,140,240,12,0,1'
}
$materials = 'Plasteel','Steel','UD_PlasticGranule','ComponentIndustrial','ComponentSpacer','SubcoreRegular'
foreach ($key in $plans.Keys) {
    $recipe = $local["RecipeDef/UD_Assemble_$key"]
    Assert-Mesh ($recipe.modExtensions.li.kind -ceq ('UD_Mech_' + $key.Split('_')[0]) -and
        $recipe.allowMixingIngredients -eq 'true') "Invalid assembly plan $key"
    $counts = foreach ($material in $materials) {
        [int]$recipe.SelectSingleNode("ingredients/li[filter/thingDefs/li='$material']/count").InnerText
    }
    Assert-Mesh (($counts -join ',') -eq $plans[$key] -and $recipe.SelectNodes('ingredients/li').Count -eq @($counts -ne 0).Count) "Wrong materials for $key"
    foreach ($filter in 'ingredients/li/filter[customSummary="aerospace-grade steel"]','fixedIngredientFilter') {
        Assert-Mesh ($recipe.SelectSingleNode("$filter/thingDefs[li='Plasteel']/li[@MayRequire='Aoba.DeadManSwitch.Core' and text()='Tungsteel']")) "Missing steel alternative in $key"
    }
}
$gun = $local['ThingDef/UD_Gun_UltralightCIWS']
$verb = $gun.verbs.li
Assert-Mesh ($gun.ParentName -eq 'BaseGun' -and !$gun.recipeMaker -and $gun.tradeability -eq 'None' -and
    $gun.smeltable -eq 'false' -and $gun.destroyOnDrop -eq 'true' -and $gun.statBases.Mass -eq '120' -and
    $gun.graphicData.texPath -ceq 'Things/Item/Equipment/WeaponRanged/UltralightCIWS145_BlackIron' -and
    $gun.graphicData.drawSize -eq '2.05' -and $gun.weaponTags.li -ceq $local['PawnKindDef/UD_Mech_IndustrialPikeman'].weaponTags.li) 'Invalid CIWS mount'
Assert-Mesh ($verb.verbClass -ceq 'AyameICCT.Verb_ShootCIWS' -and $verb.range -eq '40' -and $verb.warmupTime -eq '0.45' -and
    $verb.burstShotCount -eq '3' -and $verb.ticksBetweenBurstShots -eq '9' -and $gun.statBases.RangedWeapon_Cooldown -eq '3' -and
    [double]$gun.statBases.AccuracyTouch -eq 0.60 -and [double]$gun.statBases.AccuracyShort -eq 0.75 -and
    [double]$gun.statBases.AccuracyMedium -eq 0.70 -and [double]$gun.statBases.AccuracyLong -eq 0.65 -and
    $gun.SelectSingleNode('modExtensions/li[@Class="AyameICCT.ExactFireRateExtension" and targetRPM=400]') -and
    $gun.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_InformationFireControl"]')) 'Invalid CIWS fire control'
$ap = $local["ThingDef/$($verb.defaultProjectile)"].projectile
$prox = $local["ThingDef/$($gun.SelectSingleNode('comps/li/proximityProjectile').InnerText)"].projectile
Assert-Mesh ($ap.damageDef -eq 'Bullet' -and $prox.damageDef -eq 'Bomb' -and
    $prox.ParentNode.thingClass -ceq 'AyameICCT.Projectile_CIWSProximity' -and $ap.damageAmountBase -eq '32' -and [double]$ap.armorPenetrationBase -eq 0.60 -and [double]$ap.stoppingPower -eq 4 -and
    $prox.damageAmountBase -eq '20' -and [double]$prox.armorPenetrationBase -eq 0.25 -and [double]$prox.explosionRadius -eq 1.49 -and
    [double]$prox.speed -le 100) 'Invalid CIWS ammunition'
$tree = $local['PawnRenderTreeDef/UD_PikemanTree']
Assert-Mesh ($tree.SelectSingleNode('.//li[nodeClass="AyameICCT.PikemanHull" and workerClass="AyameICCT.PikemanHullWorker"]') -and
    !$tree.SelectSingleNode('.//workerClass[text()="PawnRenderNodeWorker_Carried"]')) 'Invalid roof turret renderer'
$socket = (Resolve-MeshType AyameICCT.PikemanHullWorker).GetMethod('Socket',$flags)
$hullSize = [double]$local['PawnKindDef/UD_Mech_IndustrialPikeman'].lifeStages.li.bodyGraphicData.drawSize
foreach ($point in @([Verse.Rot4]::South,256,184),@([Verse.Rot4]::North,256,182),@([Verse.Rot4]::East,244,166),@([Verse.Rot4]::West,268,166)) {
    $offset = $socket.Invoke($null,[object[]]@($point[0]))
    Assert-Mesh ([math]::Abs($offset.x - ($point[1] - 256) * $hullSize / 512) -lt 0.0001 -and
        [math]::Abs($offset.z - (256 - $point[2]) * $hullSize / 512) -lt 0.0001) "Bad turret socket $($point[0])"
}
'Assembly plans, mech work types and CIWS OK'

$captain = $local['ThingDef/UD_Mech_Captain']
Assert-Mesh ([double]$captain.statBases.BandwidthCost -eq 3 -and [double]$captain.statBases.ArmorRating_Sharp -eq 1.20 -and
    [double]$captain.statBases.ArmorRating_Blunt -eq 0.90 -and [double]$captain.race.baseBodySize -eq 1.35 -and
    $captain.race.renderTree -ceq 'UD_CaptainTree' -and
    $captain.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_MultiWeapon"]/slots/li[slotId="vog40" and weaponDef="UD_Gun_VOG40"]')) 'Invalid Captain mech def'
$captainTree = $local['PawnRenderTreeDef/UD_CaptainTree']
Assert-Mesh ($captainTree.SelectSingleNode('.//li[nodeClass="AyameICCT.CaptainHull" and workerClass="AyameICCT.CaptainHullWorker"]') -and
    !$captainTree.SelectSingleNode('.//workerClass[text()="PawnRenderNodeWorker_Carried"]')) 'Invalid Captain renderer'
$vog = $local['ThingDef/UD_Gun_VOG40']
$vogVerb = $vog.verbs.li
Assert-Mesh ($vog.destroyOnDrop -eq 'true' -and $vog.tradeability -eq 'None' -and $vog.useHitPoints -eq 'false' -and
    !$vog.weaponTags -and $vogVerb.verbClass -ceq 'AyameICCT.Verb_ShootVOG40' -and [double]$vogVerb.range -eq 19 -and
    $vogVerb.defaultProjectile -ceq 'UD_VOG40_Frag' -and
    $vog.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_VOG40Ammo" and empProjectile="UD_VOG40_EMP"]')) 'Invalid VOG40 launcher def'
$coax = $local['ThingDef/UD_Gun_CoaxialLMG']
$coaxVerb = $coax.verbs.li
$coaxBullet = $local['ThingDef/UD_CoaxialLMG_Bullet']
Assert-Mesh ($coax.destroyOnDrop -eq 'true' -and $coax.tradeability -eq 'None' -and $coax.useHitPoints -eq 'false' -and
    !$coax.weaponTags -and [double]$coaxVerb.range -eq 30 -and [int]$coaxVerb.burstShotCount -eq 8 -and
    [double]$coaxVerb.warmupTime -eq 0.2 -and [double]$coax.statBases.RangedWeapon_Cooldown -eq 3 -and
    [double]$coax.statBases.AccuracyTouch -eq 0.42 -and [double]$coax.statBases.AccuracyShort -eq 0.49 -and
    [double]$coax.statBases.AccuracyMedium -eq 0.42 -and [double]$coax.statBases.AccuracyLong -eq 0.41 -and
    $coax.SelectSingleNode('modExtensions/li[@Class="AyameICCT.ExactFireRateExtension" and targetRPM=720 and absorbResidualIntoCooldown="false"]') -and
    $coax.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_SecondaryDamageInfo" and secondaryDamageAmount=2 and doublesStoppingPower="true"]') -and
    $coaxBullet.thingClass -ceq 'AyameICCT.Projectile_SecondaryDamageBullet' -and
    [int]$coaxBullet.projectile.damageAmountBase -eq 10 -and [double]$coaxBullet.projectile.stoppingPower -eq 0.5 -and
    $coaxBullet.SelectSingleNode('modExtensions/li[@Class="AyameICCT.SecondaryDamageExtension" and secondaryDamageAmount=2 and secondaryStoppingPowerMultiplier=2]')) 'Invalid Coaxial LMG def'
Assert-Mesh ($local['ThingDef/UD_Mech_IndustrialPikeman'].SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_MultiWeapon"]/slots/li[slotId="coaxial" and weaponDef="UD_Gun_CoaxialLMG"]')) 'Missing Pikeman coaxial slot'
'Multi-weapon, Captain JBL-40D, VOG40 and Coaxial LMG OK'

$chargerPath = 'Things/Building/NewEnergyCharger/NewEnergyCharger'
$charger = $local['ThingDef/UD_NewEnergyCharger']
Assert-Mesh ($charger.thingClass -ceq 'AyameICCT.Building_NewEnergyCharger' -and $charger.size -eq '(1,1)' -and
    $charger.rotatable -eq 'false' -and $charger.minifiedDef -eq 'MinifiedThing' -and $charger.passability -eq 'PassThroughOnly' -and
    $charger.drawerType -eq 'MapMeshAndRealTime') 'Invalid charging post footprint or class'
Assert-Mesh ($charger.graphicData.texPath -ceq $chargerPath -and $charger.graphicData.graphicClass -eq 'Graphic_Single' -and
    $charger.graphicData.drawSize -eq '(1.9, 1.9)' -and $charger.uiIconPath -ceq ($chargerPath + '_MenuIcon')) 'Charging post graphics mismatch'
foreach ($comp in 'Power','Flickable','Breakdownable','Forbiddable') {
    Assert-Mesh ($charger.SelectSingleNode("comps/li[@Class='CompProperties_$comp']")) "Missing charger comp $comp"
}
Assert-Mesh ($charger.SelectSingleNode('comps/li[compClass="CompPowerTrader" and basePowerConsumption>0]') -and
    !$charger.SelectSingleNode('comps/li[@Class="CompProperties_WasteProducer"]')) 'Invalid charging post power or waste'
Assert-Mesh ($local['JobDef/UD_NewEnergyCharge'].driverClass -eq 'AyameICCT.JobDriver_NewEnergyCharge') 'Charging job missing'
Assert-Mesh ($patch.SelectSingleNode('//li[@Class="PatchOperationInsert" and order="Prepend" and contains(xpath,"ThinkNode_ConditionalRecharging")]/value/li[@Class="AyameICCT.JobGiver_NewEnergyCharge"]')) 'Charging priority missing'
Assert-Mesh ($patch.SelectSingleNode('//li[@Class="PatchOperationAdd" and contains(xpath,"WastepacksPerRecharge")]/value/li[@Class="AyameICCT.StatPart_NewEnergyWaste"]')) 'Waste stat part missing'
$part = [Activator]::CreateInstance((Resolve-MeshType AyameICCT.StatPart_NewEnergyWaste))
$factory = (Resolve-MeshType StatRequest).GetMethod('For', [type[]]@((Resolve-MeshType BuildableDef),
        (Resolve-MeshType ThingDef), (Resolve-MeshType QualityCategory)))
foreach ($race in 'UD_Mech_RoboDog','UD_Mech_HumanoidSoldier','UD_Mech_IndustrialPikeman','UD_Mech_Captain','Mech_Lifter','Mech_Pikeman') {
    Assert-MeshRef ThingDef $race
    $def = [Runtime.CompilerServices.RuntimeHelpers]::GetUninitializedObject((Resolve-MeshType ThingDef))
    (Resolve-MeshType Def).GetField('defName',$flags).SetValue($def, $race)
    $request = $factory.Invoke($null, [object[]]@($def, $null, [RimWorld.QualityCategory]::Normal))
    $value = [float]5
    $part.TransformValue($request, [ref]$value)
    $expected = if ($race.StartsWith('UD_')) { 0 } else { 5 }
    Assert-Mesh ($value -eq $expected) "Unexpected waste factor for $race"
}
'Charging post and waste factors OK (4 tactical and 2 vanilla mechs)'

$unmannedResearch = $local['ResearchProjectDef/UD_UnmannedWarfare']
Assert-Mesh ($unmannedResearch -and $unmannedResearch.MayRequire -eq 'Ludeon.RimWorld.Biotech' -and
    $unmannedResearch.techLevel -eq 'Industrial' -and $unmannedResearch.tab -eq 'UD_ResearchTab' -and
    ($unmannedResearch.prerequisites.li -join ',') -eq 'MicroelectronicsBasics') 'Invalid UD_UnmannedWarfare research def'
foreach ($bldgName in 'UD_TacticalCommandBench','UD_TacticalBandNode','UD_WallTacticalBandNode','UD_NewEnergyCharger') {
    Assert-Mesh (($local["ThingDef/$bldgName"].researchPrerequisites.li -join ',') -eq 'UD_UnmannedWarfare' -and
        $local["ThingDef/$bldgName"].designationCategory -eq 'Biotech') "Building $bldgName must require UD_UnmannedWarfare and Biotech designationCategory"
}
foreach ($recNode in ($tactical | Where-Object { $_.LocalName -eq 'RecipeDef' })) {
    Assert-Mesh (($recNode.researchPrerequisites.li -join ',') -eq 'UD_UnmannedWarfare') "Recipe $($recNode.defName) must require UD_UnmannedWarfare"
}

$bandNodePath = 'Things/Building/TacticalBandNode/TacticalBandNode'
$bandNode = $local['ThingDef/UD_TacticalBandNode']
Assert-Mesh ($bandNode.size -eq '(1,1)' -and $bandNode.rotatable -eq 'false' -and $bandNode.minifiedDef -eq 'MinifiedThing' -and
    $bandNode.designationCategory -eq 'Biotech' -and $bandNode.drawerType -eq 'MapMeshAndRealTime' -and $bandNode.tickerType -eq 'Normal') 'Invalid tactical band node footprint or ticker'
Assert-Mesh ($bandNode.costList.Steel -eq '90' -and $bandNode.costList.ComponentIndustrial -eq '3' -and $bandNode.costList.UD_PlasticGranule -eq '60') 'Invalid tactical band node cost'
Assert-Mesh (($bandNode.researchPrerequisites.li -join ',') -eq 'UD_UnmannedWarfare') 'Invalid tactical band node research'
Assert-Mesh ($bandNode.graphicData.texPath -ceq $bandNodePath -and $bandNode.graphicData.graphicClass -eq 'Graphic_Single' -and
    $bandNode.graphicData.drawSize -eq '(1.85, 1.85)' -and $bandNode.uiIconPath -ceq ($bandNodePath + '_MenuIcon')) 'Tactical band node graphics mismatch'
Assert-Mesh ($bandNode.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_TacticalBandNode" and bandwidth=3 and maxBufferTicks=60000 and drawBufferBar="true"]')) 'Invalid tactical band node comp'

$wallBandNodePath = 'Things/Building/WallTacticalBandNode/WallTacticalBandNode'
$wallBandNode = $local['ThingDef/UD_WallTacticalBandNode']
Assert-Mesh ($wallBandNode.rotatable -eq 'true' -and $wallBandNode.minifiedDef -eq 'MinifiedThing' -and $wallBandNode.overrideMinifiedRot -eq 'North' -and
    $wallBandNode.designationCategory -eq 'Biotech' -and $wallBandNode.altitudeLayer -eq 'BuildingOnTop' -and $wallBandNode.passability -eq 'Standable' -and
    $wallBandNode.pathCost -eq '0' -and $wallBandNode.tickerType -eq 'Normal' -and $wallBandNode.building.isEdifice -eq 'false' -and
    $wallBandNode.building.isAttachment -eq 'true' -and $wallBandNode.placeWorkers.li -ceq 'Placeworker_AttachedToWall') 'Invalid wall tactical band node placement or attachment'
Assert-Mesh ($wallBandNode.costList.Steel -eq '60' -and $wallBandNode.costList.ComponentIndustrial -eq '2' -and $wallBandNode.costList.UD_PlasticGranule -eq '40') 'Invalid wall tactical band node cost'
Assert-Mesh (($wallBandNode.researchPrerequisites.li -join ',') -eq 'UD_UnmannedWarfare') 'Invalid wall tactical band node research'
Assert-Mesh ($wallBandNode.graphicData.texPath -ceq $wallBandNodePath -and $wallBandNode.graphicData.graphicClass -eq 'Graphic_Multi' -and
    $wallBandNode.graphicData.drawSize -eq '(1.2, 1.2)' -and $wallBandNode.graphicData.drawRotated -eq 'false' -and $wallBandNode.graphicData.allowFlip -eq 'false' -and
    $wallBandNode.graphicData.drawOffsetNorth -eq '(0, 0, 0.68)' -and $wallBandNode.graphicData.drawOffsetSouth -eq '(0, 0, -0.44)' -and
    $wallBandNode.graphicData.drawOffsetEast -eq '(0.44, 0, 0.10)' -and $wallBandNode.graphicData.drawOffsetWest -eq '(-0.44, 0, 0.10)' -and
    $wallBandNode.graphicData.damageData.enabled -eq 'false' -and $wallBandNode.uiIconPath -ceq ($wallBandNodePath + '_MenuIcon')) 'Wall tactical band node graphics mismatch'
Assert-Mesh ($wallBandNode.SelectSingleNode('comps/li[@Class="AyameICCT.CompProperties_TacticalBandNode" and bandwidth=2 and maxBufferTicks=60000 and drawBufferBar="false"]')) 'Invalid wall tactical band node comp'
'Tactical band nodes OK (1x1 standing + wall-mounted with anti-flare battery)'

$paths = [Collections.Generic.HashSet[string]]::new()
function Add-MeshDirections($path) { foreach ($dir in 'south','north','east') { [void]$paths.Add($path + '_' + $dir) } }
$bench = 'Things/Building/TacticalCommandBench/TacticalCommandBench'
$pending = @('south','north','east','west','MenuIcon') | ForEach-Object { $bench + '_' + $_ }
$pending += @($chargerPath, ($chargerPath + '_MenuIcon'))
$pending += @($bandNodePath, ($bandNodePath + '_MenuIcon'))
$pending += @('south','north','east','west','MenuIcon') | ForEach-Object { $wallBandNodePath + '_' + $_ }
$turrets = 'BlackIron','GreenCamo','DesertCamo','RedWhiteMecha' | ForEach-Object { "Things/Item/Equipment/WeaponRanged/UltralightCIWS145_$_" }
$coaxSprites = 'BlackIron','GreenCamo','DesertCamo','RedWhiteMecha' | ForEach-Object { "Things/Item/Equipment/WeaponRanged/CoaxialMG_$_" }
$vogSprites = 'BlackIron','GreenCamo','RedWhiteMecha' | ForEach-Object { "Things/Item/Equipment/WeaponRanged/CaptainVOG40_$_" }
$pending += $turrets
$pending += $coaxSprites
$pending += $vogSprites
$pending += 'UI/Icons/CIWS145_Ammo_AP','UI/Icons/CIWS145_Ammo_Prox','UI/Icons/VOG40_Ammo_Frag','UI/Icons/VOG40_Ammo_EMP'
foreach ($path in $pending) { [void]$paths.Add($path) }
foreach ($n in $tactical) {
    foreach ($p in $n.SelectNodes('.//texPath|.//wornGraphicPath|.//iconPath|.//uiIconPath')) {
        # Projectiles reuse the core bullet graphics supplied by the game asset pack.
        if ($n.defName -in 'UD_CIWS145_AP','UD_CIWS145_Prox','UD_VOG40_Frag','UD_VOG40_EMP' -and $p.InnerText -ceq 'Things/Projectile/Bullet_Big') { continue }
        if ($n.defName -ceq 'UD_CoaxialLMG_Bullet' -and $p.InnerText -ceq 'Things/Projectile/Bullet_Small') { continue }
        if ($p.LocalName -eq 'wornGraphicPath' -or $p.ParentNode.graphicClass -eq 'Graphic_Multi' -or $p.ParentNode.workerClass -eq 'PawnRenderNodeWorker_Body') {
            Add-MeshDirections $p.InnerText
        } else { [void]$paths.Add($p.InnerText) }
    }
}
foreach ($paint in 'BlackIron','GreenCamo','RedWhiteMecha','DesertCamo') {
    Add-MeshDirections "Things/Pawn/Mech/IndustrialPikeman/$paint"
    Add-MeshDirections "Things/Pawn/Mech/IndustrialPikeman/${paint}_Moving"
}
foreach ($paint in 'BlackIron','GreenCamo','RedWhiteMecha') {
    Add-MeshDirections "Things/Pawn/Mech/Captain/$paint"
}
foreach ($shape in 'Male','Female','Thin','Fat','Hulk') { Add-MeshDirections "Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_$shape" }
Add-MeshDirections 'Things/Pawn/Mech/HumanoidSoldier/Head'
foreach ($icon in 'SetAnchor','TransferOverseer','Overwatch','Assault') { [void]$paths.Add("UI/Icons/WorkMode/$icon") }
$validDepths = @{ 0 = 1,2,4,8,16; 2 = 8,16; 3 = 1,2,4,8; 4 = 8,16; 6 = 8,16 }
function Test-MeshPngHeaderCrc([byte[]]$bytes) {
    # CRC-32 covers the IHDR chunk type and its 13 data bytes.
    $crc = [uint32]::MaxValue
    foreach ($byte in $bytes[12..28]) {
        $crc = $crc -bxor $byte
        for ($bit = 0; $bit -lt 8; $bit++) {
            if ($crc -band 1) { $crc = ($crc -shr 1) -bxor 0xEDB88320u }
            else { $crc = $crc -shr 1 }
        }
    }
    return ($crc -bxor [uint32]::MaxValue).ToString('X8') -ceq [Convert]::ToHexString($bytes,29,4)
}
$missing = 0
foreach ($path in $paths) {
    $file = "$root/Textures/$path.png"
    if (!(Test-Path -LiteralPath $file -PathType Leaf) -and $path -cin $pending) {
        Write-Warning "Pending texture $path"; $missing++; continue
    }
    Assert-Mesh (Test-Path -LiteralPath $file -PathType Leaf) "Missing $file"
    $bytes = [IO.File]::ReadAllBytes($file)
    Assert-Mesh ($bytes.Length -ge 45 -and [Convert]::ToHexString($bytes,0,16) -ceq '89504E470D0A1A0A0000000D49484452' -and
        [Convert]::ToHexString($bytes,$bytes.Length-12,12) -ceq '0000000049454E44AE426082') "Invalid PNG $file"
    $width = [Net.IPAddress]::NetworkToHostOrder([BitConverter]::ToInt32($bytes,16))
    $height = [Net.IPAddress]::NetworkToHostOrder([BitConverter]::ToInt32($bytes,20))
    Assert-Mesh ($width -gt 0 -and $height -gt 0 -and $bytes[26] -eq 0 -and $bytes[27] -eq 0 -and $bytes[28] -le 1) "Invalid IHDR $file"
    Assert-Mesh ($bytes[24] -in $validDepths[[int]$bytes[25]] -and (Test-MeshPngHeaderCrc $bytes)) "Bad IHDR format or checksum $file"
    if ($path -cin $turrets -or $path -cin $coaxSprites -or $path -cin $vogSprites) { Assert-Mesh ($width -eq 512 -and $height -eq 512) "Expected 512x512 weapon sprite $file" }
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
    foreach ($field in 'label','description','jobString','reportString','tools/li/label') {
        if (!$n.SelectSingleNode($field)) { continue }
        $key = "$($n.LocalName)/$($n.defName).$($field.Replace('tools/li/label','tools.0.label'))"
        foreach ($locale in $lang.Keys) { Assert-Mesh $lang[$locale][$key] "Missing $locale $key" }
    }
}
foreach ($key in $plans.Keys) {
    $recipe = $local["RecipeDef/UD_Assemble_$key"]
    $index = $recipe.SelectNodes('ingredients/li[filter/customSummary]/preceding-sibling::li').Count
    $summary = "RecipeDef/$($recipe.defName).ingredients.$index.filter.customSummary"
    Assert-Mesh ($lang.ChineseSimplified[$summary] -ceq '航天级钢材' -and $lang.English[$summary] -ceq 'aerospace-grade steel') "Missing $summary"
}
foreach ($k in 'MeshName','MeshStatus','BandNodeStatus','BandNodeBuffer','BandNodeCharging','BandNodeReady','BandNodeBatteryMode','BandNodeOffline','OverCapacity','Transfer','NoMechanitor','Anchor','Escort','Paint','BlackIron','GreenCamo','DesertCamo','RedWhiteMecha','RefitFailed','TransferDesc','AnchorDesc','EscortDesc','PaintDesc',
        'CIWSAmmo','CIWSAmmoDesc','CIWSProxDesc','CIWSMounted','CargoModule','ChargingCount','ChargerOffline','ChargeHere','UndraftCharge','FullyCharged','NoChargingSlot','NewEnergyWaste',
        'MultiWeaponStat','MultiWeaponStatDesc','SecondaryAutoFire','SecondaryAutoFireDesc','SecondaryTarget','SecondaryTargetDesc','SecondaryClearTarget','SecondaryClearTargetDesc',
        'VOG40Ammo','VOG40AmmoDesc','VOG40EMPDesc','CaptainWeaponRestricted','CaptainUsableWeapons','CaptainUsableWeaponsValue','CaptainUsableWeaponsDesc') {
    Assert-Mesh $lang.English["Keyed/ICCT_$k"] "Missing ICCT_$k"
}
foreach ($locale in $lang.Keys) {
    Assert-Mesh ($lang[$locale]['Keyed/ICCT_NewEnergyWaste'] -cmatch 'x0%') "Missing $locale waste factor"
}
Assert-Mesh ($lang.ChineseSimplified['Keyed/UD_KeyCompleted'].Contains('将 {1} 的归属')) 'Key completion spacing'
"Localization OK ($($lang.English.Count) matching English and ChineseSimplified keys)"
'Tactical Mesh offline QA passed.'

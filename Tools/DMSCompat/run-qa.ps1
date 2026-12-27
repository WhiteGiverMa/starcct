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

# 1. About.xml zero hard dependency check
$aboutPath = Join-Path $root 'About\About.xml'
[xml]$aboutXml = Get-Content $aboutPath -Raw -Encoding utf8
$hardDeps = @($aboutXml.ModMetaData.modDependencies.li | ForEach-Object { $_.packageId })
$loadAfter = @($aboutXml.ModMetaData.loadAfter.li)
Assert-Check (-not ($hardDeps -contains 'Aoba.DeadManSwitch.Core')) 'About.xml has no hard dependency on Aoba.DeadManSwitch.Core'
Assert-Check (-not ($hardDeps -contains 'AOBA.Framework')) 'About.xml has no hard dependency on AOBA.Framework'
Assert-Check ($loadAfter -contains 'Aoba.DeadManSwitch.Core') 'About.xml loadAfter includes Aoba.DeadManSwitch.Core'
Assert-Check ($loadAfter -contains 'AOBA.Framework') 'About.xml loadAfter includes AOBA.Framework'

# 2. LoadFolders.xml structure check
$loadFoldersPath = Join-Path $root 'LoadFolders.xml'
Assert-Check (Test-Path $loadFoldersPath) 'LoadFolders.xml exists at repo root'
[xml]$lfXml = Get-Content $loadFoldersPath -Raw -Encoding utf8
$v17Nodes = @($lfXml.SelectNodes('/loadFolders/v1.7/li'))
Assert-Check ($v17Nodes.Count -ge 2) 'LoadFolders.xml <v1.7> has at least 2 entries'
Assert-Check ($v17Nodes[0].InnerText.Trim() -eq '/') 'LoadFolders.xml <v1.7> first entry is /'
$dmsEntry = $v17Nodes | Where-Object { $_.InnerText.Trim() -eq 'Compat/DMS' } | Select-Object -First 1
Assert-Check ($null -ne $dmsEntry) 'LoadFolders.xml <v1.7> contains Compat/DMS entry'
Assert-Check ($dmsEntry.GetAttribute('IfModActive') -eq 'Aoba.DeadManSwitch.Core,Aoba.DeadManSwitch.Core_steam') 'Compat/DMS entry uses exact IfModActive for DMS Core (local + steam)'
Assert-Check (Test-Path (Join-Path $root 'Compat\DMS\Patches')) 'Compat/DMS/Patches directory exists'

# 3. Validate all XML files under Compat/DMS/Patches and simulate real XPath 1.0 PatchOperationAdd
$patchFiles = @(Get-ChildItem (Join-Path $root 'Compat\DMS\Patches') -Filter '*.xml' -Recurse -File)
Assert-Check ($patchFiles.Count -ge 1) 'Compat/DMS/Patches contains at least one patch XML'

$mergedDefs = New-Object System.Xml.XmlDocument
$defsRoot = $mergedDefs.CreateElement('Defs')
[void]$mergedDefs.AppendChild($defsRoot)
foreach ($defFile in Get-ChildItem (Join-Path $root 'Defs\ThingDefs') -Filter 'AyameICCT_Weapons_*.xml' -File) {
    $doc = New-Object System.Xml.XmlDocument
    $doc.Load($defFile.FullName)
    foreach ($node in $doc.DocumentElement.ChildNodes) {
        if ($node.NodeType -eq [System.Xml.XmlNodeType]::Element) {
            [void]$defsRoot.AppendChild($mergedDefs.ImportNode($node, $true))
        }
    }
}

$expectedWeapons = @(
    'AyameICCT_VectorPDW',
    'AyameICCT_BolivarSMG',
    'AyameICCT_LingxingBR',
    'AyameICCT_CSLR4_SniperRifle',
    'AyameICCT_CSLR49_SniperRifle',
    'AyameICCT_MWM_AMR',
    'AyameICCT_MWM_AMR_Mounted',
    'AyameICCT_MWH_HeavyAMR',
    'AyameICCT_MWH_HeavyAMR_Mounted',
    'AyameICCT_MWSAC_Autocannon',
    'AyameICCT_MWSAC_Autocannon_Mounted'
)

$patchedWeapons = @{}
foreach ($pf in $patchFiles) {
    $pdoc = New-Object System.Xml.XmlDocument
    $pdoc.Load($pf.FullName)
    $ops = @($pdoc.SelectNodes('/Patch/Operation'))
    Assert-Check ($ops.Count -gt 0) "$($pf.Name) contains PatchOperation entries"
    foreach ($op in $ops) {
        $cls = $op.GetAttribute('Class')
        Assert-Check ($cls -eq 'PatchOperationAdd') "$($pf.Name) operation uses PatchOperationAdd"
        $xpath = $op.SelectSingleNode('xpath').InnerText.Trim()
        Assert-Check (-not $xpath.Contains('AyameICCT_RedCannon105mm')) "Patch does not target RedCannon105mm ($xpath)"
        $targets = $mergedDefs.SelectNodes('/' + $xpath)
        Assert-Check ($targets.Count -eq 1) "XPath hits exactly 1 node: $xpath"
        $targetNode = $targets[0]
        $parentDefName = $targetNode.ParentNode.SelectSingleNode('defName').InnerText.Trim()
        $existingTags = @($targetNode.SelectNodes('li') | ForEach-Object { $_.InnerText.Trim() })
        $addedTags = @($op.SelectNodes('value/li') | ForEach-Object { $_.InnerText.Trim() })
        Assert-Check ($addedTags.Count -gt 0) "$parentDefName adds at least 1 DMS tag"
        foreach ($tag in $addedTags) {
            Assert-Check (-not ($existingTags -contains $tag)) "$parentDefName does not duplicate existing tag '$tag'"
            $li = $mergedDefs.CreateElement('li')
            $li.InnerText = $tag
            [void]$targetNode.AppendChild($li)
        }
        $patchedWeapons[$parentDefName] = $addedTags
    }
}

foreach ($w in $expectedWeapons) {
    Assert-Check ($patchedWeapons.ContainsKey($w)) "Weapon $w is covered by Compat/DMS patch"
}
Assert-Check ($patchedWeapons.Count -eq $expectedWeapons.Count) "Exactly $($expectedWeapons.Count) weapons are patched (got $($patchedWeapons.Count))"

# 4. If DMS II is installed locally, verify patched weapons against live DMS II MechWeaponExtension configs
$dmsRaceDir = 'A:\SteamLibrary\steamapps\workshop\content\294100\3819799478\1.7\Defs\Things_Race'
if (Test-Path $dmsRaceDir) {
    $mechTags = @{}
    foreach ($rf in Get-ChildItem $dmsRaceDir -Filter '*.xml' -Recurse -File) {
        $rdoc = New-Object System.Xml.XmlDocument
        $rdoc.Load($rf.FullName)
        foreach ($td in $rdoc.SelectNodes('/Defs/ThingDef')) {
            $ext = $td.SelectSingleNode("modExtensions/li[@Class='Fortified.MechWeaponExtension']")
            if ($null -eq $ext) { continue }
            $efNode = $ext.SelectSingleNode('EnableWeaponFilter')
            $ef = if ($null -eq $efNode) { $true } else { $efNode.InnerText.Trim().ToLower() -eq 'true' }
            if (-not $ef) { continue }
            $dn = $td.SelectSingleNode('defName')?.InnerText?.Trim()
            if ([string]::IsNullOrEmpty($dn)) { $dn = $td.GetAttribute('Name') }
            $tags = @($ext.SelectNodes('UsableWeaponTags/li') | ForEach-Object { $_.InnerText.Trim() })
            $mechTags[$dn] = $tags
        }
    }

    function Get-MatchedMechs([string]$WeaponDefName) {
        $wNode = $mergedDefs.SelectSingleNode("/Defs/ThingDef[defName='$WeaponDefName']/weaponTags")
        $wTags = @($wNode.SelectNodes('li') | ForEach-Object { $_.InnerText.Trim() })
        $matched = @()
        foreach ($kv in $mechTags.GetEnumerator()) {
            foreach ($t in $wTags) {
                if ($kv.Value -contains $t) {
                    $matched += $kv.Key
                    break
                }
            }
        }
        return ($matched | Sort-Object)
    }

    $lingxingMechs = Get-MatchedMechs 'AyameICCT_LingxingBR'
    Assert-Check ($lingxingMechs -contains 'DMS_Mech_Soldat' -and $lingxingMechs -contains 'DMS_Mech_Sergeant' -and $lingxingMechs -contains 'DMS_Mech_BattleFrame') 'LingxingBR is equippable by mainline infantry mechs (Soldat, Sergeant, BattleFrame)'
    $cslr4Mechs = Get-MatchedMechs 'AyameICCT_CSLR4_SniperRifle'
    Assert-Check ($cslr4Mechs -contains 'DMS_Mech_Sniper' -and $cslr4Mechs -contains 'DMS_Mech_Jaeger' -and $cslr4Mechs -contains 'DMS_Mech_Pioneer') 'CSLR4 is equippable by sniper/marksman/pioneer mechs (Sniper, Jaeger, Pioneer)'
    $cslr49Mechs = Get-MatchedMechs 'AyameICCT_CSLR49_SniperRifle'
    Assert-Check ($cslr49Mechs -contains 'DMS_Mech_Sniper' -and $cslr49Mechs -contains 'DMS_Mech_Jaeger' -and $cslr49Mechs -contains 'DMS_Mech_Pioneer') 'CSLR49 is equippable by sniper/marksman/pioneer mechs (Sniper, Jaeger, Pioneer)'
}

Write-Output "DMS COMPAT QA TOTAL: $passCount PASS."

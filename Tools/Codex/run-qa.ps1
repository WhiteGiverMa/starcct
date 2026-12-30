$ErrorActionPreference = 'Stop'
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Push-Location $RepoRoot
try {
    Write-Output '=== 1. Release Build (0 warnings, 0 errors) ==='
    dotnet build Source\AyameICCT\AyameICCT.csproj -c Release -nr:false -p:UseSharedCompilation=false
    if ($LASTEXITCODE -ne 0) { throw "dotnet build failed with exit code $LASTEXITCODE" }

    Write-Output '=== 2. Validate XML files ==='
    if (Test-Path 'Defs\MainButtonDefs\UD_CodexButton.xml') {
        throw 'Obsolete bottom-bar MainButtonDef should be removed: Defs\MainButtonDefs\UD_CodexButton.xml'
    }
    $xmlFiles = @(
        'Defs\CodexDefs\UD_CodexRatings.xml',
        'Languages\ChineseSimplified\Keyed\UD_Codex.xml',
        'Languages\English\Keyed\UD_Codex.xml'
    )
    foreach ($f in $xmlFiles) {
        [xml]$doc = Get-Content -Raw -Encoding UTF8 $f
        if ($null -eq $doc.DocumentElement) { throw "Empty XML root in $f" }
        Write-Output "  OK XML: $f"
    }

    Write-Output '=== 3. Verify HTML Tier Editor parity & freshness ==='
    python Tools\Codex\generate_tier_editor.py --check
    if ($LASTEXITCODE -ne 0) { throw "generate_tier_editor.py --check failed" }

    @'
import json, re, pathlib, xml.etree.ElementTree as ET, glob

html_text = pathlib.Path('Tools/codex_tier_editor.html').read_text(encoding='utf-8')
m = re.search(r'const CODEX_ENTRIES = (\[.*?\]);', html_text, re.S)
assert m, 'CODEX_ENTRIES not found in HTML'
html_entries = json.loads(m.group(1).replace('<\\/', '</'))
html_defs = {e['defName']: e['category'] for e in html_entries}

# Independent verification directly from Defs/ThingDefs/*.xml
xml_defs = {}
skipped_defs = []
for p in sorted(glob.glob('Defs/**/*.xml', recursive=True)):
    root = ET.parse(p).getroot()
    for el in root:
        if el.tag != 'ThingDef' or el.attrib.get('Abstract', '').lower() == 'true':
            continue
        dn = (el.findtext('defName') or '').strip()
        parent = el.attrib.get('ParentName', '')
        cat = (el.findtext('category') or '').strip()
        if not cat:
            if parent == 'BaseBullet' or el.find('projectile') is not None: cat = 'Projectile'
            elif parent == 'BaseMechanoid' or el.find('race') is not None: cat = 'Pawn'
            elif parent in ('BuildingBase', 'BenchBase') or el.find('building') is not None: cat = 'Building'
            else: cat = 'Item'
        if cat not in ('Item', 'Building', 'Pawn', 'Plant') or el.find('projectile') is not None:
            skipped_defs.append(dn)
            continue
        if cat == 'Pawn': cls = 'Mechanoid'
        elif cat == 'Building': cls = 'Building'
        elif parent in ('BaseGun', 'BaseGunWithQuality', 'BaseHumanMakeableGun') or el.find('verbs') is not None: cls = 'Weapon'
        elif el.find('apparel') is not None or parent == 'ApparelBase': cls = 'Apparel'
        else: cls = 'Item'
        xml_defs[dn] = cls

assert html_defs == xml_defs, f'Mismatch! HTML-only={set(html_defs)-set(xml_defs)} XML-only={set(xml_defs)-set(html_defs)}'
print(f'Parity OK: {len(html_defs)} codex entries match exactly; {len(skipped_defs)} technical/projectile defs filtered out.')
for e in html_entries:
    print(f"  [{e['categoryZh']}] {e['defName']} -> {e['zhLabel']}")
'@ | python -
    if ($LASTEXITCODE -ne 0) { throw "HTML parity verification failed" }

    Write-Output '=== 4. Verify XML-referenced C# types in Assemblies\AyameICCT.dll ==='
    $types = ilspycmd -l c Assemblies\AyameICCT.dll
    if ($types | Select-String -SimpleMatch 'AyameICCT.MainButtonWorker_OpenCodex') {
        throw 'Removed MainButtonWorker_OpenCodex should not remain in AyameICCT.dll'
    }
    foreach ($t in @('AyameICCT.CodexRatingConfigDef', 'AyameICCT.CodexRatingEntry', 'AyameICCT.DefModExtension_CodexExcluded', 'AyameICCT.CodexRegistry', 'AyameICCT.Dialog_Codex', 'AyameICCT.Dialog_CodexTierGuide')) {
        if (-not ($types | Select-String -SimpleMatch $t)) {
            throw "Expected compiled type missing from AyameICCT.dll: $t"
        }
        Write-Output "  OK Type: $t"
    }

    Write-Output 'ALL CODEX QA CHECKS PASSED.'
}
finally {
    Pop-Location
}

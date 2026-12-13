using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;
using AyameICCT;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;

internal static class LingxingBRQaProgram
{
    private const string Root = @"G:\dev\starcct";
    private static readonly Regex PlaceholderRx = new Regex(@"\{[0-9]+\}", RegexOptions.Compiled);
    private static int passCount;

    public static int Main()
    {
        try
        {
            TestXmlDefs();
            TestLocalization();
            TestMuzzleFlashPatch();
            TestRuntimeCompAndFireControl();
            Console.WriteLine("LINGXINGBR C# QA PASSED: " + passCount + " checks.");
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("FAIL: " + ex);
            return 1;
        }
    }

    private static void Assert(bool condition, string message)
    {
        if (!condition)
        {
            throw new InvalidOperationException("Assertion failed: " + message);
        }
        passCount++;
        Console.WriteLine("PASS: " + message);
    }

    private static bool Near(float a, float b, float eps = 1e-4f) => Math.Abs(a - b) <= eps;

    private static XDocument LoadXDoc(string rel) => XDocument.Load(Path.Combine(Root, rel));

    private static XmlDocument LoadXmlDoc(string rel)
    {
        var doc = new XmlDocument();
        doc.Load(Path.Combine(Root, rel));
        return doc;
    }

    private static void TestXmlDefs()
    {
        XDocument doc = LoadXDoc(@"Defs\ThingDefs\AyameICCT_Weapons_LingxingBR.xml");
        List<XElement> defs = doc.Root.Elements("ThingDef").ToList();
        Assert(defs.Count == 2, "LingxingBR ThingDefs file defines exactly 2 ThingDefs (bullet + weapon)");

        XElement bullet = defs.Single(x => x.Element("defName")?.Value == "AyameICCT_LingxingBR_Bullet");
        XElement weapon = defs.Single(x => x.Element("defName")?.Value == "AyameICCT_LingxingBR");

        Assert(bullet.Attribute("ParentName")?.Value == "BaseBullet", "bullet inherits BaseBullet");
        Assert(bullet.Element("label")?.Value == "Lingxing battle rifle bullet", "bullet English label");
        XElement proj = bullet.Element("projectile");
        Assert(proj.Element("damageDef")?.Value == "Bullet", "bullet damageDef is Bullet");
        Assert(proj.Element("damageAmountBase")?.Value == "15", "bullet damage is 15");
        Assert(proj.Element("armorPenetrationBase")?.Value == "0.36", "bullet AP is 0.36");
        Assert(proj.Element("stoppingPower")?.Value == "1.0", "bullet stoppingPower is 1.0");
        Assert(proj.Element("speed")?.Value == "85", "bullet speed is 85");

        Assert(weapon.Attribute("ParentName")?.Value == "BaseHumanMakeableGun", "weapon inherits BaseHumanMakeableGun");
        Assert(weapon.Element("label")?.Value == "Lingxing battle rifle", "weapon English label");
        string desc = weapon.Element("description")?.Value ?? "";
        Assert(desc.Contains("QBU-88") && desc.Contains("RM-277") && desc.Contains("Information Fire Control") && desc.Contains("<color=#"),
            "weapon English description preserves lore and highlighted special mechanics");

        XElement gd = weapon.Element("graphicData");
        Assert(gd.Element("texPath")?.Value == "Things/Item/Equipment/WeaponRanged/LingxingBR"
            && gd.Element("graphicClass")?.Value == "Graphic_Single"
            && gd.Element("drawSize")?.Value == "1.00",
            "weapon graphicData texPath, Graphic_Single, and calibrated drawSize 1.00");

        Assert(weapon.Element("soundInteract")?.Value == "Interact_Rifle", "weapon soundInteract is Interact_Rifle");
        Assert(weapon.Element("comps").Elements("li").Single().Attribute("Class")?.Value == "AyameICCT.CompProperties_LingxingBR",
            "weapon declares CompProperties_LingxingBR");

        XElement rm = weapon.Element("recipeMaker");
        Assert(rm.Element("researchPrerequisite")?.Value == "PrecisionRifling", "weapon requires PrecisionRifling");
        Assert(rm.Element("skillRequirements")?.Element("Crafting")?.Value == "6", "weapon requires Crafting 6");
        Assert(rm.Element("displayPriority")?.Value == "425", "weapon displayPriority is 425");

        var expectedStats = new Dictionary<string, string>
        {
            ["WorkToMake"] = "52000",
            ["Mass"] = "3.1",
            ["MaxHitPoints"] = "150",
            ["Beauty"] = "4",
            ["SellPriceFactor"] = "0.8",
            ["RangedWeapon_Cooldown"] = "0.55",
            ["AccuracyTouch"] = "0.78",
            ["AccuracyShort"] = "0.86",
            ["AccuracyMedium"] = "0.88",
            ["AccuracyLong"] = "0.72",
        };
        foreach (var kv in expectedStats)
        {
            Assert(weapon.Element("statBases").Element(kv.Key)?.Value == kv.Value, "statBase " + kv.Key + " = " + kv.Value);
        }

        var expectedCost = new Dictionary<string, string>
        {
            ["Steel"] = "50",
            ["ComponentIndustrial"] = "8",
            ["AyameICCT_PlasticGranule"] = "240",
            ["Chemfuel"] = "8",
        };
        foreach (var kv in expectedCost)
        {
            Assert(weapon.Element("costList").Element(kv.Key)?.Value == kv.Value, "costList " + kv.Key + " = " + kv.Value);
        }

        XElement verb = weapon.Element("verbs").Elements("li").Single();
        Assert(verb.Element("verbClass")?.Value == "Verb_Shoot", "verbClass is Verb_Shoot");
        Assert(verb.Element("defaultProjectile")?.Value == "AyameICCT_LingxingBR_Bullet", "defaultProjectile matches bullet");
        Assert(verb.Element("warmupTime")?.Value == "0.65", "warmupTime is 0.65");
        Assert(verb.Element("range")?.Value == "34", "range is 34");
        Assert(verb.Element("soundCast")?.Value == "Shot_AssaultRifle", "soundCast is Shot_AssaultRifle");
        Assert(verb.Element("soundCastTail")?.Value == "GunTail_Medium", "soundCastTail is GunTail_Medium");
        Assert(verb.Element("muzzleFlashScale")?.Value == "8", "muzzleFlashScale is 8");

        Assert(weapon.Element("weaponTags").Attribute("Inherit")?.Value == "False"
            && weapon.Element("weaponTags").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "IndustrialGunAdvanced", "AssaultRifle" }),
            "weaponTags are IndustrialGunAdvanced + AssaultRifle");
    }

    private static void TestLocalization()
    {
        XDocument zhDef = LoadXDoc(@"Languages\ChineseSimplified\DefInjected\ThingDef\AyameICCT_Weapons_LingxingBR.xml");
        XDocument enDef = LoadXDoc(@"Languages\English\DefInjected\ThingDef\AyameICCT_Weapons_LingxingBR.xml");
        var zhDefKeys = zhDef.Root.Elements().Select(e => e.Name.LocalName).ToList();
        var enDefKeys = enDef.Root.Elements().Select(e => e.Name.LocalName).ToList();
        Assert(zhDefKeys.SequenceEqual(enDefKeys) && zhDefKeys.Count == 3, "DefInjected Chinese/English keys match exactly (3 keys)");
        foreach (string k in zhDefKeys)
        {
            string zhVal = zhDef.Root.Element(k).Value;
            string enVal = enDef.Root.Element(k).Value;
            Assert(!string.IsNullOrWhiteSpace(zhVal) && !string.IsNullOrWhiteSpace(enVal), "DefInjected non-empty for " + k);
            Assert(Placeholders(zhVal).SequenceEqual(Placeholders(enVal)), "DefInjected placeholders match for " + k);
        }
        Assert(zhDef.Root.Element("AyameICCT_LingxingBR.label").Value == "凌星战斗步枪", "Chinese label is 凌星战斗步枪");
        Assert(zhDef.Root.Element("AyameICCT_LingxingBR.description").Value.Contains("不知道为什么你打不开它"), "Chinese description preserves full-auto lore");

        XDocument zhKeyed = LoadXDoc(@"Languages\ChineseSimplified\Keyed\AyameICCT.xml");
        XDocument enKeyed = LoadXDoc(@"Languages\English\Keyed\AyameICCT.xml");
        var zhAll = zhKeyed.Root.Elements().Select(e => e.Name.LocalName).ToList();
        var enAll = enKeyed.Root.Elements().Select(e => e.Name.LocalName).ToList();
        Assert(zhAll.SequenceEqual(enAll), "Keyed AyameICCT.xml Chinese/English key lists match 100%");
        foreach (string k in new[] { "AyameICCT_LingxingBR_SemiAuto", "AyameICCT_LingxingBR_SemiAutoDesc", "AyameICCT_LingxingBR_FullAutoLocked" })
        {
            string zhVal = zhKeyed.Root.Element(k)?.Value;
            string enVal = enKeyed.Root.Element(k)?.Value;
            Assert(!string.IsNullOrWhiteSpace(zhVal) && !string.IsNullOrWhiteSpace(enVal), "Keyed non-empty for " + k);
            Assert(Placeholders(zhVal).SequenceEqual(Placeholders(enVal)), "Keyed placeholders match for " + k);
        }
    }

    private static IEnumerable<string> Placeholders(string text)
    {
        return PlaceholderRx.Matches(text).Cast<Match>().Select(m => m.Value).OrderBy(v => v, StringComparer.Ordinal);
    }

    private static void SetMuzzleMod(bool active)
    {
        AccessTools.Field(typeof(Prefs), "data").SetValue(null, new PrefsData());
        FieldInfo field = AccessTools.Field(typeof(ModLister), "mods");
        var list = new List<ModMetaData>();
        var byId = new Dictionary<string, List<ModMetaData>>();
        var byIgnore = new Dictionary<string, List<ModMetaData>>();
        var activeHash = new HashSet<string>();
        if (active)
        {
            var meta = (ModMetaData)RuntimeHelpers.GetUninitializedObject(typeof(ModMetaData));
            Type innerType = AccessTools.Inner(typeof(ModMetaData), "ModMetaDataInternal");
            object inner = RuntimeHelpers.GetUninitializedObject(innerType);
            AccessTools.Field(innerType, "name").SetValue(inner, "Muzzle Flash");
            AccessTools.Field(innerType, "packageId").SetValue(inner, "IssacZhuang.MuzzleFlash");
            AccessTools.Field(typeof(ModMetaData), "meta").SetValue(meta, inner);
            AccessTools.Field(typeof(ModMetaData), "packageIdLowerCase")?.SetValue(meta, "issaczhuang.muzzleflash");
            AccessTools.Field(typeof(ModMetaData), "active")?.SetValue(meta, true);
            list.Add(meta);
            byId["issaczhuang.muzzleflash"] = new List<ModMetaData> { meta };
            byIgnore["issaczhuang.muzzleflash"] = new List<ModMetaData> { meta };
            activeHash.Add("issaczhuang.muzzleflash");
        }
        field.SetValue(null, list);
        AccessTools.Field(typeof(ModLister), "modsByPackageId")?.SetValue(null, byId);
        AccessTools.Field(typeof(ModLister), "modsByPackageIdIgnorePostfix")?.SetValue(null, byIgnore);
        AccessTools.Field(typeof(ModsConfig), "activeModsHashSet")?.SetValue(null, activeHash);
        Type cfgDataType = AccessTools.Inner(typeof(ModsConfig), "ModsConfigData");
        if (cfgDataType != null)
        {
            object cfgData = RuntimeHelpers.GetUninitializedObject(cfgDataType);
            AccessTools.Field(cfgDataType, "activeMods")?.SetValue(cfgData, activeHash.ToList());
            AccessTools.Field(typeof(ModsConfig), "data")?.SetValue(null, cfgData);
        }
    }

    private static void TestMuzzleFlashPatch()
    {
        XmlDocument patchDoc = LoadXmlDoc(@"Patches\AyameICCT_MuzzleFlash.xml");
        XmlNodeList ops = patchDoc.SelectNodes("Patch/Operation");
        XmlNode lxOp = null;
        foreach (XmlNode op in ops)
        {
            if (op.InnerXml.Contains("AyameICCT_LingxingBR"))
            {
                lxOp = op;
                break;
            }
        }
        Assert(lxOp != null, "MuzzleFlash patch contains operation for AyameICCT_LingxingBR");

        foreach (bool existing in new[] { false, true })
        {
            var doc = new XmlDocument();
            doc.LoadXml(existing
                ? "<Defs><ThingDef><defName>AyameICCT_LingxingBR</defName><modExtensions><li Class=\"QA.Existing\" /></modExtensions></ThingDef></Defs>"
                : "<Defs><ThingDef><defName>AyameICCT_LingxingBR</defName></ThingDef></Defs>");
            SetMuzzleMod(true);
            PatchOperation patch = DirectXmlToObject.ObjectFromXml<PatchOperation>(lxOp, false);
            Assert(patch.Apply(doc), "LingxingBR MuzzleFlash patch applies with modExtensions " + (existing ? "present" : "absent"));
            XmlNode props = doc.SelectSingleNode("Defs/ThingDef/modExtensions/li[@Class='MuzzleFlash.MuzzleFlashProps']");
            Assert(props != null
                && props["type"].InnerText == "All"
                && props["def"].InnerText == "MF_StandardMuzzleFalsh"
                && props["drawSize"].InnerText == "(1.2,0.9)"
                && props["offsets"].FirstChild.InnerText == "(0.45,0.01)",
                "LingxingBR MuzzleFlash props, size (1.2,0.9) and offset (0.45,0.01) exact with modExtensions " + (existing ? "present" : "absent"));
            Assert(!existing || doc.SelectSingleNode("Defs/ThingDef/modExtensions/li[@Class='QA.Existing']") != null,
                "existing modExtensions preserved for LingxingBR");
        }

        var inactiveDoc = new XmlDocument();
        inactiveDoc.LoadXml("<Defs><ThingDef><defName>AyameICCT_LingxingBR</defName></ThingDef></Defs>");
        string before = inactiveDoc.OuterXml;
        SetMuzzleMod(false);
        PatchOperation noModPatch = DirectXmlToObject.ObjectFromXml<PatchOperation>(lxOp, false);
        noModPatch.Apply(inactiveDoc);
        Assert(inactiveDoc.OuterXml == before, "LingxingBR MuzzleFlash patch is a no-op when Muzzle Flash is inactive");
    }

    private static ThingWithComps MakeWeaponWithComp(ThingComp comp, StatDef[] accStats, float[] accVals)
    {
        var def = new ThingDef
        {
            defName = comp is CompLingxingBR ? "AyameICCT_LingxingBR" : "AyameICCT_CSLR4_SniperRifle",
            equipmentType = EquipmentType.Primary,
            statBases = new List<StatModifier>()
        };
        for (int i = 0; i < accStats.Length; i++)
        {
            def.statBases.Add(new StatModifier { stat = accStats[i], value = accVals[i] });
        }
        var thing = (ThingWithComps)RuntimeHelpers.GetUninitializedObject(typeof(ThingWithComps));
        thing.def = def;
        comp.parent = thing;
        AccessTools.Field(typeof(ThingWithComps), "comps").SetValue(thing, new List<ThingComp> { comp });
        return thing;
    }

    private static StatDef MakeAccuracyStat(string name)
    {
        var stat = new StatDef { defName = name, defaultBaseValue = 1f, minValue = 0f, maxValue = 1f, workerClass = typeof(StatWorker) };
        AccessTools.Field(typeof(StatDef), "workerInt").SetValue(stat, new StatWorker());
        stat.Worker.InitSetStat(stat);
        return stat;
    }

    private static void TestRuntimeCompAndFireControl()
    {
        StatDefOf.AccuracyTouch = MakeAccuracyStat("AccuracyTouch");
        StatDefOf.AccuracyShort = MakeAccuracyStat("AccuracyShort");
        StatDefOf.AccuracyMedium = MakeAccuracyStat("AccuracyMedium");
        StatDefOf.AccuracyLong = MakeAccuracyStat("AccuracyLong");
        StatDef[] stats = { StatDefOf.AccuracyTouch, StatDefOf.AccuracyShort, StatDefOf.AccuracyMedium, StatDefOf.AccuracyLong };

        var lxComp = new CompLingxingBR();
        ThingWithComps lingxing = MakeWeaponWithComp(lxComp, stats, new[] { 0.78f, 0.86f, 0.88f, 0.72f });
        var csComp = new CompCSLR4();
        ThingWithComps cslr4 = MakeWeaponWithComp(csComp, stats, new[] { 0.80f, 0.91f, 0.92f, 0.93f });

        Assert(InformationFireControl.HasNetworkWeapon(lingxing), "InformationFireControl recognizes CompLingxingBR as a network weapon");
        Assert(InformationFireControl.HasNetworkWeapon(cslr4), "InformationFireControl still recognizes CompCSLR4 as a network weapon");

        // Verify disabled fire-selector gizmo for player pawn vs hidden for non-player pawn
        var playerFaction = (Faction)RuntimeHelpers.GetUninitializedObject(typeof(Faction));
        var enemyFaction = (Faction)RuntimeHelpers.GetUninitializedObject(typeof(Faction));
        AccessTools.Field(typeof(Faction), "loadID").SetValue(playerFaction, 1);
        AccessTools.Field(typeof(Faction), "loadID").SetValue(enemyFaction, 2);
        AccessTools.Field(typeof(Faction), "relations").SetValue(playerFaction, new List<FactionRelation>());
        AccessTools.Field(typeof(Faction), "relations").SetValue(enemyFaction, new List<FactionRelation>());

        var world = (RimWorld.Planet.World)RuntimeHelpers.GetUninitializedObject(typeof(RimWorld.Planet.World));
        var fm = (FactionManager)RuntimeHelpers.GetUninitializedObject(typeof(FactionManager));
        AccessTools.Field(typeof(FactionManager), "ofPlayer").SetValue(fm, playerFaction);
        world.factionManager = fm;
        var game = (Game)RuntimeHelpers.GetUninitializedObject(typeof(Game));
        AccessTools.Field(typeof(Game), "worldInt").SetValue(game, world);
        Current.Game = game;

        Pawn playerPawn = MakePawn(playerFaction, lingxing, new IntVec3(0, 0, 0));
        Pawn enemyPawn = MakePawn(enemyFaction, lingxing, new IntVec3(20, 0, 0));

        MethodInfo appendMethod = AccessTools.Method(typeof(AyameICCTMod).Assembly.GetType("AyameICCT.LingxingBRIntegration"), "AppendGizmos");
        var playerGizmos = ((IEnumerable<Gizmo>)appendMethod.Invoke(null, new object[] { playerPawn.equipment })).ToList();
        Assert(playerGizmos.Count == 1, "player pawn holding LingxingBR gets 1 fire-selector gizmo");
        var cmd = playerGizmos[0] as Command_Action;
        Assert(cmd != null && cmd.Disabled && !string.IsNullOrEmpty(cmd.disabledReason),
            "LingxingBR fire-selector gizmo is disabled with a locked-full-auto reason");

        var enemyGizmos = ((IEnumerable<Gizmo>)appendMethod.Invoke(null, new object[] { enemyPawn.equipment })).ToList();
        Assert(enemyGizmos.Count == 0, "non-player pawn holding LingxingBR gets 0 fire-selector gizmos");

        // Verify InformationFireControl sharing between CSLR4 (provider) and LingxingBR (shooter)
        var map = (Map)RuntimeHelpers.GetUninitializedObject(typeof(Map));
        var mapPawns = (MapPawns)RuntimeHelpers.GetUninitializedObject(typeof(MapPawns));
        Pawn provider = MakePawn(playerFaction, cslr4, new IntVec3(0, 0, 0));
        Pawn target = MakePawn(enemyFaction, null, new IntVec3(25, 0, 0));
        AccessTools.Field(typeof(MapPawns), "pawnsSpawned").SetValue(mapPawns, new List<Pawn> { playerPawn, provider, target });
        map.mapPawns = mapPawns;
        AccessTools.Field(typeof(Thing), "mapIndexOrState").SetValue(playerPawn, (sbyte)0);
        AccessTools.Field(typeof(Thing), "mapIndexOrState").SetValue(provider, (sbyte)0);
        AccessTools.Field(typeof(Thing), "mapIndexOrState").SetValue(target, (sbyte)0);
        AccessTools.Field(typeof(Game), "maps").SetValue(game, new List<Map> { map });

        // Set provider stance aiming at target with CSLR4 (medium accuracy 0.92 > 0.89 baseline -> positive bonus!)
        var verb = (Verb)RuntimeHelpers.GetUninitializedObject(typeof(Verb_Shoot));
        verb.verbTracker = new VerbTracker(new CompEquippable { parent = cslr4 });
        var warmup = (Stance_Warmup)RuntimeHelpers.GetUninitializedObject(typeof(Stance_Warmup));
        warmup.verb = verb;
        warmup.focusTarg = new LocalTargetInfo(target);
        provider.stances.curStance = warmup;

        float bonus = InformationFireControl.GetBonus(playerPawn, new LocalTargetInfo(target), out int providers);
        float expected = Mathf.Clamp01((0.92f - 0.89f) / (1f - 0.89f)) * 0.05f;
        Assert(providers == 1 && Near(bonus, expected, 0.001f),
            $"LingxingBR shooter receives InformationFireControl bonus ({bonus:P2} vs {expected:P2}) from friendly CSLR4 provider");

        // Verify high-accuracy LingxingBR (e.g. Masterwork-boosted 0.98) can also act as provider for CSLR4 shooter
        ThingWithComps lxHighAcc = MakeWeaponWithComp(new CompLingxingBR(), stats, new[] { 0.95f, 0.98f, 0.98f, 0.95f });
        Pawn lxProvider = MakePawn(playerFaction, lxHighAcc, new IntVec3(0, 0, 0));
        AccessTools.Field(typeof(Thing), "mapIndexOrState").SetValue(lxProvider, (sbyte)0);
        var lxVerb = (Verb)RuntimeHelpers.GetUninitializedObject(typeof(Verb_Shoot));
        lxVerb.verbTracker = new VerbTracker(new CompEquippable { parent = lxHighAcc });
        var lxWarmup = (Stance_Warmup)RuntimeHelpers.GetUninitializedObject(typeof(Stance_Warmup));
        lxWarmup.verb = lxVerb;
        lxWarmup.focusTarg = new LocalTargetInfo(target);
        lxProvider.stances.curStance = lxWarmup;
        AccessTools.Field(typeof(MapPawns), "pawnsSpawned").SetValue(mapPawns, new List<Pawn> { provider, lxProvider, target });

        float bonusToCslr4 = InformationFireControl.GetBonus(provider, new LocalTargetInfo(target), out int lxProviders);
        float expectedLx = Mathf.Clamp01((0.98f - 0.89f) / (1f - 0.89f)) * 0.05f;
        Assert(lxProviders == 1 && Near(bonusToCslr4, expectedLx, 0.001f),
            $"LingxingBR acts as InformationFireControl provider for friendly CSLR4 shooter ({bonusToCslr4:P2} vs {expectedLx:P2})");
    }

    private static Pawn MakePawn(Faction faction, ThingWithComps primary, IntVec3 pos)
    {
        var pawn = (Pawn)RuntimeHelpers.GetUninitializedObject(typeof(Pawn));
        AccessTools.Field(typeof(Thing), "factionInt").SetValue(pawn, faction);
        AccessTools.Field(typeof(Thing), "positionInt").SetValue(pawn, pos);
        var eq = (Pawn_EquipmentTracker)RuntimeHelpers.GetUninitializedObject(typeof(Pawn_EquipmentTracker));
        eq.pawn = pawn;
        var container = new ThingOwner<ThingWithComps>(eq);
        if (primary != null)
        {
            AccessTools.Field(typeof(ThingOwner<ThingWithComps>), "innerList").SetValue(container, new List<ThingWithComps> { primary });
        }
        AccessTools.Field(typeof(Pawn_EquipmentTracker), "equipment").SetValue(eq, container);
        pawn.equipment = eq;
        var stances = (Pawn_StanceTracker)RuntimeHelpers.GetUninitializedObject(typeof(Pawn_StanceTracker));
        stances.pawn = pawn;
        pawn.stances = stances;
        var health = (Pawn_HealthTracker)RuntimeHelpers.GetUninitializedObject(typeof(Pawn_HealthTracker));
        AccessTools.Field(typeof(Pawn_HealthTracker), "healthState").SetValue(health, PawnHealthState.Mobile);
        pawn.health = health;
        return pawn;
    }
}

#nullable disable
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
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
using RimWorld.Planet;
using UnityEngine;
using Verse;
using Verse.AI;

internal static class Program
{
    public static void Main()
    {
        RedGunQa.Run(Check);
    }

    private static void Check(bool condition, string text)
    {
        if (!condition) throw new InvalidOperationException(text);
        Console.WriteLine("PASS: " + text);
    }
}

internal static class RedGunQa
{
    private const string Root = @"G:\dev\starcct";
    private const string GameRoot = @"A:\SteamLibrary\steamapps\common\RimWorld";
    private const string WeaponName = "UD_RedCannon105mm";
    private const string HEATName = "UD_RedCannon_HEAT";
    private const string HEName = "UD_RedCannon_HE";
    private const string CSLR4Name = "UD_CSLR4_SniperRifle";

    private static Action<bool, string> check;
    private static int count;
    private static Faction player;
    private static Faction enemy;
    private static ThingDef weaponDef;
    private static ThingDef heatDef;
    private static ThingDef heDef;
    private static ThingDef cslr4Def;
    private static ThingDef pawnDef;
    private static ThingDef diabolusDef;
    private static ThingDef targetDef;
    private static ThingDef cannonDef;
    private static RecipeDef vanillaRecipe;
    private static RecipeDef dmsRecipe;
    private static PawnKindDef pawnKind;
    private static PawnKindDef diabolusKind;
    private static TerrainDef terrainDef;
    private static int nextMapId;
    private static int equipmentAddedNotifications;
    private static LoadedLanguage english;

    private static void Assert(bool condition, string text)
    {
        count++;
        check(condition, "redgun: " + text);
    }

    private static bool Near(float actual, float expected, float epsilon = 0.0001f)
        => Math.Abs(actual - expected) <= epsilon;

    internal static void Run(Action<bool, string> assertion)
    {
        check = assertion;
        TestXmlAndLocalization();
        PrepareNativeEnvironment();
        TestGraphicResolution();
        TestNativeDefsAndStats();
        TestAmmoPaintGizmosAndScribe();
        TestEquipmentRules();
        TestHighPressureMisfire();
        TestInformationFireControl();
        TestProjectileEffects();
        TestDiabolusWeaponLoop();
        TestOptionalPatches();
        Console.WriteLine($"REDGUN TOTAL: {count} PASS.");
    }

    private static void TestXmlAndLocalization()
    {
        foreach (string file in Directory.EnumerateFiles(Path.Combine(Root, "Defs"), "*.xml", SearchOption.AllDirectories)
            .Concat(Directory.EnumerateFiles(Path.Combine(Root, "Patches"), "*.xml", SearchOption.AllDirectories))
            .Concat(Directory.EnumerateFiles(Path.Combine(Root, "Languages"), "*.xml", SearchOption.AllDirectories)))
        {
            XDocument.Load(file);
        }
        Assert(true, "all runtime Def, patch and localization XML is well formed");

        XElement root = XDocument.Load(Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_RedGun105mm.xml")).Root;
        XElement weapon = root.Elements("ThingDef").Single(x => x.Element("defName")?.Value == WeaponName);
        XElement heat = root.Elements("ThingDef").Single(x => x.Element("defName")?.Value == HEATName);
        XElement he = root.Elements("ThingDef").Single(x => x.Element("defName")?.Value == HEName);
        Assert(weapon.Attribute("ParentName")?.Value == "BaseGun", "weapon inherits BaseGun without the quality inheritance chain");
        Assert(weapon.Element("graphicData").Element("drawSize").Value == "3.5", "drawSize 3.5 keeps the 105mm cannon shorter than the 125mm reference");
        Assert(weapon.Element("destroyOnDrop").Value == "false", "Red Cannon never destroys on drop");
        Assert(weapon.Element("generateCommonality").Value == "0", "Red Cannon is excluded from ordinary random pawn weapon generation");
        Assert(weapon.Element("comps").Elements("li").Single().Attribute("Class")?.Value == "AyameICCT.CompProperties_RedGun", "self-contained Red Cannon comp has no external mod class dependency");
        Assert(weapon.Element("comps").Descendants("compClass").All(x => x.Value != "CompQuality") && !weapon.Element("comps").Elements("li").Any(x => x.Attribute("Class")?.Value == "CompQuality"), "Red Cannon XML declares no CompQuality");
        Assert(weapon.Element("tradeTags").Elements("li").Single().Value == "WeaponRanged", "Red Cannon retains the trader ranged-weapon tag without biocoding");
        Assert(!root.Descendants("modExtensions").Any(x => x.Value.Contains("Fortified.")), "base defs do not hard-reference FFF extension classes");

        var expectedStats = new Dictionary<string, string>
        {
            ["WorkToMake"] = "141000", ["Mass"] = "126", ["MaxHitPoints"] = "325",
            ["Beauty"] = "5", ["SellPriceFactor"] = "1.0", ["RangedWeapon_Cooldown"] = "4.2",
            ["AccuracyTouch"] = "0.85", ["AccuracyShort"] = "1.00",
            ["AccuracyMedium"] = "1.00", ["AccuracyLong"] = "1.00"
        };
        foreach (var pair in expectedStats)
            Assert(weapon.Element("statBases").Element(pair.Key)?.Value == pair.Value, "weapon stat " + pair.Key + " = " + pair.Value);
        Assert(weapon.Element("statBases").Element("WorkToMake").Value == (2350 * 60).ToString(CultureInfo.InvariantCulture), "2350 work is encoded as 141000 native ticks");
        var costs = new Dictionary<string, string>
        {
            ["Plasteel"] = "280", ["ComponentIndustrial"] = "17",
            ["ReinforcedBarrel"] = "3", ["ComponentSpacer"] = "6"
        };
        Assert(weapon.Element("costList").Elements().Count() == costs.Count, "exactly four recipe ingredients");
        foreach (var pair in costs)
            Assert(weapon.Element("costList").Element(pair.Key)?.Value == pair.Value, "recipe cost " + pair.Key + " = " + pair.Value);
        Assert(weapon.Element("costList").Element("Steel") == null && weapon.Element("costList").Element("WoodLog") == null, "ordinary steel and wood are never accepted");
        Assert(weapon.Element("recipeMaker") == null, "BaseGun provides no inherited recipeMaker; only the explicit RecipeDef generates the weapon");
        Assert(!File.Exists(Path.Combine(Root, @"Patches\UD_RedCannon_DMS.xml")), "obsolete DMS replacement patch is removed");
        XElement recipe = XDocument.Load(Path.Combine(Root, @"Defs\RecipeDefs\UD_Recipes_RedGun105mm.xml")).Root.Element("RecipeDef");
        Assert(recipe.Element("defName").Value == "UD_Make_RedCannon105mm" && recipe.Element("workAmount").Value == "141000", "explicit recipe has the expected defName and 141000 work amount");
        Assert(recipe.Element("workSpeedStat").Value == "GeneralLaborSpeed" && recipe.Element("workSkill").Value == "Crafting" && recipe.Element("unfinishedThingDef").Value == "UnfinishedGun", "explicit recipe matches native human gun-making work, skill and unfinished ThingDef");
        Assert(recipe.Element("effectWorking").Value == "Smith" && recipe.Element("soundWorking").Value == "Recipe_Smith" && recipe.Element("researchPrerequisites").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "UD_MainBattleWeapons", "SniperTurret" }) && recipe.Element("skillRequirements").Element("Crafting").Value == "10", "explicit recipe keeps smithing effects, sound, research and Crafting 10");
        Assert(recipe.Element("allowMixingIngredients").Value == "true", "explicit recipe enables arbitrary-ratio ingredient mixing");
        XElement steelFilter = recipe.Element("ingredients").Elements("li").First().Element("filter");
        Assert(steelFilter.Element("customSummary").Value == "aerospace-grade steel" && steelFilter.Element("thingDefs").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "Plasteel", "Tungsteel" }), "aerospace steel filter contains Plasteel and optional Tungsteel");
        Assert(steelFilter.Element("thingDefs").Elements("li").Single(x => x.Value == "Tungsteel").Attribute("MayRequire")?.Value == "Aoba.DeadManSwitch.Core", "Tungsteel is included only when DMS Core is active");
        Assert(recipe.Element("recipeUsers").Elements("li").Single(x => x.Value == "DMS_TableMachinePrinter").Attribute("MayRequire")?.Value == "Aoba.DeadManSwitch.Core", "DMS machine printer is an optional recipe user");
        Assert(recipe.Element("fixedIngredientFilter").Element("thingDefs").Elements("li").Any(x => x.Value == "Tungsteel") && recipe.Element("defaultIngredientFilter").Element("thingDefs").Elements("li").Any(x => x.Value == "Tungsteel"), "fixed and default filters both allow the optional aerospace steels");
        Assert(recipe.Element("products").Element(WeaponName).Value == "1", "explicit recipe produces one Red Cannon");
        Assert(weapon.Element("verbs").Elements("li").Count() == 1, "one persistent primary verb handles both ammunition types");
        XElement verb = weapon.Element("verbs").Element("li");
        Assert(verb.Element("verbClass").Value == "AyameICCT.Verb_RedGunShoot", "primary verb uses the per-instance projectile selector");
        Assert(verb.Element("defaultProjectile").Value == HEATName && verb.Element("warmupTime").Value == "2.3" && verb.Element("range").Value == "56", "default HEAT, 2.3s warmup and range 56");
        Assert(verb.Element("soundCast").Value == "UD_RedCannon105mm_Shot" && verb.Element("muzzleFlashScale").Value == "20", "custom Red Cannon firing sound and heavy muzzle flash avoid DMS dependencies");
        XElement soundsRoot = XDocument.Load(Path.Combine(Root, @"Defs\SoundDefs\UD_Sounds_Weapons.xml")).Root;
        Assert(soundsRoot.Elements("SoundDef").Any(x => x.Element("defName")?.Value == "UD_RedCannon105mm_Shot")
            && soundsRoot.Elements("SoundDef").Any(x => x.Element("defName")?.Value == "UD_CSLR4_ScoutShot"),
            "custom weapon SoundDefs are declared for Red Cannon and CS/LR4");
        Assert(Directory.GetFiles(Path.Combine(Root, @"Sounds\AyameICCT\RedCannon105mm"), "*.wav").Length == 2
            && Directory.GetFiles(Path.Combine(Root, @"Sounds\AyameICCT\CSLR4"), "*.wav").Length == 3,
            "custom mono WAV firing clips exist for Red Cannon (2) and CS/LR4 (3)");

        var heatExpected = new Dictionary<string, string>
        {
            ["damageDef"] = "Bullet", ["damageAmountBase"] = "105",
            ["armorPenetrationBase"] = "1.30", ["stoppingPower"] = "8.0", ["speed"] = "110"
        };
        foreach (var pair in heatExpected)
            Assert(heat.Element("projectile").Element(pair.Key)?.Value == pair.Value, "HEAT " + pair.Key + " = " + pair.Value);
        Assert(heat.Element("thingClass").Value == "AyameICCT.Projectile_RedGunHEAT", "HEAT uses the custom direct-hit plus cone projectile");
        Assert(heat.Element("label").Value == "105mm HEAT round", "HEAT projectile label is exact");
        var heExpected = new Dictionary<string, string>
        {
            ["damageDef"] = "UD_RedCannonHE", ["damageAmountBase"] = "65",
            ["armorPenetrationBase"] = "0.65", ["stoppingPower"] = "5.0", ["explosionRadius"] = "3"
        };
        foreach (var pair in heExpected)
            Assert(he.Element("projectile").Element(pair.Key)?.Value == pair.Value, "HE " + pair.Key + " = " + pair.Value);
        Assert(he.Element("projectile").Element("explosionDamageFalloff").Value == "false", "HE keeps flat 65 damage throughout its circular radius");
        XElement coneDamage = root.Elements("DamageDef").Single(x => x.Element("defName")?.Value == "UD_RedCannonCone");
        XElement heDamage = root.Elements("DamageDef").Single(x => x.Element("defName")?.Value == "UD_RedCannonHE");
        Assert(coneDamage.Element("defaultDamage").Value == "52" && coneDamage.Element("defaultStoppingPower").Value == "4.0" && coneDamage.Element("defaultArmorPenetration").Value == "0.65", "cone aftereffect is 52 damage / 4.0 stopping / 65% penetration");
        Assert(coneDamage.Element("isExplosive").Value == "true" && coneDamage.Element("explosionCellFleck").Value == "BlastDry", "HEAT cone damage is explosive and uses the vanilla BlastDry cell fleck");
        Assert(coneDamage.Element("explosionColorCenter").Value == "(1, 0.5, 0.3)" && coneDamage.Element("explosionColorEdge").Value == "(0.6, 0.5, 0.4)", "HEAT cone damage defines orange-center and dry-edge explosion colors");
        Assert(coneDamage.Element("explosionHeatEnergyPerCell").Value == "5" && coneDamage.Element("soundExplosion").Value == "Explosion_Bomb", "HEAT cone damage keeps standard bomb heat and sound");
        Assert(heDamage.Element("defaultDamage").Value == "65" && heDamage.Element("defaultStoppingPower").Value == "5.0" && heDamage.Element("defaultArmorPenetration").Value == "0.65", "HE damage type is 65 damage / 5.0 stopping / 65% penetration");

        XElement styles = XDocument.Load(Path.Combine(Root, @"Defs\ThingStyleDefs\UD_RedCannonStyles.xml")).Root;
        Assert(styles.Elements("ThingStyleDef").Count() == 3, "three saved paint styles are defined");
        Assert(styles.Elements("ThingStyleDef").All(x => x.Element("overrideLabel") == null), "paint styles never override the weapon's own label");
        Assert(styles.Elements("ThingStyleDef").All(x => x.Element("graphicData").Element("drawSize").Value == "3.5"), "all paint graphics share the 3.5 weapon drawSize");
        Assert(RedGunEmblemRenderer.DrawSize == 3.5f, "composed cultural graphics use the same 3.5 drawSize");
        Assert(weapon.Element("weaponTags").Elements("li").Any(x => x.Value == "DMS_MechWeaponTankGun") && weapon.Element("weaponTags").Elements("li").Any(x => x.Value == "UD_RedCannon105mm"), "DMS tank-gun tags and a unique Red Cannon tag are present");

        XElement about = XDocument.Load(Path.Combine(Root, @"About\About.xml")).Root;
        Assert(about.Element("name")?.Value == "Unmanned Dominance: Next-Gen Export Armory", "About.xml uses pure English mod name without bilingual concatenation");
        Assert(!about.Element("modDependencies").Elements("li").Any(x => x.Element("packageId").Value.Contains("DeadMan", StringComparison.OrdinalIgnoreCase) || x.Element("packageId").Value.Contains("AOBA", StringComparison.OrdinalIgnoreCase)), "DMS and FFF remain soft dependencies only");
        Assert(about.Element("loadAfter").Elements("li").Any(x => x.Value == "Aoba.DeadManSwitch.Core") && about.Element("loadAfter").Elements("li").Any(x => x.Value == "AOBA.Framework"), "DMS and FFF are soft load-after targets");

        XElement cslr49 = XDocument.Load(Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_CSLR49.xml")).Root
            .Elements("ThingDef").Single(x => x.Element("defName")?.Value == "UD_CSLR49_SniperRifle");
        Assert(cslr49.Element("verbs")?.Element("li")?.Element("warmupTime")?.Value == "1.2"
            && cslr49.Element("statBases")?.Element("RangedWeapon_Cooldown")?.Value == "0.7",
            "CS/LR49 warmupTime (1.2s) and RangedWeapon_Cooldown (0.7s) are swapped and aligned");

        XElement en = XDocument.Load(Path.Combine(Root, @"Languages\English\DefInjected\ThingDef\UD_Weapons_RedGun105mm.xml")).Root;
        XElement cn = XDocument.Load(Path.Combine(Root, @"Languages\ChineseSimplified\DefInjected\ThingDef\UD_Weapons_RedGun105mm.xml")).Root;
        Assert(en.Element(WeaponName + ".description").Value.Replace("\r\n", "\n") == weapon.Element("description").Value.Replace("\r\n", "\n"), "English DefInjected description exactly matches the base def");
        Assert(cn.Element(WeaponName + ".label").Value == "105毫米「红炮」", "Chinese weapon label is exact");
        Assert(cn.Element(HEATName + ".label").Value == "105毫米破甲弹" && en.Element(HEATName + ".label").Value == "105mm HEAT round", "HEAT projectile labels are bilingual and exact");
        Assert(cn.Element(WeaponName + ".description").Value.Contains("破甲弹") && !cn.Element(WeaponName + ".description").Value.Contains("脱壳穿甲弹") && !en.Element(WeaponName + ".description").Value.Contains("APFSDS"), "descriptions use HEAT naming without legacy APFSDS wording");
        Assert(cn.Element(WeaponName + ".description").Value.Contains("信息化火控") && cn.Element(WeaponName + ".description").Value.Contains("炸膛") && cn.Element(WeaponName + ".description").Value.Contains("涂装与徽标"), "Chinese description documents network, misfire and ground paint/emblem mechanics");
        foreach (string relative in new[]
        {
            @"DefInjected\ThingDef\UD_Weapons_RedGun105mm.xml",
            @"DefInjected\ThingStyleDef\UD_RedCannonStyles.xml",
            @"DefInjected\RecipeDef\UD_Recipes_RedGun105mm.xml",
            @"Keyed\UD_RedCannon.xml",
            @"DefInjected\ThingDef\UD_Weapons_CSLR4.xml"
        })
        {
            XElement enNodes = XDocument.Load(Path.Combine(Root, "Languages", "English", relative)).Root;
            XElement cnNodes = XDocument.Load(Path.Combine(Root, "Languages", "ChineseSimplified", relative)).Root;
            Assert(enNodes.Elements().Select(x => x.Name.LocalName).OrderBy(x => x).SequenceEqual(cnNodes.Elements().Select(x => x.Name.LocalName).OrderBy(x => x)), relative + " has bilingual key parity");
            Assert(enNodes.Elements().All(x => Placeholders(x.Value).OrderBy(y => y).SequenceEqual(Placeholders(cnNodes.Element(x.Name).Value).OrderBy(y => y))), relative + " has bilingual placeholder parity");
        }
        Assert(File.Exists(Path.Combine(Root, @"Tools\RedGun105mm\generate_ztz100_cannon.py")), "accepted weapon texture generator is archived");
        Assert(File.ReadAllText(Path.Combine(Root, @"Tools\RedGun105mm\generate_ztz100_cannon.py")).Contains("NO_EMBLEM_VARIANTS"), "archived generator emits the three no-emblem cultural base plates");
        foreach (string paint in new[] { "BlackIron", "GreenCamo", "ParadeCamo" })
            Assert(File.Exists(Path.Combine(Root, "Textures", "Things", "Item", "Equipment", "WeaponRanged", "ZTZ100_105mm_" + paint + "_NoEmblem.png")), paint + " no-emblem base plate is present");
        Assert(weapon.Element("graphicData").Element("texPath").Value.EndsWith("_NoEmblem", StringComparison.Ordinal), "weapon default graphic uses the no-emblem texture");
        Assert(styles.Elements("ThingStyleDef").All(x => x.Element("graphicData").Element("texPath").Value.EndsWith("_NoEmblem", StringComparison.Ordinal)), "all paint styles default to the no-emblem textures");
        Assert(File.Exists(Path.Combine(Root, @"Tools\RedGun105mm\generate_redgun_icons.py")), "deterministic gizmo icon generator is archived");
        Assert(File.Exists(Path.Combine(Root, @"Textures\UI\Icons\RedGun_Emblem_None.png")) && File.Exists(Path.Combine(Root, @"Textures\UI\Icons\RedGun_Emblem_RedStar.png")), "dedicated no-emblem and red-star gizmo icons are present");
        Assert(File.Exists(Path.Combine(Root, @"Textures\UI\Icons\RedGun_Ammo_HEAT.png")) && !File.Exists(Path.Combine(Root, @"Textures\UI\Icons\RedGun_Ammo_AP.png")), "HEAT uses the new icon and the legacy AP icon is absent");
    }

    private static IEnumerable<string> Placeholders(string text)
        => Regex.Matches(text, "\\{\\d+[^}]*\\}").Cast<Match>().Select(x => x.Value);

    private static void PrepareNativeEnvironment()
    {
        if (Field(typeof(Prefs), "data").GetValue(null) == null)
            Field(typeof(Prefs), "data").SetValue(null, new PrefsData());
        if (Current.Game == null)
        {
            var game = (Game)RuntimeHelpers.GetUninitializedObject(typeof(Game));
            game.tickManager = new TickManager();
            game.uniqueIDsManager = new UniqueIDsManager();
            game.questManager = new QuestManager();
            game.signalManager = new SignalManager();
            game.hiddenItemsManager = new HiddenItemsManager();
            game.entityCodex = new EntityCodex();
            Field(typeof(Game), "maps").SetValue(game, new List<Map>());
            Current.Game = game;
        }
        Current.Game.Scenario ??= new Scenario();
        if (Current.Root == null)
        {
            var rootPlay = (Root_Play)RuntimeHelpers.GetUninitializedObject(typeof(Root_Play));
            rootPlay.uiRoot = (UIRoot_Play)RuntimeHelpers.GetUninitializedObject(typeof(UIRoot_Play));
            ((UIRoot_Play)rootPlay.uiRoot).mapUI = new MapInterface();
            Field(typeof(Current), "rootInt").SetValue(null, rootPlay);
            Field(typeof(Current), "rootPlayInt").SetValue(null, rootPlay);
        }
        if (Current.Game.World?.factionManager == null)
        {
            var world = (World)RuntimeHelpers.GetUninitializedObject(typeof(World));
            world.factionManager = new FactionManager();
            world.UI = new WorldInterface();
            Current.Game.World = world;
        }
        player = Current.Game.World.factionManager.AllFactionsListForReading.FirstOrDefault(x => x.IsPlayer);
        if (player == null)
        {
            player = new Faction { def = new FactionDef { defName = "QA_RedGun_Player", label = "QA player", isPlayer = true }, loadID = 1, Name = "QA player" };
            Current.Game.World.factionManager.Add(player);
        }
        enemy = new Faction { def = new FactionDef { defName = "QA_RedGun_Enemy", label = "QA enemy", isPlayer = false, permanentEnemy = true }, loadID = 2, Name = "QA enemy" };
        Current.Game.World.factionManager.Add(enemy);
        enemy.SetRelationDirect(player, FactionRelationKind.Hostile, false);

        LoadCoreIfEmpty<StatDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Stats"));
        LoadCoreIfEmpty<SkillDef>(Path.Combine(GameRoot, @"Data\Core\Defs\SkillDefs"));
        LoadCoreIfEmpty<PawnCapacityDef>(Path.Combine(GameRoot, @"Data\Core\Defs\PawnCapacityDefs"));
        LoadCoreIfEmpty<SoundDef>(Path.Combine(GameRoot, @"Data\Core\Defs\SoundDefs"));
        LoadCoreIfEmpty<EffecterDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Effects"));
        LoadCoreIfEmpty<FleckDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Effects"));
        LoadCoreIfEmpty<DesignationDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\Designations"));
        LoadCoreIfEmpty<ReservationLayerDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\ReservationLayerDefs"));
        LoadCoreIfEmpty<GameConditionDef>(Path.Combine(GameRoot, @"Data\Core\Defs\GameConditionDefs"));
        LoadCoreIfEmpty<RoomRoleDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Rooms"));
        LoadCoreIfEmpty<BodyPartTagDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\BodyPartTagDefs"));
        LoadCoreIfEmpty<KeyBindingDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\KeyBindings"));
        LoadCoreIfEmpty<PathGridDef>(Path.Combine(GameRoot, @"Data\Core\Defs\PathGridDefs"));
        LoadCoreIfEmpty<BodyPartDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Bodies"));
        LoadCoreIfEmpty<BodyDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Bodies"));
        LoadCoreIfEmpty<DamageArmorCategoryDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\DamageArmorCategoryDef"));
        LoadCoreIfEmpty<DamageDef>(Path.Combine(GameRoot, @"Data\Core\Defs\DamageDefs"));
        LoadCoreIfEmpty<FleshTypeDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\FleshTypeDefs"));
        DefOfHelper.EnsureInitializedInCtor(typeof(StatDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(SkillDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(PawnCapacityDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(SoundDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(DamageDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(FleckDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(PathGridDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(BodyPartTagDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(FleshTypeDefOf));
        PopulateDefOfFields<StatDef>(typeof(StatDefOf));
        PopulateDefOfFields<SkillDef>(typeof(SkillDefOf));
        PopulateDefOfFields<PawnCapacityDef>(typeof(PawnCapacityDefOf));
        PopulateDefOfFields<SoundDef>(typeof(SoundDefOf));
        PopulateDefOfFields<DamageDef>(typeof(DamageDefOf));
        PopulateDefOfFields<FleckDef>(typeof(FleckDefOf));
        PopulateDefOfFields<PathGridDef>(typeof(PathGridDefOf));
        PopulateDefOfFields<BodyPartTagDef>(typeof(BodyPartTagDefOf));
        PopulateDefOfFields<FleshTypeDef>(typeof(FleshTypeDefOf));
        _ = StatDefOf.AccuracyTouch;
        _ = StatDefOf.Mass;
        _ = PawnCapacityDefOf.Manipulation;
        _ = PawnCapacityDefOf.Moving;
        _ = DamageDefOf.Bullet;
        _ = DamageDefOf.Bomb;
        _ = SoundDefOf.Click;

        english = FakeLanguage("English", Path.Combine(GameRoot, @"Data\Core\Languages\English\Keyed"));
        LanguageDatabase.defaultLanguage = english;
        LanguageDatabase.activeLanguage = english;
        PrepareDefReferencesAndWeapon();
        PreparePawnAndTerrainDefs();
        SetMod("issaczhuang.muzzleflash", "Muzzle Flash", false);
        AccessTools.Method(typeof(AyameICCTMod).Assembly.GetType("AyameICCT.ModPatches"), "Install").Invoke(null, null);
        AccessTools.Method(typeof(AyameICCTMod).Assembly.GetType("AyameICCT.CSLR4Integration"), "ApplyStatParts").Invoke(null, null);

        var udMeta = (ModMetaData)RuntimeHelpers.GetUninitializedObject(typeof(ModMetaData));
        udMeta.packageIdLowerCase = AyameICCTMod.PackageId;
        object udInner = RuntimeHelpers.GetUninitializedObject(Field(typeof(ModMetaData), "meta").FieldType);
        Field(udInner.GetType(), "name").SetValue(udInner, "Unmanned Dominance: Next-Gen Export Armory");
        Field(typeof(ModMetaData), "meta").SetValue(udMeta, udInner);
        var udPack = LoadedModManager.RunningModsListForReading.Single(p => p.PackageId == AyameICCTMod.PackageId);
        Field(typeof(ModContentPack), "nameInt").SetValue(udPack, "Unmanned Dominance: Next-Gen Export Armory");
        LoadedLanguage chinese = FakeLanguage("ChineseSimplified", null);
        LanguageDatabase.activeLanguage = null;
        Assert(udMeta.Name == "Unmanned Dominance: Next-Gen Export Armory" && udPack.Name == "Unmanned Dominance: Next-Gen Export Armory",
            "null activeLanguage safely falls back to About.xml English name without throwing");
        LanguageDatabase.activeLanguage = chinese;
        Assert(udMeta.Name == "无人智胜：次世代外贸武备与战术网" && udPack.Name == "无人智胜：次世代外贸武备与战术网",
            "Chinese activeLanguage localizes ModMetaData.Name and ModContentPack.Name to Chinese-only title");
        LanguageDatabase.activeLanguage = english;
        Assert(udMeta.Name == "Unmanned Dominance: Next-Gen Export Armory" && udPack.Name == "Unmanned Dominance: Next-Gen Export Armory",
            "English activeLanguage localizes ModMetaData.Name and ModContentPack.Name to English-only title");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(ShotReport), nameof(ShotReport.HitReportFor))).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony ShotReport network postfix is installed");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(EquipmentUtility), nameof(EquipmentUtility.CanEquip), new[] { typeof(Thing), typeof(Pawn), typeof(string).MakeByRefType(), typeof(bool) })).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony equipment-rule postfix is installed");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(FloatMenuOptionProvider), nameof(FloatMenuOptionProvider.SelectedPawnValid))).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony Diabolus equip-menu pawn-valid postfix is installed");
    }

    private static void PopulateDefOfFields<T>(Type defOfType) where T : Def
    {
        foreach (FieldInfo field in defOfType.GetFields(BindingFlags.Public | BindingFlags.Static))
        {
            if (field.FieldType != typeof(T) || field.GetValue(null) != null) continue;
            T def = DefDatabase<T>.GetNamedSilentFail(field.Name);
            if (def != null) field.SetValue(null, def);
        }
    }

    private static LoadedLanguage FakeLanguage(string folder, string coreKeyedDirectory)
    {
        var language = new LoadedLanguage(folder) { info = new LanguageInfo() };
        Field(typeof(LoadedLanguage), "dataIsLoaded").SetValue(language, true);
        var files = new List<string>();
        if (coreKeyedDirectory != null) files.AddRange(Directory.EnumerateFiles(coreKeyedDirectory, "*.xml", SearchOption.AllDirectories));
        files.AddRange(Directory.EnumerateFiles(Path.Combine(Root, "Languages", folder, "Keyed"), "*.xml"));
        foreach (string file in files)
        {
            foreach (XElement node in XDocument.Load(file).Root.Elements())
                language.keyedReplacements[node.Name.LocalName] = new LoadedLanguage.KeyedReplacement { key = node.Name.LocalName, value = node.Value, fileSourceFullPath = file };
        }
        return language;
    }

    private static void LoadCoreIfEmpty<T>(string directory) where T : Def
    {
        if (DefDatabase<T>.DefCount > 0) return;
        XmlInheritance.Clear();
        var nodes = new List<XmlNode>();
        foreach (string file in Directory.EnumerateFiles(directory, "*.xml", SearchOption.AllDirectories))
        {
            var doc = new XmlDocument();
            doc.Load(file);
            foreach (XmlNode node in doc.DocumentElement.ChildNodes)
            {
                if (node.NodeType != XmlNodeType.Element || node.Name != typeof(T).Name) continue;
                XmlInheritance.TryRegister(node, null);
                nodes.Add(node);
            }
        }
        XmlInheritance.Resolve();
        foreach (XmlNode node in nodes)
        {
            if (node.Attributes["Abstract"]?.Value == "True" || node.Attributes["MayRequire"] != null) continue;
            XmlNode resolved = XmlInheritance.GetResolvedNodeFor(node);
            T def = DirectXmlToObject.ObjectFromXml<T>(resolved, false);
            if (!string.IsNullOrEmpty(def.defName)) DefDatabase<T>.Add(def);
        }
    }

    private static void PrepareDefReferencesAndWeapon()
    {
        if (!LoadedModManager.RunningModsListForReading.Any(x => x.PackageId == AyameICCTMod.PackageId))
        {
            var pack = (ModContentPack)RuntimeHelpers.GetUninitializedObject(typeof(ModContentPack));
            Field(typeof(ModContentPack), "rootDirInt").SetValue(pack, new DirectoryInfo(Root));
            Field(typeof(ModContentPack), "packageIdInt").SetValue(pack, AyameICCTMod.PackageId);
            Field(typeof(ModContentPack), "packageIdPlayerFacingInt").SetValue(pack, AyameICCTMod.PackageId);
            Field(typeof(ModContentPack), "nameInt").SetValue(pack, "Interstellar Cha Chaan Teng");
            pack.assemblies = new ModAssemblyHandler(pack);
            pack.assetBundles = new ModAssetBundlesHandler(pack);
            pack.assemblies.loadedAssemblies.Add(typeof(AyameICCTMod).Assembly);
            LoadedModManager.RunningModsListForReading.Add(pack);
            GenTypes.ClearCache();
        }
        foreach (string name in new[] { "LongShots", "RangedHeavy" })
            if (DefDatabase<WeaponClassDef>.GetNamedSilentFail(name) == null) DefDatabase<WeaponClassDef>.Add(new WeaponClassDef { defName = name });
        if (DefDatabase<ThingCategoryDef>.GetNamedSilentFail("WeaponsRanged") == null) DefDatabase<ThingCategoryDef>.Add(new ThingCategoryDef { defName = "WeaponsRanged" });
        foreach (string name in new[] { "Transparent", "Cutout" })
            if (DefDatabase<ShaderTypeDef>.GetNamedSilentFail(name) == null) DefDatabase<ShaderTypeDef>.Add(new ShaderTypeDef { defName = name });
        foreach (string name in new[] { "Interact_Rifle", "Shot_SniperRifle", "Shot_Autocannon", "GunTail_Heavy", "Explosion_Bomb", "UD_RedCannon105mm_Shot", "UD_CSLR4_ScoutShot" })
            if (DefDatabase<SoundDef>.GetNamedSilentFail(name) == null) DefDatabase<SoundDef>.Add(new SoundDef { defName = name, isUndefined = false });
        if (DefDatabase<ResearchProjectDef>.GetNamedSilentFail("PrecisionRifling") == null) DefDatabase<ResearchProjectDef>.Add(new ResearchProjectDef { defName = "PrecisionRifling", label = "precision rifling" });
        foreach (string name in new[] { "Plasteel", "Tungsteel", "ComponentIndustrial", "ReinforcedBarrel", "ComponentSpacer", "FabricationBench", "TableMachining", "DMS_TableMachinePrinter", "UnfinishedGun" })
        {
            if (DefDatabase<ThingDef>.GetNamedSilentFail(name) == null)
                DefDatabase<ThingDef>.Add(new ThingDef { defName = name, label = name, thingClass = typeof(ThingWithComps), category = ThingCategory.Item, useHitPoints = false });
        }

        XmlInheritance.Clear();
        var nodes = new List<XmlNode>();
        foreach (string file in new[]
        {
            Path.Combine(GameRoot, @"Data\Core\Defs\ThingDefs_Misc\Weapons\BaseWeapons.xml"),
            Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_RedGun105mm.xml"),
            Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_CSLR4.xml")
        })
        {
            var doc = new XmlDocument();
            doc.Load(file);
            foreach (XmlNode node in doc.DocumentElement.ChildNodes)
            {
                if (node.NodeType != XmlNodeType.Element || node.Name != "ThingDef") continue;
                XmlInheritance.TryRegister(node, null);
                nodes.Add(node);
            }
        }
        XmlInheritance.Resolve();
        var wanted = new HashSet<string> { WeaponName, HEATName, HEName, CSLR4Name, "UD_CSLR4_Bullet" };
        foreach (XmlNode node in nodes)
        {
            string name = node["defName"]?.InnerText;
            if (name == null || !wanted.Contains(name)) continue;
            ThingDef def = DirectXmlLoader.ItemFromXmlString<ThingDef>(XmlInheritance.GetResolvedNodeFor(node).OuterXml, "QA " + name);
            DefDatabase<ThingDef>.Add(def);
            def.ResolveReferences();
            if (name == WeaponName) weaponDef = def;
            if (name == HEATName) heatDef = def;
            if (name == HEName) heDef = def;
            if (name == CSLR4Name) cslr4Def = def;
        }

        XmlInheritance.Clear();
        var damageNodes = new List<XmlNode>();
        foreach (string file in Directory.EnumerateFiles(Path.Combine(GameRoot, @"Data\Core\Defs\DamageDefs"), "*.xml", SearchOption.AllDirectories)
            .Append(Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_RedGun105mm.xml")))
        {
            var doc = new XmlDocument();
            doc.Load(file);
            foreach (XmlNode node in doc.DocumentElement.ChildNodes)
            {
                if (node.NodeType != XmlNodeType.Element || node.Name != "DamageDef") continue;
                XmlInheritance.TryRegister(node, null);
                damageNodes.Add(node);
            }
        }
        XmlInheritance.Resolve();
        foreach (XmlNode node in damageNodes)
        {
            string name = node["defName"]?.InnerText;
            if (name != "UD_RedCannonCone" && name != "UD_RedCannonHE") continue;
            DamageDef def = DirectXmlToObject.ObjectFromXml<DamageDef>(XmlInheritance.GetResolvedNodeFor(node), false);
            DefDatabase<DamageDef>.Add(def);
        }
        heatDef.ResolveReferences();
        heDef.ResolveReferences();
        heDef.projectile.damageDef = DefDatabase<DamageDef>.GetNamed("UD_RedCannonHE");
        weaponDef.ResolveReferences();
        cslr4Def.ResolveReferences();

        var styleDoc = new XmlDocument();
        styleDoc.Load(Path.Combine(Root, @"Defs\ThingStyleDefs\UD_RedCannonStyles.xml"));
        foreach (XmlNode node in styleDoc.DocumentElement.SelectNodes("ThingStyleDef"))
        {
            ThingStyleDef def = DirectXmlToObject.ObjectFromXml<ThingStyleDef>(node, false);
            DefDatabase<ThingStyleDef>.Add(def);
            def.PostLoad();
        }

        weaponDef.PostLoad();
        heatDef.PostLoad();
        heDef.PostLoad();
        cslr4Def.PostLoad();
        cslr4Def.Verbs[0].defaultProjectile.PostLoad();
        InstallGraphicStandIns();
        vanillaRecipe = LoadRecipeVariant(includeDms: false);
        dmsRecipe = LoadRecipeVariant(includeDms: true);
        Assert(weaponDef != null && weaponDef.thingClass == typeof(Thing_RedGun) && weaponDef.Verbs.Count == 1, "native XML inheritance produces one complete Red Cannon with the graphic-override thing class");
        Assert(weaponDef.comps.Any(x => x.compClass == typeof(CompRedGun)) && weaponDef.comps.Any(x => x.compClass == typeof(CompEquippable)) && weaponDef.comps.All(x => x.compClass != typeof(CompQuality)), "resolved comps include Red Cannon and equippable but no quality");
        Assert(NewWeapon().GetComp<CompQuality>() == null, "runtime Red Cannon instances have no CompQuality and cannot roll quality");
        Assert(weaponDef.tradeTags.SequenceEqual(new[] { "WeaponRanged" }) && weaponDef.comps.All(x => x.compClass != typeof(CompBiocodable)), "native Red Cannon keeps trader identification without CompBiocodable");
        Assert(weaponDef.Verbs[0].verbClass == typeof(Verb_RedGunShoot), "native verb class resolves to Verb_RedGunShoot");
        Assert(Near(weaponDef.Verbs[0].ForcedMissRadius, 0f) && !weaponDef.Verbs[0].CausesExplosion, "default HEAT has zero forced-miss radius and is not classified as explosive");
        Assert(heDef.thingClass == typeof(Projectile_RedGunHE), "HE uses a custom non-Projectile_Explosive runtime projectile");
        Assert(weaponDef.Verbs[0].defaultProjectile == heatDef, "native default projectile reference resolves to HEAT");
        Assert(weaponDef.recipeMaker == null, "native BaseGun has no recipeMaker so only the explicit RecipeDef can generate the weapon");
        Assert(vanillaRecipe.recipeUsers.Select(x => x.defName).OrderBy(x => x).SequenceEqual(new[] { "FabricationBench", "TableMachining" }), "native explicit recipe users resolve without DMS: " + string.Join(",", vanillaRecipe.recipeUsers.Select(x => x.defName)));
        Assert(dmsRecipe.recipeUsers.Select(x => x.defName).OrderBy(x => x).SequenceEqual(new[] { "DMS_TableMachinePrinter", "FabricationBench", "TableMachining" }), "native explicit recipe users resolve with DMS Core");
        Assert(weaponDef.GetStatValueAbstract(StatDefOf.MaxHitPoints) == 325f && weaponDef.GetStatValueAbstract(StatDefOf.Mass) == 126f, "native MaxHitPoints and Mass are exact and not stuff-scaled");
        Assert(Near(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake), 141000f) && Near(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake) / 60f, 2350f), "native WorkToMake displays as 2350 work");
        Assert(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake).ToStringWorkAmount() == "2350", "native work text is exactly 2350");
        Assert(heatDef.projectile.GetDamageAmount(null) == 105 && Near(heatDef.projectile.GetArmorPenetration(null), 1.30f) && Near(heatDef.projectile.stoppingPower, 8f), $"native HEAT damage/penetration/stopping resolve: damage={heatDef.projectile.GetDamageAmount(null)}, pen={heatDef.projectile.GetArmorPenetration(null)}, stop={heatDef.projectile.stoppingPower}");
        Assert(heDef.projectile.GetDamageAmount(null) == 65 && Near(heDef.projectile.GetArmorPenetration(null), .65f) && Near(heDef.projectile.explosionRadius, 3f), "native HE damage/penetration/radius resolve");
        Assert(!weaponDef.ConfigErrors().Any() && !heatDef.ConfigErrors().Any() && !heDef.ConfigErrors().Any(), "native ConfigErrors is clean for weapon and both projectiles: weapon=[" + string.Join(";", weaponDef.ConfigErrors()) + "] ap=[" + string.Join(";", heatDef.ConfigErrors()) + "] he=[" + string.Join(";", heDef.ConfigErrors()) + "]");
    }

    private static RecipeDef LoadRecipeVariant(bool includeDms)
    {
        var doc = new XmlDocument();
        doc.Load(Path.Combine(Root, @"Defs\RecipeDefs\UD_Recipes_RedGun105mm.xml"));
        foreach (XmlNode optional in doc.SelectNodes("//*[@MayRequire]")!)
        {
            if (!includeDms)
                optional.ParentNode!.RemoveChild(optional);
            else
                optional.Attributes!.Remove(optional.Attributes["MayRequire"]!);
        }
        RecipeDef recipe = DirectXmlLoader.ItemFromXmlString<RecipeDef>(doc.DocumentElement!["RecipeDef"]!.OuterXml,
            "QA Red Cannon recipe " + (includeDms ? "DMS" : "vanilla"), resolveCrossRefs: true);
        recipe.ResolveReferences();
        return recipe;
    }

    private static void PreparePawnAndTerrainDefs()
    {
        targetDef = new ThingDef
        {
            defName = "QA_RedGun_Target", label = "target", thingClass = typeof(Thing),
            category = ThingCategory.Item, useHitPoints = true, fillPercent = .4f,
            size = new IntVec2(1, 1), drawerType = DrawerType.MapMeshOnly,
            altitudeLayer = AltitudeLayer.Item, selectable = true,
            statBases = new List<StatModifier> { new StatModifier { stat = StatDefOf.MaxHitPoints, value = 100f } }
        };
        DefDatabase<ThingDef>.Add(targetDef);
        if (DefDatabase<ThingDef>.GetNamedSilentFail("Explosion") == null)
        {
            DefDatabase<ThingDef>.Add(new ThingDef
            {
                defName = "Explosion", label = "explosion", thingClass = typeof(Explosion),
                category = ThingCategory.Projectile, tickerType = TickerType.Normal,
                useHitPoints = false, selectable = false, drawerType = DrawerType.RealtimeOnly
            });
        }
        Field(typeof(ThingDefOf), "Explosion").SetValue(null, DefDatabase<ThingDef>.GetNamed("Explosion"));
        var adult = new LifeStageDef { defName = "QA_RedGun_Adult", label = "adult", statOffsets = new List<StatModifier>(), statFactors = new List<StatModifier>() };
        BodyDef humanBody = DefDatabase<BodyDef>.GetNamed("Human");
        humanBody.ResolveReferences();
        pawnDef = MakePawnDef("QA_RedGun_Human", 1f, humanBody, adult);
        diabolusDef = MakePawnDef("Mech_Diabolus", 4f, humanBody, adult);
        pawnKind = new PawnKindDef { defName = "QA_RedGun_Colonist", label = "colonist", race = pawnDef };
        diabolusKind = new PawnKindDef { defName = "Mech_Diabolus", label = "diabolus", race = diabolusDef };
        DefDatabase<ThingDef>.Add(pawnDef);
        DefDatabase<ThingDef>.Add(diabolusDef);
        DefDatabase<PawnKindDef>.Add(pawnKind);
        DefDatabase<PawnKindDef>.Add(diabolusKind);
        cannonDef = new ThingDef
        {
            defName = "Gun_HellsphereCannon", label = "hellsphere cannon",
            thingClass = typeof(ThingWithComps), category = ThingCategory.Item,
            equipmentType = EquipmentType.Primary, useHitPoints = true,
            destroyOnDrop = true, selectable = true,
            statBases = new List<StatModifier> { new StatModifier { stat = StatDefOf.MaxHitPoints, value = 100f } },
            comps = new List<CompProperties> { new CompProperties { compClass = typeof(CompEquippable) } }
        };
        DefDatabase<ThingDef>.Add(cannonDef);
        terrainDef = new TerrainDef { defName = "QA_RedGun_Soil", label = "soil", passability = Traversability.Standable, pathCost = 0, fertility = 1f };
    }

    private static ThingDef MakePawnDef(string name, float bodySize, BodyDef body, LifeStageDef adult)
    {
        var def = new ThingDef
        {
            defName = name, label = name, thingClass = typeof(Pawn), category = ThingCategory.Pawn,
            useHitPoints = true,
            race = new RaceProperties
            {
                intelligence = Intelligence.Humanlike, baseBodySize = bodySize, body = body,
                lifeStageAges = new List<LifeStageAge> { new LifeStageAge { def = adult, minAge = 0 } }
            },
            statBases = new List<StatModifier>()
        };
        def.statBases.Add(new StatModifier { stat = StatDefOf.GeneralLaborSpeed, value = 1f });
        def.statBases.Add(new StatModifier { stat = StatDefOf.GlobalLearningFactor, value = 1f });
        def.statBases.Add(new StatModifier { stat = StatDefOf.AimingDelayFactor, value = 1f });
        def.statBases.Add(new StatModifier { stat = StatDefOf.ShootingAccuracyPawn, value = 1f });
        foreach (StatDef stat in new[] { StatDefOf.ShootingAccuracyFactor_Touch, StatDefOf.ShootingAccuracyFactor_Short, StatDefOf.ShootingAccuracyFactor_Medium, StatDefOf.ShootingAccuracyFactor_Long })
            def.statBases.Add(new StatModifier { stat = stat, value = 1f });
        return def;
    }

    private static void TestNativeDefsAndStats()
    {
        Assert(Near(weaponDef.GetStatValueAbstract(StatDefOf.RangedWeapon_Cooldown), 4.2f), "native cooldown is 4.2 seconds");
        Assert(Near(weaponDef.GetStatValueAbstract(StatDefOf.AccuracyTouch), .85f) && Near(weaponDef.GetStatValueAbstract(StatDefOf.AccuracyShort), 1f) && Near(weaponDef.GetStatValueAbstract(StatDefOf.AccuracyMedium), 1f) && Near(weaponDef.GetStatValueAbstract(StatDefOf.AccuracyLong), 1f), "native accuracy tuple is 85/100/100/100");
        Assert(weaponDef.costList.Single(x => x.thingDef.defName == "Plasteel").count == 280 && weaponDef.costList.All(x => x.thingDef.defName != "Steel" && x.thingDef.defName != "WoodLog"), "native costList retains the plasteel market-value basis and excludes steel/wood");
        ThingDef plasteel = DefDatabase<ThingDef>.GetNamed("Plasteel");
        ThingDef tungsteel = DefDatabase<ThingDef>.GetNamed("Tungsteel");
        Assert(vanillaRecipe.ingredients[0].filter.Allows(plasteel) && !vanillaRecipe.ingredients[0].filter.Allows(tungsteel), "native vanilla recipe accepts Plasteel but not DMS Tungsteel");
        Assert(dmsRecipe.ingredients[0].filter.Allows(plasteel) && dmsRecipe.ingredients[0].filter.Allows(tungsteel), "native DMS recipe accepts both Plasteel and Tungsteel in the same 280-count ingredient slot");
        Assert(dmsRecipe.fixedIngredientFilter.Allows(plasteel) && dmsRecipe.fixedIngredientFilter.Allows(tungsteel) && dmsRecipe.defaultIngredientFilter.Allows(plasteel) && dmsRecipe.defaultIngredientFilter.Allows(tungsteel), "native DMS fixed and default filters both allow arbitrary Plasteel/Tungsteel mixtures");
        Assert(dmsRecipe.allowMixingIngredients && dmsRecipe.ingredients[0].GetBaseCount() == 280f && dmsRecipe.ingredients[1].GetBaseCount() == 17f && dmsRecipe.ingredients[2].GetBaseCount() == 3f && dmsRecipe.ingredients[3].GetBaseCount() == 6f, "native recipe preserves mixing and all four ingredient counts");
        Assert(dmsRecipe.products.Single().thingDef == weaponDef && dmsRecipe.products.Single().count == 1 && Near(dmsRecipe.WorkAmountTotal(null), 141000f), "native explicit recipe produces one Red Cannon for 141000 work");
        Assert(!dmsRecipe.ConfigErrors().Any(), "native explicit RecipeDef ConfigErrors is clean: " + string.Join(";", dmsRecipe.ConfigErrors()));
        Assert(DefDatabase<ThingStyleDef>.GetNamedSilentFail("UD_RedCannon_BlackIron") != null && DefDatabase<ThingStyleDef>.GetNamedSilentFail("UD_RedCannon_GreenCamo") != null && DefDatabase<ThingStyleDef>.GetNamedSilentFail("UD_RedCannon_ParadeCamo") != null, "all three native paint defs load");
        Assert(DefDatabase<ThingStyleDef>.AllDefsListForReading.Where(x => x.defName.StartsWith("UD_RedCannon_")).All(x => string.IsNullOrEmpty(x.overrideLabel)), "native paint styles do not override the weapon label");
        Assert(DefDatabase<DamageDef>.GetNamedSilentFail("UD_RedCannonCone").defaultStoppingPower == 4f && DefDatabase<DamageDef>.GetNamedSilentFail("UD_RedCannonHE").defaultStoppingPower == 5f, "native custom damage types retain 4.0 and 5.0 stopping power");
        DamageDef cone = DefDatabase<DamageDef>.GetNamed("UD_RedCannonCone");
        Assert(cone.isExplosive && cone.explosionCellFleck == DefDatabase<FleckDef>.GetNamed("BlastDry"), "native HEAT cone resolves isExplosive and BlastDry");
        Assert(cone.explosionColorCenter == new Color(1f, .5f, .3f) && cone.explosionColorEdge == new Color(.6f, .5f, .4f), "native HEAT cone resolves the orange explosion color ramp");
        Assert(Near(cone.explosionHeatEnergyPerCell, 5f) && cone.soundExplosion == DefDatabase<SoundDef>.GetNamed("Explosion_Bomb"), "native HEAT cone resolves bomb heat and explosion sound");
        Assert(Near(weaponDef.graphicData.drawSize.x, 3.5f) && Near(weaponDef.graphicData.drawSize.y, 3.5f), "native weapon graphic drawSize resolves to 3.5");
        Assert(DefDatabase<ThingStyleDef>.AllDefsListForReading.Where(x => x.defName.StartsWith("UD_RedCannon_")).All(x => Near(x.graphicData.drawSize.x, 3.5f) && Near(x.graphicData.drawSize.y, 3.5f)), "native paint graphics all resolve to drawSize 3.5");
    }

    private static ThingWithComps NewWeapon(ThingDef def = null)
    {
        var weapon = (ThingWithComps)ThingMaker.MakeThing(def ?? weaponDef);
        weapon.HitPoints = weapon.MaxHitPoints;
        return weapon;
    }

    private static void InstallGraphicStandIns()
    {
        // The standalone runner has no renderer or shader asset pack. Cache inert
        // graphics so vanilla Thing.Graphic resolution itself is still exercised.
        Field(typeof(GraphicData), "cachedGraphic").SetValue(weaponDef.graphicData, new Graphic_Single());
        foreach (ThingStyleDef style in DefDatabase<ThingStyleDef>.AllDefsListForReading
            .Where(x => x.defName.StartsWith("UD_RedCannon_", StringComparison.Ordinal)))
        {
            var graphic = new Graphic_Single();
            Field(typeof(GraphicData), "cachedGraphic").SetValue(style.graphicData, graphic);
            Field(typeof(ThingStyleDef), "graphic").SetValue(style, graphic);
        }
    }

    private static Graphic SeedRedStarGraphicStandIn(RedGunPaint paint)
    {
        var graphic = new Graphic_Single();
        var cache = (IDictionary)Field(typeof(RedGunEmblemRenderer), "RedStarCache").GetValue(null);
        cache.Remove(paint);
        cache.Add(paint, graphic);
        return graphic;
    }

    private static Graphic SeedCulturalGraphicStandIn(RedGunPaint paint, Ideo ideo)
    {
        var graphic = new Graphic_Single();
        object tint = AccessTools.Method(typeof(RedGunEmblemRenderer), "MatteTint")
            .Invoke(null, new object[] { ideo.Color });
        FieldInfo cacheField = Field(typeof(RedGunEmblemRenderer), "Cache");
        Type keyType = cacheField.FieldType.GetGenericArguments()[0];
        object key = Activator.CreateInstance(keyType, BindingFlags.Instance | BindingFlags.NonPublic,
            binder: null, args: new[] { paint, ideo.iconDef.defName, tint }, culture: null);
        var cache = (IDictionary)cacheField.GetValue(null);
        cache.Remove(key);
        cache.Add(key, graphic);
        return graphic;
    }

    private static void AssertGraphicPair(Thing_RedGun weapon, CompRedGun comp, string context)
    {
        Graphic thingGraphic = weapon.Graphic;
        Graphic compGraphic = comp.CurrentGraphic;
        Assert(thingGraphic != null && compGraphic != null,
            context + " resolves both Thing_RedGun.Graphic and CompRedGun.CurrentGraphic without recursion or null");
    }

    private static void TestGraphicResolution()
    {
        bool previousIdeology = ModsConfig.IdeologyActive;
        try
        {
            Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
            var unspawned = (Thing_RedGun)NewWeapon();
            CompRedGun comp = unspawned.GetComp<CompRedGun>();
            Assert(!unspawned.Spawned && unspawned.Map == null && unspawned.StyleDef == null,
                "CharacterEditor-style ThingMaker weapon starts unspawned with no map or selected style");
            Assert(comp.Emblem == RedGunEmblemMode.None,
                "fresh unspawned weapon uses the default no-emblem mode");
            AssertGraphicPair(unspawned, comp, "fresh unspawned no-emblem default");

            comp.ApplyPaint();
            Assert(unspawned.StyleDef?.defName == "UD_RedCannon_BlackIron",
                "ApplyPaint is safe before spawn and selects the black-iron style");
            AssertGraphicPair(unspawned, comp, "unspawned black-iron ApplyPaint");

            var paints = new[] { RedGunPaint.BlackIron, RedGunPaint.GreenCamo, RedGunPaint.ParadeCamo };
            var styles = new[] { "BlackIron", "GreenCamo", "ParadeCamo" };
            for (int i = 0; i < paints.Length; i++)
            {
                if (i > 0) comp.CyclePaint(null);
                Assert(comp.Paint == paints[i] && unspawned.StyleDef?.defName == "UD_RedCannon_" + styles[i],
                    "unspawned paint cycle selects " + styles[i]);
                AssertGraphicPair(unspawned, comp, "unspawned " + styles[i] + " no-emblem graphic");
            }

            Ideo ideo = SetupTestIdeo();
            Field(typeof(ModsConfig), "ideologyActive").SetValue(null, true);
            comp.ToggleEmblem();
            Graphic redStar = SeedRedStarGraphicStandIn(comp.Paint);
            Assert(comp.Emblem == RedGunEmblemMode.RedStar
                && RedGunEmblemRenderer.GetRedStarTexPath(comp.Paint) == "Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo"
                && ReferenceEquals(RedGunEmblemRenderer.GetRedStarGraphic(comp.Paint), redStar)
                && ReferenceEquals(unspawned.Graphic, redStar) && ReferenceEquals(comp.CurrentGraphic, redStar),
                "unspawned RedStar mode returns the cached red-star graphic through both entry points");

            comp.ToggleEmblem();
            Graphic composed = SeedCulturalGraphicStandIn(comp.Paint, ideo);
            Assert(comp.Emblem == RedGunEmblemMode.PlayerIdeo
                && ReferenceEquals(RedGunEmblemRenderer.GetGraphic(comp.Paint, ideo), composed)
                && ReferenceEquals(unspawned.Graphic, composed) && ReferenceEquals(comp.CurrentGraphic, composed),
                "unspawned PlayerIdeo mode returns the composed cultural graphic through both entry points");

            var fallbackIdeo = (Ideo)RuntimeHelpers.GetUninitializedObject(typeof(Ideo));
            Field(typeof(FactionIdeosTracker), "primaryIdeo").SetValue(player.ideos, fallbackIdeo);
            AssertGraphicPair(unspawned, comp, "unspawned PlayerIdeo composition-null fallback");

            Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
            AssertGraphicPair(unspawned, comp, "unspawned PlayerIdeo Ideology-disabled fallback");
            Field(typeof(ModsConfig), "ideologyActive").SetValue(null, true);
            Field(typeof(FactionIdeosTracker), "primaryIdeo").SetValue(player.ideos, null);
            AssertGraphicPair(unspawned, comp, "unspawned PlayerIdeo no-primary-ideo fallback");
            Field(typeof(FactionIdeosTracker), "primaryIdeo").SetValue(player.ideos, ideo);

            Map map = NewMap();
            GenSpawn.Spawn(unspawned, new IntVec3(2, 0, 2), map);
            Assert(unspawned.Spawned && unspawned.Map == map,
                "the same weapon spawns safely after unspawned graphic and paint access");
            AssertGraphicPair(unspawned, comp, "spawned PlayerIdeo cultural graphic");
            comp.ToggleEmblem();
            Assert(comp.Emblem == RedGunEmblemMode.None,
                "spawned weapon toggles from PlayerIdeo back to the default no-emblem mode");
            AssertGraphicPair(unspawned, comp, "spawned no-emblem graphic");

            RedGunPaint expectedPaint = comp.Paint;
            for (int i = 0; i < paints.Length; i++)
            {
                expectedPaint = expectedPaint == RedGunPaint.BlackIron
                    ? RedGunPaint.GreenCamo
                    : expectedPaint == RedGunPaint.GreenCamo
                        ? RedGunPaint.ParadeCamo
                        : RedGunPaint.BlackIron;
                comp.CyclePaint(null);
                Assert(comp.Paint == expectedPaint,
                    "spawned paint cycle advances through all three schemes");
                AssertGraphicPair(unspawned, comp, "spawned " + comp.Paint + " no-emblem graphic");
            }

            var freshSpawned = (Thing_RedGun)NewWeapon();
            GenSpawn.Spawn(freshSpawned, new IntVec3(4, 0, 4), map);
            CompRedGun freshComp = freshSpawned.GetComp<CompRedGun>();
            Assert(freshComp.Paint == RedGunPaint.BlackIron && freshComp.Emblem == RedGunEmblemMode.None
                && freshSpawned.StyleDef?.defName == "UD_RedCannon_BlackIron",
                "fresh spawned weapon applies black-iron paint and keeps the no-emblem default");
            AssertGraphicPair(freshSpawned, freshComp, "fresh spawned no-emblem default");
        }
        finally
        {
            Field(typeof(ModsConfig), "ideologyActive").SetValue(null, previousIdeology);
        }
    }

    private static Pawn NewPawn(Map map, IntVec3 cell, Faction faction = null, ThingDef def = null, PawnKindDef kind = null, bool register = false)
    {
        ThingDef useDef = def ?? pawnDef;
        var pawn = (Pawn)RuntimeHelpers.GetUninitializedObject(typeof(Pawn));
        Field(typeof(Thing), "mapIndexOrState").SetValue(pawn, (sbyte)-1);
        pawn.stackCount = 1;
        pawn.def = useDef;
        pawn.kindDef = kind ?? (useDef == diabolusDef ? diabolusKind : pawnKind);
        pawn.Name = new NameSingle("QA " + pawn.ThingID);
        pawn.ageTracker = new Pawn_AgeTracker(pawn);
        Field(typeof(Pawn_AgeTracker), "cachedLifeStageIndex").SetValue(pawn.ageTracker, 0);
        pawn.health = new Pawn_HealthTracker(pawn);
        pawn.skills = new Pawn_SkillTracker(pawn);
        pawn.jobs = new Pawn_JobTracker(pawn);
        pawn.stances = new Pawn_StanceTracker(pawn);
        pawn.equipment = new Pawn_EquipmentTracker(pawn);
        pawn.inventory = new Pawn_InventoryTracker(pawn);
        pawn.carryTracker = new Pawn_CarryTracker(pawn);
        pawn.rotationTracker = new Pawn_RotationTracker(pawn);
        pawn.pather = new Pawn_PathFollower(pawn);
        pawn.mindState = new Pawn_MindState(pawn);
        pawn.SetFactionDirect(faction ?? player);
        pawn.Position = cell;
        Field(typeof(Thing), "mapIndexOrState").SetValue(pawn, (sbyte)Find.Maps.IndexOf(map));
        if (register) ((List<Pawn>)Field(typeof(MapPawns), "pawnsSpawned").GetValue(map.mapPawns)).Add(pawn);
        return pawn;
    }

    private static Map NewMap(int size = 30)
    {
        var map = new Map { uniqueID = ++nextMapId, generationTick = 0 };
        map.info.Size = new IntVec3(size, 1, size);
        map.events = new MapEvents(map);
        map.ConstructComponents();
        foreach (IntVec3 cell in map.AllCells)
            map.terrainGrid.topGrid[map.cellIndices.CellToIndex(cell)] = terrainDef;
        var weather = new WeatherDef { defName = "QA_RedGun_Clear" + nextMapId, accuracyMultiplier = 1f, maxRangeCap = -1f };
        map.weatherManager.curWeather = weather;
        map.weatherManager.lastWeather = weather;
        map.regionAndRoomUpdater.RebuildAllRegionsAndRooms();
        map.fogGrid.ClearAllFog();
        ((List<Map>)Field(typeof(Game), "maps").GetValue(Current.Game)).Add(map);
        if (Current.Game.currentMapIndex < 0) Current.Game.currentMapIndex = 0;
        return map;
    }

    private static void SetCapacities(Pawn pawn, float manipulation, float moving)
    {
        pawn.health.capacities.Clear();
        FieldInfo cacheField = typeof(PawnCapacitiesHandler).GetField("cachedCapacityLevels", BindingFlags.Instance | BindingFlags.NonPublic);
        Type cacheType = cacheField.FieldType;
        object cache = Activator.CreateInstance(cacheType);
        Type elementType = cacheType.GetGenericArguments()[1];
        PropertyInfo indexer = cacheType.GetProperties().Single(p => p.Name == "Item"
            && p.GetIndexParameters().Length == 1
            && p.GetIndexParameters()[0].ParameterType == typeof(PawnCapacityDef));
        foreach (PawnCapacityDef capacity in DefDatabase<PawnCapacityDef>.AllDefsListForReading)
        {
            object element = Activator.CreateInstance(elementType, nonPublic: true);
            Field(elementType, "status").SetValue(element, Enum.Parse(Field(elementType, "status").FieldType, "Cached"));
            float value = capacity == PawnCapacityDefOf.Manipulation ? manipulation
                : capacity == PawnCapacityDefOf.Moving ? moving : 1f;
            Field(elementType, "value").SetValue(element, value);
            indexer.SetValue(cache, element, new object[] { capacity });
        }
        cacheField.SetValue(pawn.health.capacities, cache);
    }

    private static void TestAmmoPaintGizmosAndScribe()
    {
        Field(typeof(ModsConfig), "biotechActive").SetValue(null, true);
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
        Map map = NewMap();
        diabolusDef.race.baseBodySize = 4f;
        Pawn pawn = NewPawn(map, new IntVec3(5, 0, 5), def: diabolusDef);
        SetCapacities(pawn, 1f, 1f);
        ThingWithComps weapon = NewWeapon();
        GenSpawn.Spawn(weapon, new IntVec3(2, 0, 2), map);
        CompRedGun comp = weapon.GetComp<CompRedGun>();
        Verb_RedGunShoot verb = (Verb_RedGunShoot)weapon.GetComp<CompEquippable>().PrimaryVerb;
        Assert(comp.Ammo == RedGunAmmo.HEAT && comp.Paint == RedGunPaint.BlackIron && comp.Emblem == RedGunEmblemMode.None, "new Red Cannon defaults to HEAT, black iron and no emblem");
        Assert(verb.Projectile == heatDef, "native primary verb selects HEAT by default");

        IEnumerable<Gizmo> groundFirst = comp.CompGetGizmosExtra();
        IEnumerable<Gizmo> groundSecond = comp.CompGetGizmosExtra();
        var ground = groundFirst.OfType<Command_Action>().ToList();
        Assert(ReferenceEquals(groundFirst, groundSecond) && ground.Count == 2 && ground[0].defaultLabel == comp.PaintLabel && ground[1].defaultLabel == comp.EmblemLabel, $"ground selection caches paint and emblem gizmos even without Ideology: same={ReferenceEquals(groundFirst, groundSecond)}, count={ground.Count}, spawned={weapon.Spawned}, holder={weapon.ParentHolder}, faction={weapon.Faction}");
        Assert(comp.EmblemIconPath == "UI/Icons/RedGun_Emblem_None", "default no-emblem mode uses the dedicated no-emblem icon path");
        ground[0].action();
        Assert(comp.Paint == RedGunPaint.GreenCamo, "ground paint gizmo cycles the selected weapon");
        ground[1].action();
        Assert(comp.Emblem == RedGunEmblemMode.RedStar && comp.EmblemIconPath == "UI/Icons/RedGun_Emblem_RedStar", "without Ideology, emblem gizmo switches from no emblem to red star");
        comp.CompGetGizmosExtra().OfType<Command_Action>().Single(x => x.defaultLabel == comp.EmblemLabel).action();
        Assert(comp.Emblem == RedGunEmblemMode.None, "without Ideology, emblem gizmo cycles from red star back to no emblem");

        Ideo ideo = SetupTestIdeo();
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, true);
        var cultural = comp.CompGetGizmosExtra().OfType<Command_Action>().ToList();
        Assert(cultural.Count == 2 && cultural.Any(x => x.defaultLabel == comp.EmblemLabel), "ground selection keeps paint and emblem gizmos when Ideology and a primary culture are active");
        Command_Action emblemCommand = cultural.Single(x => x.defaultLabel == comp.EmblemLabel);
        emblemCommand.action();
        Assert(comp.Emblem == RedGunEmblemMode.RedStar, "with Ideology, emblem gizmo switches from no emblem to red star first");
        comp.CompGetGizmosExtra().OfType<Command_Action>().Single(x => x.defaultLabel == comp.EmblemLabel).action();
        Assert(comp.Emblem == RedGunEmblemMode.PlayerIdeo, "with Ideology, emblem gizmo switches from red star to player culture logo");
        object[] baseArgs = { RedGunPaint.GreenCamo, null };
        bool baseRead = (bool)AccessTools.Method(typeof(RedGunEmblemRenderer), "TryReadBasePixels").Invoke(null, baseArgs);
        Color32[] basePixels = baseArgs[1] as Color32[];
        int unitySightRow = 1024 - 1 - 450;
        Assert(baseRead && basePixels[unitySightRow * 1024 + 304].r == 14 && basePixels[unitySightRow * 1024 + 304].a == 255, "GetPixels32 maps PNG top-down sight row 450 to bottom-up row 573");
        int emblemCenterY = (int)Field(typeof(RedGunEmblemRenderer), "EmblemCenterY").GetValue(null);
        int emblemCenterYImage = (int)Field(typeof(RedGunEmblemRenderer), "EmblemCenterYImage").GetValue(null);
        Assert(emblemCenterYImage == 506 && emblemCenterY == 517, "cultural logo anchor converts image (304,506) to Unity (304,517)");
        object[] composeArgs = { RedGunPaint.GreenCamo, ideo, (Color32)ideo.Color, null };
        bool composed = (bool)AccessTools.Method(typeof(RedGunEmblemRenderer), "TryCompose").Invoke(null, composeArgs);
        Texture2D composedTexture = composeArgs[3] as Texture2D;
        Assert(composed && composedTexture != null && composedTexture.width == 1024 && composedTexture.height == 1024, "Waylith Texture2D compositing creates a readable 1024x1024 cultural base plate");
        if (composed)
        {
            Color32[] composedPixels = composedTexture.GetPixels32();
            Color32 baseCenter = basePixels[emblemCenterY * 1024 + 304];
            Color32 centerPixel = composedPixels[emblemCenterY * 1024 + 304];
            Color32 upperPixel = composedPixels[(emblemCenterY + 20) * 1024 + 304];
            Color32 lowerPixel = composedPixels[(emblemCenterY - 20) * 1024 + 304];
            Assert(!centerPixel.Equals(baseCenter), "cultural logo is composited at the converted 304,517 shroud anchor");
            Assert(!upperPixel.Equals(basePixels[(emblemCenterY + 20) * 1024 + 304]) && lowerPixel.Equals(basePixels[(emblemCenterY - 20) * 1024 + 304]), "asymmetric culture icon remains upright after bottom-up texture composition");
        }
        int cacheBefore = RedGunEmblemRenderer.CachedTextureCount;
        Texture2D textureOne = RedGunEmblemRenderer.GetComposedTexture(RedGunPaint.GreenCamo, ideo);
        Texture2D textureTwo = RedGunEmblemRenderer.GetComposedTexture(RedGunPaint.GreenCamo, ideo);
        Assert(textureOne != null && ReferenceEquals(textureOne, textureTwo) && RedGunEmblemRenderer.CachedTextureCount == cacheBefore + 1, "cultural texture composition is cached and reused by paint/icon/color key");

        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
        Assert(comp.CompGetGizmosExtra().OfType<Command_Action>().Count() == 2, "disabling Ideology keeps the paint and emblem gizmos without errors");
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, true);

        weapon.DeSpawn();
        pawn.equipment.AddEquipment(weapon);
        pawn.equipment.Notify_EquipmentAdded(weapon);
        Assert(!comp.CompGetGizmosExtra().Any(), "equipped weapons do not expose ground-only paint or emblem gizmos");
        var gizmos = pawn.equipment.GetGizmos().OfType<Command_Action>().ToList();
        var gizmosAgain = pawn.equipment.GetGizmos().OfType<Command_Action>().ToList();
        Assert(gizmos.Count == 2 && gizmos.Any(x => x.defaultLabel == comp.AmmoLabel) && gizmos.Any(x => x.defaultLabel == "UD_RedCannon_DropForDiabolus".Translate()), "equipped Diabolus keeps only combat-relevant ammo and drop gizmos");
        Assert(ReferenceEquals(gizmos.Single(x => x.defaultLabel == comp.AmmoLabel), gizmosAgain.Single(x => x.defaultLabel == comp.AmmoLabel)) && ReferenceEquals(gizmos.Single(x => x.defaultLabel == "UD_RedCannon_DropForDiabolus".Translate()), gizmosAgain.Single(x => x.defaultLabel == "UD_RedCannon_DropForDiabolus".Translate())), "equipped ammo and drop Command_Action instances are cached across gizmo queries");
        Pawn outsider = NewPawn(map, new IntVec3(7, 0, 7), enemy, diabolusDef);
        outsider.equipment.AddEquipment(NewWeapon());
        Assert(!outsider.equipment.GetGizmos().OfType<Command_Action>().Any(x => x.defaultLabel.Contains("Red Cannon") || x.defaultLabel == comp.AmmoLabel), "non-player Diabolus receives no Red Cannon control gizmos");

        comp.ToggleAmmo(null);
        var gizmosAfterAmmo = pawn.equipment.GetGizmos().OfType<Command_Action>().ToList();
        Assert(comp.Ammo == RedGunAmmo.HE && verb.Projectile == heDef && verb.verbProps.defaultProjectile == heatDef, "ammo toggle changes only this verb instance, never shared verbProps");
        Assert(!ReferenceEquals(gizmos.Single(x => x.defaultLabel == "UD_RedCannon_HEATAmmo".Translate()), gizmosAfterAmmo.Single(x => x.defaultLabel == "UD_RedCannon_HEAmmo".Translate())) && gizmosAfterAmmo.Any(x => x.defaultLabel == comp.AmmoLabel), "ammo change rebuilds the cached equipped gizmo with the new round label");
        Pawn target = NewPawn(map, new IntVec3(5, 0, 20), enemy);
        Assert(verb.TryStartCastOn(target), "Red Cannon starts a real native warmup");
        Assert(pawn.stances.curStance is Stance_Warmup warmup && warmup.ticksLeft == 138, "2.3 second warmup becomes 138 native ticks");
        comp.ToggleAmmo(pawn);
        Assert(pawn.stances.curStance is Stance_Mobile, "ammo switching cancels the current weapon warmup");
        comp.CyclePaint(pawn);
        Assert(comp.Paint == RedGunPaint.ParadeCamo, "paint cycles through all three schemes");
        comp.ToggleAmmo(null);

        string path = Path.Combine(AppContext.BaseDirectory, "redgun-scribe.xml");
        Scribe.saver.InitSaving(path, "redgun-test");
        Scribe.EnterNode("comp");
        comp.PostExposeData();
        Scribe.ExitNode();
        Scribe.saver.FinalizeSaving();
        comp.ToggleAmmo(null);
        comp.CyclePaint(pawn);
        comp.ToggleEmblem();
        Assert(comp.Ammo == RedGunAmmo.HEAT && comp.Paint == RedGunPaint.BlackIron && comp.Emblem == RedGunEmblemMode.None, "pre-load state differs from saved HE/parade/culture state");
        Scribe.loader.InitLoading(path);
        Scribe.EnterNode("comp");
        comp.PostExposeData();
        Scribe.ExitNode();
        Scribe.loader.FinalizeLoading();
        Assert(comp.Ammo == RedGunAmmo.HE && comp.Paint == RedGunPaint.ParadeCamo && comp.Emblem == RedGunEmblemMode.PlayerIdeo, "Scribe roundtrip restores ammo, paint and emblem");
        Assert(XDocument.Load(path).Root.Element("comp").Element("UD_redGunAmmo").Value == "HE" && XDocument.Load(path).Root.Element("comp").Element("UD_redGunPaint").Value == "ParadeCamo" && XDocument.Load(path).Root.Element("comp").Element("UD_redGunEmblem").Value == "PlayerIdeo", "Scribe field names and enum values are stable");
        Assert(comp.CompInspectStringExtra().Contains(comp.AmmoLabel, StringComparison.OrdinalIgnoreCase) && comp.CompInspectStringExtra().Contains(comp.PaintLabel, StringComparison.OrdinalIgnoreCase) && comp.CompInspectStringExtra().Contains(comp.EmblemLabel, StringComparison.OrdinalIgnoreCase), "inspect string reports current ammo, paint and emblem");
        var stats = comp.SpecialDisplayStats().ToList();
        Assert(stats.Any(x => x.LabelCap == "UD_RedCannon_AmmoSwitch".Translate().CapitalizeFirst() && x.GetExplanationText(StatRequest.For(weapon)).Contains(comp.AmmoLabel))
            && stats.Any(x => x.LabelCap == "UD_RedCannon_SupportedBodySize".Translate().CapitalizeFirst() && x.ValueString == "2.75")
            && stats.Any(x => x.LabelCap == "UD_RedCannon_CosmeticSwitch".Translate().CapitalizeFirst() && x.GetExplanationText(StatRequest.For(weapon)).Contains(comp.EmblemLabel)),
            "InfoCard exposes current ammo, emblem and supported body size");
        Field(typeof(ModsConfig), "biotechActive").SetValue(null, false);
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
    }

    private static Ideo SetupTestIdeo()
    {
        var ideo = (Ideo)RuntimeHelpers.GetUninitializedObject(typeof(Ideo));
        ideo.iconDef = new IdeoIconDef { defName = "QA_RedGun_Culture", iconPath = "UI/Ideoligions/AnimalsA" };
        ideo.primaryFactionColor = new Color(0.20f, 0.55f, 0.85f, 1f);
        Texture2D icon = new Texture2D(16, 16, TextureFormat.RGBA32, mipChain: false);
        var pixels = new Color32[256];
        for (int i = 0; i < pixels.Length; i++)
        {
            int row = i / 16;
            pixels[i] = new Color32(255, 255, 255, (byte)(row >= 8 ? 255 : 0));
        }
        icon.SetPixels32(pixels);
        icon.Apply(false, false);
        Field(typeof(Ideo), "icon").SetValue(ideo, icon);
        player.ideos ??= new FactionIdeosTracker(player);
        Field(typeof(FactionIdeosTracker), "primaryIdeo").SetValue(player.ideos, ideo);
        return ideo;
    }

    private static void TestEquipmentRules()
    {
        Map map = NewMap();
        Pawn pawn = NewPawn(map, new IntVec3(3, 0, 3));
        pawnDef.race.baseBodySize = 1f;
        SetCapacities(pawn, 1.49f, 1.49f);
        Assert(!RedGunEquipmentRules.CanEquip(pawn, weaponDef) && !EquipmentUtility.CanEquip(NewWeapon(), pawn), "1.49% capacities and small body fail both rule and native CanEquip");
        SetCapacities(pawn, 1.50f, 1.50f);
        Assert(RedGunEquipmentRules.CanEquip(pawn, weaponDef), "condition A passes exactly at 150% manipulation and moving");
        SetCapacities(pawn, 1.50f, 1.49f);
        Assert(!RedGunEquipmentRules.CanEquip(pawn, weaponDef), "condition A requires both capacities, not either");
        pawnDef.race.baseBodySize = 2.74f;
        SetCapacities(pawn, 1f, 1f);
        Assert(!RedGunEquipmentRules.CanEquip(pawn, weaponDef), "condition C rejects body size 2.74");
        pawnDef.race.baseBodySize = 2.75f;
        Assert(RedGunEquipmentRules.CanEquip(pawn, weaponDef), "condition C passes exactly at body size 2.75");

        var capacityPatch = new Harmony("qa.redgun.capacity");
        capacityPatch.Patch(AccessTools.Method(typeof(MassUtility), nameof(MassUtility.Capacity)), prefix: new HarmonyMethod(typeof(RedGunQa), nameof(ForceCapacity)));
        try
        {
            pawnDef.race.baseBodySize = 1f;
            Assert(RedGunEquipmentRules.CanEquip(pawn, weaponDef), "condition B passes when caravan capacity equals weapon mass");
        }
        finally
        {
            capacityPatch.UnpatchAll(capacityPatch.Id);
        }

        pawnDef.race.baseBodySize = 1f;
        SetCapacities(pawn, 1f, 1f);
        ThingWithComps rejected = NewWeapon();
        pawn.equipment.AddEquipment(rejected);
        Assert(!pawn.equipment.Contains(rejected) && rejected.Spawned, "actual AddEquipment rejects an unqualified holder and safely places the weapon on the ground");

        Pawn qualified = NewPawn(map, new IntVec3(6, 0, 6), def: diabolusDef);
        SetCapacities(qualified, 1f, 1f);
        ThingWithComps equipped = NewWeapon();
        qualified.equipment.AddEquipment(equipped);
        diabolusDef.race.baseBodySize = 1f;
        SetCapacities(qualified, 1f, 1f);
        qualified.equipment.EquipmentTrackerTick();
        Assert(qualified.equipment.Primary == equipped && !equipped.Spawned, "equip qualification is checked on equip only; losing qualification mid-combat does not drop the Red Cannon");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.EquipmentTrackerTick))) == null, "no EquipmentTrackerTick postfix is installed for Red Cannon");
        diabolusDef.race.baseBodySize = 4f;
        pawnDef.race.baseBodySize = 1f;
    }

    private static bool ForceCapacity(ref float __result, Pawn p)
    {
        __result = 126f;
        return false;
    }

    private static bool ForceHostile(Faction fac, Faction other, ref bool __result)
    {
        if (fac == enemy && other == player)
        {
            __result = true;
            return false;
        }
        return true;
    }

    private static void TestHighPressureMisfire()
    {
        Assert(CompRedGun.GetMisfireChance(.81f) == 0f, "misfire risk is zero above 80% durability");
        Assert(Near(CompRedGun.GetMisfireChance(.80f), .02f), "misfire risk starts at exactly 2% at 80% durability");
        Assert(Near(CompRedGun.GetMisfireChance(.40f), .14f), "misfire risk follows the quadratic severity curve at 40% durability");
        Assert(Near(CompRedGun.GetMisfireChance(0f), .50f), "misfire risk approaches 50% near destruction");
        Assert(CompRedGun.GetMisfireChance(.79f) > CompRedGun.GetMisfireChance(.80f) && CompRedGun.GetMisfireChance(.20f) > CompRedGun.GetMisfireChance(.79f), "misfire risk rises monotonically as durability falls");

        Map map = NewMap();
        Pawn pawn = NewPawn(map, new IntVec3(4, 0, 4), enemy);
        Field(typeof(Thing), "mapIndexOrState").SetValue(pawn, (sbyte)-1);
        ThingWithComps weapon = NewWeapon();
        CompRedGun comp = weapon.GetComp<CompRedGun>();
        weapon.HitPoints = 261;
        Assert(!comp.TryMisfire(pawn, 0f), "81% durability never misfires");
        weapon.HitPoints = 260;
        Assert(!comp.TryMisfire(pawn, .02f), "roll equal to the 2% threshold does not misfire");
        Assert(comp.TryMisfire(pawn, .019f) && weapon.HitPoints < 260, "a qualifying roll bursts the barrel and damages the weapon");
        Assert(comp.SpecialDisplayStats().Any(x => x.LabelCap == "UD_RedCannon_HighPressure".Translate().CapitalizeFirst()
            && x.GetExplanationText(StatRequest.For(weapon)).Contains(comp.MisfireChance.ToStringPercent())),
            "InfoCard exposes the current barrel-burst risk");
    }

    private static void TestInformationFireControl()
    {
        Map map = NewMap(60);
        Pawn shooter = NewPawn(map, new IntVec3(10, 0, 30), player, diabolusDef, register: true);
        SetCapacities(shooter, 1f, 1f);
        ThingWithComps shooterWeapon = NewWeapon(cslr4Def);
        shooter.equipment.AddEquipment(shooterWeapon);
        shooter.equipment.Notify_EquipmentAdded(shooterWeapon);
        Verb shooterVerb = shooterWeapon.GetComp<CompEquippable>().PrimaryVerb;
        Pawn target = NewPawn(map, new IntVec3(30, 0, 30), enemy, register: true);
        LocalTargetInfo localTarget = target;
        Assert(Near(InformationFireControl.GetBonus(shooter, localTarget), 0f), "a lone network shooter never buffs itself");

        var providers = new List<Pawn>();
        for (int i = 0; i < 4; i++)
        {
            Pawn provider = NewPawn(map, new IntVec3(5 - i, 0, 30), player, diabolusDef, register: true);
            ThingWithComps providerWeapon = NewWeapon();
            provider.equipment.AddEquipment(providerWeapon);
            provider.equipment.Notify_EquipmentAdded(providerWeapon);
            Verb providerVerb = providerWeapon.GetComp<CompEquippable>().PrimaryVerb;
            provider.stances.SetStance(new Stance_Cooldown(100, localTarget, providerVerb));
            providers.Add(provider);
        }
        Assert(InformationFireControl.IsProviding(providers[0], shooter, localTarget), "a friendly primary network weapon in target-focused cooldown is a valid provider");
        Assert(Near(InformationFireControl.GetBonus(shooter, localTarget, out int one), .10f) && one == 4, $"four providers are counted but total bonus is capped at +10%: bonus={InformationFireControl.GetBonus(shooter, localTarget, out int oneAgain)}, count={oneAgain}");
        var spawned = (List<Pawn>)Field(typeof(MapPawns), "pawnsSpawned").GetValue(map.mapPawns);
        spawned.Clear();
        spawned.Add(shooter);
        spawned.Add(target);
        spawned.Add(providers[0]);
        spawned.Add(providers[1]);
        Assert(Near(InformationFireControl.GetBonus(shooter, localTarget, out int two), .08f) && two == 2, $"two providers cap at +8%: bonus={InformationFireControl.GetBonus(shooter, localTarget, out int twoAgain)}, count={twoAgain}, p0={InformationFireControl.IsProviding(providers[0], shooter, localTarget)}/{InformationFireControl.ProviderContribution(providers[0], localTarget)}, p1={InformationFireControl.IsProviding(providers[1], shooter, localTarget)}/{InformationFireControl.ProviderContribution(providers[1], localTarget)}");
        spawned.Clear();
        spawned.Add(shooter);
        spawned.Add(target);
        spawned.Add(providers[0]);
        Assert(Near(InformationFireControl.GetBonus(shooter, localTarget, out int single), .05f) && single == 1, "one provider caps at +5%");
        Assert(Near(InformationFireControl.ProviderContribution(providers[0], localTarget), .05f), "100% provider weapon accuracy gives the full +5% contribution");
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyTouch, .89f);
        Assert(Near(InformationFireControl.ProviderContribution(providers[0], new LocalTargetInfo(new IntVec3(6, 0, 30))), 0f), "the native 89% baseline provider accuracy gives zero network bonus");
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyTouch, .95f);
        Assert(Near(InformationFireControl.ProviderContribution(providers[0], new LocalTargetInfo(new IntVec3(6, 0, 30))), .05f * (.95f - .89f) / .11f), "provider accuracy above the 89% baseline produces a monotonically larger contribution");
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyTouch, .85f);

        providers[0].stances.SetStance(new Stance_Cooldown(100, new LocalTargetInfo(new IntVec3(30, 0, 31)), providers[0].equipment.Primary.GetComp<CompEquippable>().PrimaryVerb));
        Assert(!InformationFireControl.IsProviding(providers[0], shooter, localTarget), "a provider aimed at a different cell is excluded");
        providers[0].stances.SetStance(new Stance_Cooldown(100, localTarget, providers[0].equipment.Primary.GetComp<CompEquippable>().PrimaryVerb));
        providers[0].SetFactionDirect(enemy);
        var hostilePatch = new Harmony("qa.redgun.hostile-provider");
        hostilePatch.Patch(AccessTools.Method(typeof(FactionUtility), "HostileTo"),
            prefix: new HarmonyMethod(typeof(RedGunQa), nameof(ForceHostile)));
        try
        {
            Assert(!InformationFireControl.IsProviding(providers[0], shooter, localTarget), "a hostile provider is excluded");
        }
        finally
        {
            hostilePatch.UnpatchAll(hostilePatch.Id);
        }
        providers[0].SetFactionDirect(player);

        shooterWeapon.GetComp<CompCSLR4>().ToggleMode(null);
        cslr4Def.SetStatBaseValue(StatDefOf.AccuracyMedium, 1.04f);
        ShotReport report = ShotReport.HitReportFor(shooter, shooterVerb, target);
        float expectedPrecision = CompCSLR4.PrecisionOverflowBonus(shooterWeapon, 20f);
        float expectedTotalBonus = expectedPrecision + .05f;
        Assert(Near(Field(typeof(ShotReport), "offsetFromDarkness").GetValue(report) is float offset ? offset : -1f, expectedTotalBonus), "ShotReport combines CS/LR4 precision overflow with the network bonus");
        string text = report.GetTextReadout();
        Assert(text.Contains("UD_CSLR4_PrecisionOverflow".Translate()) && text.Contains("UD_InformationFireControl".Translate()), "ShotReport panel shows precision and network lines together");
        float shooterFactor = (float)Field(typeof(ShotReport), "factorFromShooterAndDist").GetValue(report);
        float equipmentFactor = (float)Field(typeof(ShotReport), "factorFromEquipment").GetValue(report);
        float expectedFinal = Mathf.Clamp01(Mathf.Clamp01(Mathf.Max(.0201f, shooterFactor * equipmentFactor + expectedTotalBonus)) * report.PassCoverChance);
        Assert(Near(report.TotalEstimatedHitChance, expectedFinal), $"network bonus contributes to the native final hit chance: actual={report.TotalEstimatedHitChance}, expected={expectedFinal}, bonus={expectedTotalBonus}");
        cslr4Def.SetStatBaseValue(StatDefOf.AccuracyMedium, .90f);
    }

    private static Thing MakeTarget(Map map, IntVec3 cell)
    {
        Thing target = ThingMaker.MakeThing(targetDef);
        target.Position = cell;
        target.HitPoints = target.MaxHitPoints;
        Field(typeof(Thing), "mapIndexOrState").SetValue(target, (sbyte)Find.Maps.IndexOf(map));
        map.listerThings.Add(target);
        map.thingGrid.Register(target);
        return target;
    }

    private static void TestProjectileEffects()
    {
        Map map = NewMap(50);
        Pawn launcher = NewPawn(map, new IntVec3(5, 0, 5), player, diabolusDef);
        IntVec3[] eastBehind = { new IntVec3(1, 0, 0), new IntVec3(2, 0, 0), new IntVec3(3, 0, 0) };
        IntVec3[] westBehind = { new IntVec3(-1, 0, 0), new IntVec3(-2, 0, 0), new IntVec3(-3, 0, 0) };
        IntVec3[] northBehind = { new IntVec3(0, 0, 1), new IntVec3(0, 0, 2), new IntVec3(0, 0, 3) };
        IntVec3[] southBehind = { new IntVec3(0, 0, -1), new IntVec3(0, 0, -2), new IntVec3(0, 0, -3) };
        AssertConeDirection(map, new IntVec3(10, 0, 10), Vector3.right, eastBehind, launcher, "east");
        AssertConeDirection(map, new IntVec3(10, 0, 30), Vector3.left, westBehind, launcher, "west");
        AssertConeDirection(map, new IntVec3(30, 0, 30), Vector3.forward, northBehind, launcher, "north");
        AssertConeDirection(map, new IntVec3(30, 0, 10), Vector3.back, southBehind, launcher, "south");
        AssertConeDirection(map, new IntVec3(40, 0, 40), new Vector3(1f, 0f, 1f),
            new[] { new IntVec3(1, 0, 1), new IntVec3(2, 0, 2) }, launcher, "diagonal");

        bool boundarySafe = true;
        try { Projectile_RedGunHEAT.ApplyAftereffect(map, new IntVec3(0, 0, 0), Vector3.back, launcher, weaponDef, heatDef, null, null); }
        catch { boundarySafe = false; }
        Assert(boundarySafe, "HEAT aftereffect clamps safely at map boundaries");
        Assert(Projectile_RedGunHEAT.IsInCone(Vector3.zero, new Vector3(5f, 0f, 0f), Vector3.right), "cone geometry includes a point straight ahead at radius 5");
        Assert(!Projectile_RedGunHEAT.IsInCone(Vector3.zero, new Vector3(-2f, 0f, 0f), Vector3.right), "cone geometry excludes a point behind the impact");
        Assert(Projectile_RedGunHEAT.IsInCone(Vector3.zero, new Vector3(2.7716386f, 0f, 1.1480502f), Vector3.right), "cone geometry includes the 22.5-degree half-angle boundary of the 45-degree cone");
        Assert(!Projectile_RedGunHEAT.IsInCone(Vector3.zero, new Vector3(1f, 0f, 1f), Vector3.right), "cone geometry excludes points outside the 22.5-degree half-angle");
        Assert(!Projectile_RedGunHEAT.IsInCone(Vector3.zero, new Vector3(5.5f, 0f, 0f), Vector3.right), "cone geometry excludes points beyond radius 5");
        IntVec3 coneCenter = new IntVec3(20, 0, 20);
        List<IntVec3> eastCone = Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, Vector3.right);
        Assert(eastCone.Contains(new IntVec3(25, 0, 20)) && eastCone.Contains(new IntVec3(21, 0, 21)) && eastCone.Contains(new IntVec3(23, 0, 21)), "permissive 5-cell 45-degree cone includes full 5-cell reach and edge-intersected shoulder cells");
        Assert(!eastCone.Contains(new IntVec3(20, 0, 21)) && !eastCone.Contains(new IntVec3(19, 0, 20)), "permissive cone does not bleed laterally onto the impact line or behind the impact");
        Assert(Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, new Vector3(1f, 0f, -.1f)).Contains(new IntVec3(22, 0, 19)), "override-cell cone includes the east-forward sector");
        Assert(Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, new Vector3(-1f, 0f, -.1f)).Contains(new IntVec3(18, 0, 19)) && Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, new Vector3(-1f, 0f, .1f)).Contains(new IntVec3(18, 0, 21)), "override-cell cone keeps both halves when firing west across the +/-180-degree seam");
        Assert(Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, new Vector3(-.1f, 0f, -1f)).Contains(new IntVec3(19, 0, 18)), "override-cell cone includes the north-forward sector");
        Assert(Projectile_RedGunHEAT.BuildConeCells(map, coneCenter, new Vector3(-.1f, 0f, 1f)).Contains(new IntVec3(19, 0, 22)), "override-cell cone includes the south-forward sector");

        MethodInfo drawHighlight = typeof(Verb_RedGunShoot).GetMethod(nameof(Verb.DrawHighlight), BindingFlags.Instance | BindingFlags.Public);
        Assert(drawHighlight != null && drawHighlight.DeclaringType == typeof(Verb_RedGunShoot), "Verb_RedGunShoot overrides native DrawHighlight for ammo-specific targeting previews");
        IntVec3 previewCaster = new IntVec3(20, 0, 10);
        IntVec3 previewImpact = new IntVec3(25, 0, 15);
        List<IntVec3> previewCells = Verb_RedGunShoot.BuildPreviewConeCells(map, previewCaster, previewImpact);
        List<IntVec3> explosionCells = Projectile_RedGunHEAT.BuildConeCells(map, previewImpact, (previewImpact - previewCaster).ToVector3());
        Assert(previewCells.SequenceEqual(explosionCells) && previewCells.Contains(previewImpact), "HEAT targeting preview uses the exact same cone cells as the live aftereffect");

        Thing heInside = MakeTarget(map, new IntVec3(45, 0, 10));
        Thing heOutside = MakeTarget(map, new IntVec3(49, 0, 49));
        DamageDef heDamage = DefDatabase<DamageDef>.GetNamed("UD_RedCannonHE");
        GenExplosion.DoExplosion(new IntVec3(45, 0, 10), map, 3f, heDamage, launcher,
            damAmount: 65, armorPenetration: .65f, weapon: weaponDef, projectile: heDef,
            doVisualEffects: false, doSoundEffects: false);
        TickExplosions(map);
        Assert(heInside.HitPoints < heInside.MaxHitPoints, "HE damage type damages targets inside its circular radius");
        Assert(heOutside.HitPoints == heOutside.MaxHitPoints, "HE damage type leaves targets outside its circular radius untouched");
    }

    private static void AssertConeDirection(Map map, IntVec3 center, Vector3 direction,
        IntVec3[] behindOffsets, Pawn launcher, string label)
    {
        Thing primary = MakeTarget(map, center);
        var frontTargets = new List<Thing>();
        var behindTargets = new List<Thing>();
        List<IntVec3> cells = Projectile_RedGunHEAT.BuildConeCells(map, center, direction);
        Assert(cells.Contains(center), label + " HEAT cone uses the impact cell as its apex");
        foreach (IntVec3 offset in behindOffsets)
        {
            IntVec3 behind = center + offset;
            IntVec3 front = center - offset;
            behindTargets.Add(MakeTarget(map, behind));
            frontTargets.Add(MakeTarget(map, front));
            Assert(cells.Contains(behind), label + " HEAT cone includes behind cell " + behind);
            Assert(!cells.Contains(front), label + " HEAT cone excludes front cell " + front);
        }
        Projectile_RedGunHEAT.ApplyAftereffect(map, center, direction, launcher, weaponDef, heatDef, primary, primary);
        TickExplosions(map);
        Assert(primary.HitPoints == primary.MaxHitPoints, label + " directly hit primary target is excluded from HEAT aftereffect damage");
        Assert(frontTargets.All(x => x.HitPoints == x.MaxHitPoints), label + " targets in front of the impact receive no HEAT aftereffect damage");
        Assert(behindTargets.All(x => x.HitPoints < x.MaxHitPoints), label + " targets behind the impact inside the 45-degree cone receive HEAT aftereffect damage");
    }

    private static void TickExplosions(Map map)
    {
        Explosion[] explosions = map.listerThings.AllThings.OfType<Explosion>().ToArray();
        MethodInfo tick = AccessTools.Method(typeof(Explosion), "Tick");
        int start = Find.TickManager.TicksGame;
        for (int i = 1; i <= 24; i++)
        {
            Find.TickManager.DebugSetTicksGame(start + i);
            for (int j = 0; j < explosions.Length; j++)
            {
                if (!explosions[j].Destroyed)
                {
                    tick.Invoke(explosions[j], null);
                }
            }
        }
    }

    private static void TestDiabolusWeaponLoop()
    {
        Map map = NewMap();
        Field(typeof(ModsConfig), "biotechActive").SetValue(null, true);
        try
        {
            Type integration = typeof(CompRedGun).Assembly.GetType("AyameICCT.DiabolusRedGunIntegration");
            Type redGunIntegration = typeof(CompRedGun).Assembly.GetType("AyameICCT.RedGunIntegration");
            Pawn diabolus = NewPawn(map, new IntVec3(10, 0, 10), player, diabolusDef, register: true);
            ThingWithComps menuGun = NewWeapon();
            GenSpawn.Spawn(menuGun, new IntVec3(11, 0, 10), map);
            FloatMenuContext menuContext = MakeFloatMenuContext(diabolus, map);
            var equipProvider = new FloatMenuOptionProvider_Equip();
            FloatMenuMakerMap.currentProvider = equipProvider;
            bool menuPawnValid = equipProvider.SelectedPawnValid(diabolus, menuContext);
            List<FloatMenuOption> equipOptions = equipProvider.GetOptionsFor(menuGun, menuContext).ToList();
            FloatMenuMakerMap.currentProvider = null;
            Assert(menuPawnValid && equipOptions.Count == 1 && equipOptions[0].Label == "Equip".Translate(menuGun.LabelShort), "player Diabolus gets exactly one native right-click Equip option for a reachable Red Cannon");
            ThingWithComps otherGun = (ThingWithComps)ThingMaker.MakeThing(cannonDef);
            GenSpawn.Spawn(otherGun, new IntVec3(12, 0, 10), map);
            FloatMenuMakerMap.currentProvider = equipProvider;
            List<FloatMenuOption> otherEquipOptions = equipProvider.GetOptionsFor(otherGun, menuContext).ToList();
            FloatMenuMakerMap.currentProvider = null;
            Assert(otherEquipOptions.Count == 0, "player Diabolus does not get a vanilla Equip option for non-Red-Cannon weapons");
            otherGun.Destroy();
            object[] fffArgs = { null, menuGun, menuContext };
            bool fffOriginal = (bool)AccessTools.Method(redGunIntegration, "BeforeFffProviderOptions").Invoke(null, fffArgs);
            Assert(!fffOriginal && fffArgs[0] is IEnumerable<FloatMenuOption> fffOptions && !fffOptions.Any(), "FFF weapon provider is suppressed for player Diabolus so it cannot duplicate the vanilla Equip option");
            object[] vanillaArgs = { null, menuGun, menuContext };
            Assert((bool)AccessTools.Method(redGunIntegration, "BeforeVanillaEquipOption").Invoke(null, vanillaArgs), "vanilla Equip option is not suppressed for player Diabolus even when FFF is installed");
            menuGun.Destroy();

            ThingWithComps original = (ThingWithComps)ThingMaker.MakeThing(cannonDef);
            diabolus.equipment.AddEquipment(original);
            ThingWithComps redGun = NewWeapon();
            redGun.GetComp<CompRedGun>().ToggleAmmo(null);
            redGun.GetComp<CompRedGun>().CyclePaint(null);
            diabolus.equipment.MakeRoomFor(redGun);
            Assert(original.Destroyed, "equipping the Red Cannon destroys the native destroy-on-drop hellsphere cannon");
            diabolus.equipment.AddEquipment(redGun);
            Assert(diabolus.equipment.Primary == redGun && !redGun.def.destroyOnDrop, "Diabolus equips the persistent Red Cannon without mutating destroyOnDrop");
            equipmentAddedNotifications = 0;
            var notifyPatch = new Harmony("qa.redgun.notify-count");
            notifyPatch.Patch(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.Notify_EquipmentAdded)),
                prefix: new HarmonyMethod(typeof(RedGunQa), nameof(CountEquipmentAdded)));
            try
            {
                Assert(diabolus.equipment.TryDropEquipment(redGun, out _, diabolus.Position, forbid: false), "Diabolus can drop the Red Cannon intact");
                Assert(equipmentAddedNotifications == 1, "regrown hellsphere cannon triggers exactly one automatic Notify_EquipmentAdded");
            }
            finally
            {
                notifyPatch.UnpatchAll(notifyPatch.Id);
            }
            Assert(diabolus.equipment.Primary?.def == cannonDef && redGun.Spawned && !redGun.Destroyed, "dropping the Red Cannon spawns it intact and regrows the native cannon");
            Assert(redGun.GetComp<CompRedGun>().Ammo == RedGunAmmo.HE && redGun.GetComp<CompRedGun>().Paint == RedGunPaint.GreenCamo, "dropped Red Cannon preserves ammo and paint state");

            diabolus.equipment.MakeRoomFor(redGun);
            diabolus.equipment.AddEquipment(redGun);
            AccessTools.Method(integration, "BeforeKill").Invoke(null, new object[] { diabolus });
            Assert(diabolus.equipment.Primary == null && redGun.Spawned && !redGun.Destroyed, "death drops the Red Cannon without regrowing an extra cannon");
            Assert(!map.listerThings.AllThings.Any(x => x.def == cannonDef), "death path leaves no extra hellsphere cannon on the map");

            Pawn downed = NewPawn(map, new IntVec3(11, 0, 11), player, diabolusDef, register: true);
            ThingWithComps downedGun = NewWeapon();
            downed.equipment.AddEquipment(downedGun);
            Field(typeof(Pawn_HealthTracker), "healthState").SetValue(downed.health, PawnHealthState.Down);
            int cannonsBeforeDown = map.listerThings.AllThings.Count(x => x.def == cannonDef);
            downed.equipment.DestroyAllEquipment();
            Assert(downed.Downed && !downed.Dead && downed.equipment.Primary == null && downedGun.Spawned && !downedGun.Destroyed, "downed player Diabolus drops the Red Cannon intact instead of destroying it");
            Assert(map.listerThings.AllThings.Count(x => x.def == cannonDef) == cannonsBeforeDown, "downed gear-destruction path does not regrow an extra hellsphere cannon");

            Pawn dismantled = NewPawn(map, new IntVec3(12, 0, 12), player, diabolusDef, register: true);
            ThingWithComps dismantledGun = NewWeapon();
            dismantled.equipment.AddEquipment(dismantledGun);
            AccessTools.Method(integration, "BeforeDestroy").Invoke(null, new object[] { dismantled, DestroyMode.Deconstruct });
            Assert(dismantled.equipment.Primary == null && dismantledGun.Spawned, "deconstruction drops the Red Cannon instead of destroying it");

            Pawn enemyDiabolus = NewPawn(map, new IntVec3(14, 0, 14), enemy, diabolusDef, register: true);
            ThingWithComps enemyGun = NewWeapon();
            enemyDiabolus.equipment.AddEquipment(enemyGun);
            enemyDiabolus.equipment.TryDropEquipment(enemyGun, out _, enemyDiabolus.Position, forbid: false);
            Assert(enemyDiabolus.equipment.Primary == null, "enemy Diabolus does not receive player-only cannon regrowth");
        }
        finally
        {
            Field(typeof(ModsConfig), "biotechActive").SetValue(null, false);
        }
    }

    private static FloatMenuContext MakeFloatMenuContext(Pawn pawn, Map map)
    {
        var context = (FloatMenuContext)RuntimeHelpers.GetUninitializedObject(typeof(FloatMenuContext));
        context.allSelectedPawns = new List<Pawn> { pawn };
        context.map = map;
        return context;
    }

    private static void CountEquipmentAdded(ThingWithComps eq)
    {
        equipmentAddedNotifications++;
    }

    private static void TestOptionalPatches()
    {
        var muzzle = new XmlDocument();
        muzzle.LoadXml("<Defs><ThingDef><defName>UD_RedCannon105mm</defName></ThingDef></Defs>");
        SetMod("issaczhuang.muzzleflash", "Muzzle Flash", true);
        XmlNode redGunMuzzle = XmlFile(Path.Combine(Root, @"Patches\UD_MuzzleFlash.xml")).SelectSingleNode("Patch/Operation[2]");
        Assert(DirectXmlToObject.ObjectFromXml<PatchOperation>(redGunMuzzle, false).Apply(muzzle), "Red Cannon Muzzle Flash patch applies when the optional mod is present");
        XmlNode props = muzzle.SelectSingleNode("Defs/ThingDef/modExtensions/li[@Class='MuzzleFlash.MuzzleFlashProps']");
        Assert(props != null && props["drawSize"].InnerText == "(4,4)" && props["offsets"].FirstChild.InnerText == "(1.68,0)", "Red Cannon Muzzle Flash scales to (4,4) with the 3.5-size muzzle offset (1.68,0)");
        SetMod("issaczhuang.muzzleflash", "Muzzle Flash", false);
    }

    private static void SetMod(string packageId, string name, bool active)
    {
        if (!active)
        {
            Field(typeof(ModLister), "mods").SetValue(null, new List<ModMetaData>());
            Field(typeof(ModLister), "modsByPackageId").SetValue(null, new Dictionary<string, List<ModMetaData>>());
            Field(typeof(ModLister), "modsByPackageIdIgnorePostfix").SetValue(null, new Dictionary<string, List<ModMetaData>>());
            Field(typeof(ModsConfig), "activeModsHashSet").SetValue(null, new HashSet<string>());
            return;
        }
        var mod = (ModMetaData)RuntimeHelpers.GetUninitializedObject(typeof(ModMetaData));
        mod.packageIdLowerCase = packageId;
        object meta = RuntimeHelpers.GetUninitializedObject(Field(typeof(ModMetaData), "meta").FieldType);
        Field(meta.GetType(), "name").SetValue(meta, name);
        Field(typeof(ModMetaData), "meta").SetValue(mod, meta);
        var list = new List<ModMetaData> { mod };
        var index = list.ToDictionary(x => x.PackageId, x => new List<ModMetaData> { x });
        Field(typeof(ModLister), "mods").SetValue(null, list);
        Field(typeof(ModLister), "modsByPackageId").SetValue(null, index);
        Field(typeof(ModLister), "modsByPackageIdIgnorePostfix").SetValue(null, index);
        Field(typeof(ModsConfig), "activeModsHashSet").SetValue(null, new HashSet<string> { mod.PackageId });
    }

    private static XmlDocument XmlFile(string path)
    {
        var doc = new XmlDocument();
        doc.Load(path);
        return doc;
    }

    private static FieldInfo Field(Type type, string name)
        => type.GetField(name, BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)
            ?? throw new MissingFieldException(type.FullName, name);
}

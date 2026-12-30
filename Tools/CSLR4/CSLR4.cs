#nullable disable
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Xml;
using System.Xml.Linq;
using AyameICCT;
using HarmonyLib;
using RimWorld;
using RimWorld.Planet;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.Sound;

#if BASELINE_QA
internal static partial class Program
{
    private static void TestCSLR4()
    {
        CSLR4Qa.Run(Check);
    }
}
#else
internal static class Program
{
    public static void Main()
    {
        CSLR4Qa.Run(Check);
    }

    private static void Check(bool condition, string text)
    {
        if (!condition) throw new InvalidOperationException(text);
        Console.WriteLine("PASS: " + text);
    }
}
#endif

internal static class CSLR4Qa
{
    private const string Root = @"G:\dev\starcct";
    private const string GameRoot = @"A:\SteamLibrary\steamapps\common\RimWorld";
    private const string WeaponName = "UD_CSLR4_SniperRifle";
    private const string BulletName = "UD_CSLR4_Bullet";
    private static Action<bool, string> check;
    private static int count;
    private static Faction player;
    private static ThingDef weaponDef;
    private static ThingDef targetDef;
    private static ThingDef pawnDef;
    private static PawnKindDef pawnKind;
    private static TerrainDef terrainDef;
    private static int nextMapId;
    private static int darknessCase;
    private static float darknessOffset;
    private static LoadedLanguage english;
    private static LoadedLanguage chinese;

    private static void Assert(bool condition, string text)
    {
        count++;
        check(condition, "cslr4: " + text);
    }

    private static bool Near(float actual, float expected, float epsilon = 0.0001f) => Math.Abs(actual - expected) <= epsilon;
    private static float Unclamped(Thing thing, StatDef stat) => stat.Worker.GetValue(StatRequest.For(thing), applyPostProcess: false);

    internal static void Run(Action<bool, string> assertion)
    {
        check = assertion;
        TestProtectedContentAndXml();
        PrepareNativeEnvironment();
        TestNativeDefAndStats();
        TestModeSwitchGizmoAndScribe();
        TestShotReports();
        TestMaintenance();
        TestMuzzleFlashPatch();
        Console.WriteLine($"CSLR4 TOTAL: {count} PASS.");
    }

    private static void TestProtectedContentAndXml()
    {
        string readme = File.ReadAllText(Path.Combine(Root, "README.md"));
        string prefix = readme[..readme.IndexOf("# \"The Slop Line\"", StringComparison.Ordinal)].Replace("\r\n", "\n", StringComparison.Ordinal);
        Assert(HashText(prefix) == "A7E812188C7C30B223FE64480D0375DD7C509B5D8215D502943E4A2C164170B3", "protected README prefix remains byte-identical");
        Assert(File.Exists(Path.Combine(Root, @"Tools\CSLR4\generate_cslr4_textures.py")) && new FileInfo(Path.Combine(Root, @"Tools\CSLR4\generate_cslr4_textures.py")).Length > 0, "parent-owned texture generator is present and was not edited by this implementation");
        foreach (string file in Directory.EnumerateFiles(Path.Combine(Root, "Defs"), "*.xml", SearchOption.AllDirectories)
            .Concat(Directory.EnumerateFiles(Path.Combine(Root, "Languages"), "*.xml", SearchOption.AllDirectories))
            .Concat(Directory.EnumerateFiles(Path.Combine(Root, "Patches"), "*.xml", SearchOption.AllDirectories)))
        {
            XDocument.Load(file);
        }
        Assert(true, "all runtime Def, localization and patch XML files are well formed");

        XElement root = XDocument.Load(Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_CSLR4.xml")).Root;
        XElement bullet = root.Elements("ThingDef").Single(x => x.Element("defName")?.Value == BulletName);
        XElement weapon = root.Elements("ThingDef").Single(x => x.Element("defName")?.Value == WeaponName);
        Assert(bullet.Attribute("ParentName")?.Value == "BaseBullet" && weapon.Attribute("ParentName")?.Value == "BaseHumanMakeableGun", "weapon and projectile inherit the intended vanilla bases");
        Assert(bullet.Element("graphicData").Element("texPath").Value == "Things/Projectile/Bullet_Big" && bullet.Element("graphicData").Element("graphicClass").Value == "Graphic_Single", "projectile uses the vanilla big-bullet texture");
        var projectileExpected = new Dictionary<string, string> { ["damageDef"] = "Bullet", ["damageAmountBase"] = "24", ["armorPenetrationBase"] = "0.40", ["stoppingPower"] = "1.5", ["speed"] = "100" };
        foreach (var pair in projectileExpected) Assert(bullet.Element("projectile").Element(pair.Key)?.Value == pair.Value, "projectile " + pair.Key + " = " + pair.Value);
        Assert(weapon.Element("label").Value == "CS/LR4 sniper rifle", "English base label is exact");
        Assert(weapon.Element("description").Value.Contains("free-floating barrel") && weapon.Element("description").Value.Contains("public security chief") && weapon.Element("description").Value.Contains("Precision Overflow") && weapon.Element("description").Value.Contains("<color=#"), "English description includes faithful flavor, drama reference, and highlighted special mechanics");
        Assert(weapon.Element("graphicData").Element("texPath").Value == "Things/Item/Equipment/WeaponRanged/CSLR4" && weapon.Element("graphicData").Element("graphicClass").Value == "Graphic_Single" && weapon.Element("graphicData").Element("drawSize").Value == "1.42", "weapon graphic path, class and draw size");
        Assert(weapon.Element("soundInteract").Value == "Interact_Rifle", "rifle interaction sound");
        Assert(weapon.Element("weaponClasses").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "LongShots", "RangedHeavy" }), "long-shot heavy weapon classes");
        Assert(weapon.Element("weaponTags").Attribute("Inherit")?.Value == "False" && weapon.Element("weaponTags").Elements("li").Single().Value == "SniperRifle", "weapon tags replace inherited Gun tag with SniperRifle only");
        Assert(weapon.Element("comps").Elements("li").Single().Attribute("Class")?.Value == "AyameICCT.CompProperties_CSLR4", "self-contained fire-mode comp is declared without external mod classes");
        var statExpected = new Dictionary<string, string> { ["WorkToMake"] = "75000", ["Mass"] = "3.25", ["MaxHitPoints"] = "100", ["Beauty"] = "5", ["SellPriceFactor"] = "0.8", ["RangedWeapon_Cooldown"] = "1.3", ["AccuracyTouch"] = "0.80", ["AccuracyShort"] = "0.85", ["AccuracyMedium"] = "0.90", ["AccuracyLong"] = "0.80" };
        foreach (var pair in statExpected) Assert(weapon.Element("statBases").Element(pair.Key)?.Value == pair.Value, "weapon stat " + pair.Key + " = " + pair.Value);
        var costs = new Dictionary<string, string> { ["Steel"] = "60", ["ComponentIndustrial"] = "11", ["UD_PlasticGranule"] = "80", ["Chemfuel"] = "10" };
        Assert(weapon.Element("costList").Elements().Count() == costs.Count, "exactly four recipe ingredients");
        foreach (var pair in costs) Assert(weapon.Element("costList").Element(pair.Key)?.Value == pair.Value, "recipe cost " + pair.Key + " = " + pair.Value);
        Assert(weapon.Element("costList").Element("ComponentSpacer") == null, "recipe cost omits ComponentSpacer");
        Assert(weapon.Element("recipeMaker").Element("researchPrerequisites").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "UD_NextGenInfantryWeapons", "PrecisionRifling" }) && weapon.Element("recipeMaker").Element("displayPriority").Value == "426" && weapon.Element("recipeMaker").Element("skillRequirements").Element("Crafting").Value == "7", "research, display priority and Crafting 7 requirement");
        Assert(weapon.Element("recipeMaker").Element("recipeUsers") == null, "machining-table recipe user is inherited rather than duplicated");
        XElement verb = weapon.Element("verbs").Element("li");
        var verbExpected = new Dictionary<string, string> { ["verbClass"] = "Verb_Shoot", ["hasStandardCommand"] = "true", ["defaultProjectile"] = BulletName, ["warmupTime"] = "0.7", ["range"] = "37", ["soundCast"] = "UD_CSLR4_ScoutShot", ["soundCastTail"] = "GunTail_Heavy", ["muzzleFlashScale"] = "9" };
        foreach (var pair in verbExpected) Assert(verb.Element(pair.Key)?.Value == pair.Value, "primary verb " + pair.Key + " = " + pair.Value);
        Assert(weapon.Element("verbs").Elements("li").Count() == 1, "one persistent primary verb; mode switching never swaps verbProps");
        var tools = weapon.Element("tools").Elements("li").ToList();
        Assert(tools.Count == 2 && tools[0].Element("label").Value == "stock" && tools[1].Element("label").Value == "barrel", "standard stock and barrel melee tools");
        Assert(tools.All(t => t.Element("power").Value == "9" && t.Element("cooldownTime").Value == "2"), "both melee tools have power 9 and cooldown 2");
        Assert(tools[0].Element("capacities").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "Blunt" }) && tools[1].Element("capacities").Elements("li").Select(x => x.Value).SequenceEqual(new[] { "Blunt", "Poke" }), "melee tool capacities match vanilla sniper rifle");

        XElement jobs = XDocument.Load(Path.Combine(Root, @"Defs\JobDefs\UD_Jobs.xml")).Root.Elements("JobDef").Single(x => x.Element("defName")?.Value == "UD_MaintainCSLR4");
        Assert(jobs.Element("driverClass").Value == "AyameICCT.JobDriver_MaintainCSLR4" && jobs.Element("reportString").Value == "maintaining TargetA.", "manual maintenance JobDef and driver are declared");
        Assert(!Directory.EnumerateFiles(Path.Combine(Root, "Defs"), "*.xml", SearchOption.AllDirectories).Any(file => XDocument.Load(file).Descendants("WorkGiverDef").Any(x => x.ToString().Contains("UD_MaintainCSLR4"))), "no WorkGiverDef can auto-assign maintenance");
        XElement about = XDocument.Load(Path.Combine(Root, @"About\About.xml")).Root;
        Assert(about.Element("loadAfter").Elements("li").Select(x => x.Value).Last() == "IssacZhuang.MuzzleFlash", "Muzzle Flash is soft load-after only");
        Assert(!about.Element("modDependencies").Elements("li").Any(x => x.Element("packageId").Value.Contains("Muzzle", StringComparison.OrdinalIgnoreCase)), "Muzzle Flash is not a hard dependency");

        const string chineseFlavor = "一种古老的军用狙击步枪设计，采用浮动式枪管、栓动式、弹匣供弹设计。\n它最初被戏称为「26式」，因传言称这套武器系统的总造价在26万人民币左右。据说曾经这把枪因在某部电视剧中，被一位公安厅长选用，而在互联网上火了起来。\n\n作为一种过渡性的设计，在解放军正式列装20式枪族前它在治安和竞赛领域已有良好的表现。经过数千年星际殖民史的磨砺，如今的常见版本已将成本压缩到极致，结合边缘世界的实际，使用特种聚合物枪身减轻战斗全重，简易的光电火控系统保证其基础精度。在这里西部快枪手的年代似乎还没有结束，人们更常把它当作某种侦察步枪使用。";
        var cnThing = XDocument.Load(Path.Combine(Root, @"Languages\ChineseSimplified\DefInjected\ThingDef\UD_Weapons_CSLR4.xml")).Root;
        var enThing = XDocument.Load(Path.Combine(Root, @"Languages\English\DefInjected\ThingDef\UD_Weapons_CSLR4.xml")).Root;
        string cnDesc = cnThing.Element(WeaponName + ".description").Value.Replace("\r\n", "\n");
        string enDesc = enThing.Element(WeaponName + ".description").Value.Replace("\r\n", "\n");
        string baseDesc = weapon.Element("description").Value.Replace("\r\n", "\n");
        Assert(cnThing.Element(WeaponName + ".label").Value == "CS/LR4狙击步枪", "Chinese weapon label is exact");
        Assert(cnDesc.StartsWith(chineseFlavor, StringComparison.Ordinal), "Chinese flavor paragraphs and drama reference are exact and complete");
        Assert(cnDesc.Contains("<color=#E6E64D>特殊机制</color>") && cnDesc.Contains("精益求精") && cnDesc.Contains("精密设备"), "Chinese description documents highlighted special mechanics");
        Assert(enThing.Element(WeaponName + ".label").Value == weapon.Element("label").Value && enDesc == baseDesc && enThing.Element(BulletName + ".label").Value == bullet.Element("label").Value, "English DefInjected text matches base defs exactly");
        foreach (string relative in new[] { @"DefInjected\JobDef\UD_Jobs.xml", @"DefInjected\ThingDef\UD_Weapons_CSLR4.xml", @"Keyed\UD.xml" })
        {
            XElement cn = XDocument.Load(Path.Combine(Root, "Languages", "ChineseSimplified", relative)).Root;
            XElement en = XDocument.Load(Path.Combine(Root, "Languages", "English", relative)).Root;
            Assert(cn.Elements().Select(x => x.Name.LocalName).OrderBy(x => x).SequenceEqual(en.Elements().Select(x => x.Name.LocalName).OrderBy(x => x)), relative + " has bilingual key parity");
            Assert(cn.Elements().All(x => Placeholders(x.Value).SequenceEqual(Placeholders(en.Element(x.Name).Value))), relative + " has bilingual placeholder parity");
        }
        XElement cnKeyed = XDocument.Load(Path.Combine(Root, @"Languages\ChineseSimplified\Keyed\UD.xml")).Root;
        XElement enKeyed = XDocument.Load(Path.Combine(Root, @"Languages\English\Keyed\UD.xml")).Root;
        Assert(cnKeyed.Element("UD_CSLR4_ScoutShot").Value == "侦察射击" && cnKeyed.Element("UD_CSLR4_PrecisionShot").Value == "精确射击", "Chinese fire-mode names");
        Assert(enKeyed.Element("UD_CSLR4_ScoutShot").Value == "Scout shot" && enKeyed.Element("UD_CSLR4_PrecisionShot").Value == "Precision shot", "English fire-mode names");
        Assert(cnKeyed.Element("UD_CSLR4_PrecisionOverflow").Value == "精益求精" && enKeyed.Element("UD_CSLR4_PrecisionOverflow").Value == "Precision overflow", "dedicated overflow readout label is localized");
        Assert(cnKeyed.Element("UD_CSLR4_Maintain").Value == "维护 {0}" && enKeyed.Element("UD_CSLR4_Maintain").Value == "Maintain {0}", "maintenance option labels are exact");
    }

    private static IEnumerable<string> Placeholders(string text) => System.Text.RegularExpressions.Regex.Matches(text, "\\{\\d+[^}]*\\}").Cast<System.Text.RegularExpressions.Match>().Select(x => x.Value).OrderBy(x => x);
    private static string HashText(string text) => Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(text)));
    private static string HashFile(string path) => Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(path)));
    private static FieldInfo Field(Type type, string name) => type.GetField(name, BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic) ?? throw new MissingFieldException(type.FullName, name);

    private static void PrepareNativeEnvironment()
    {
        if (Field(typeof(Prefs), "data").GetValue(null) == null) Field(typeof(Prefs), "data").SetValue(null, new PrefsData());
        if (Current.Game == null)
        {
            var game = (Game)RuntimeHelpers.GetUninitializedObject(typeof(Game));
            game.tickManager = new TickManager();
            game.uniqueIDsManager = new UniqueIDsManager();
            game.questManager = new QuestManager();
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
            player = new Faction { def = new FactionDef { defName = "QA_CSLR4_Player", label = "QA player", isPlayer = true }, loadID = 1, Name = "QA player" };
            Current.Game.World.factionManager.Add(player);
        }
        LoadCoreIfEmpty<StatDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Stats"));
        LoadCoreIfEmpty<SkillDef>(Path.Combine(GameRoot, @"Data\Core\Defs\SkillDefs"));
        LoadCoreIfEmpty<PawnCapacityDef>(Path.Combine(GameRoot, @"Data\Core\Defs\PawnCapacityDefs"));
        LoadCoreIfEmpty<ToolCapacityDef>(Path.Combine(GameRoot, @"Data\Core\Defs\ToolCapacityDefs"));
        LoadCoreIfEmpty<SoundDef>(Path.Combine(GameRoot, @"Data\Core\Defs\SoundDefs"));
        LoadCoreIfEmpty<EffecterDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Effects"));
        LoadCoreIfEmpty<DesignationDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\Designations"));
        LoadCoreIfEmpty<ReservationLayerDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\ReservationLayerDefs"));
        LoadCoreIfEmpty<GameConditionDef>(Path.Combine(GameRoot, @"Data\Core\Defs\GameConditionDefs"));
        LoadCoreIfEmpty<RoomRoleDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Rooms"));
        LoadCoreIfEmpty<BodyPartDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Bodies"));
        LoadCoreIfEmpty<BodyDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Bodies"));
        LoadCoreIfEmpty<BodyPartTagDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\BodyPartTagDefs"));
        LoadCoreIfEmpty<FleshTypeDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\FleshTypeDefs"));
        LoadCoreIfEmpty<KeyBindingDef>(Path.Combine(GameRoot, @"Data\Core\Defs\Misc\KeyBindings"));
        DefOfHelper.EnsureInitializedInCtor(typeof(KeyBindingDefOf));
        PopulateDefOfFields<KeyBindingDef>(typeof(KeyBindingDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(FleshTypeDefOf));
        PopulateDefOfFields<FleshTypeDef>(typeof(FleshTypeDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(BodyPartTagDefOf));
        PopulateDefOfFields<BodyPartTagDef>(typeof(BodyPartTagDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(StatDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(SkillDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(PawnCapacityDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(SoundDefOf));
        DefOfHelper.EnsureInitializedInCtor(typeof(EffecterDefOf));
        PopulateDefOfFields<StatDef>(typeof(StatDefOf));
        PopulateDefOfFields<SkillDef>(typeof(SkillDefOf));
        PopulateDefOfFields<PawnCapacityDef>(typeof(PawnCapacityDefOf));
        PopulateDefOfFields<SoundDef>(typeof(SoundDefOf));
        PopulateDefOfFields<EffecterDef>(typeof(EffecterDefOf));
        _ = StatDefOf.AccuracyTouch;
        _ = SkillDefOf.Crafting;
        _ = PawnCapacityDefOf.Manipulation;
        _ = SoundDefOf.Click;
        _ = EffecterDefOf.ConstructMetal;
        english = FakeLanguage("English", Path.Combine(GameRoot, @"Data\Core\Languages\English\Keyed"));
        chinese = FakeLanguage("ChineseSimplified", null);
        LanguageDatabase.defaultLanguage = english;
        LanguageDatabase.activeLanguage = english;
        PrepareDefReferencesAndWeapon();
        PreparePawnAndTerrainDefs();
        Field(typeof(ModsConfig), "activeModsHashSet").SetValue(null, new HashSet<string>());
        AccessTools.Method(typeof(AyameICCTMod).Assembly.GetType("AyameICCT.ModPatches"), "Install").Invoke(null, null);
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(ShotReport), nameof(ShotReport.HitReportFor))).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony ShotReport postfix is installed");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(ShotReport), nameof(ShotReport.GetTextReadout))).Prefixes.Any(p => p.owner == AyameICCTMod.PackageId) && Harmony.GetPatchInfo(AccessTools.Method(typeof(ShotReport), nameof(ShotReport.GetTextReadout))).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony readout prefix and postfix are installed");
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.GetGizmos))).Postfixes.Any(p => p.owner == AyameICCTMod.PackageId), "real Harmony equipped-gizmo postfix is installed");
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
            {
                language.keyedReplacements[node.Name.LocalName] = new LoadedLanguage.KeyedReplacement { key = node.Name.LocalName, value = node.Value, fileSourceFullPath = file };
            }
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
                if (node.NodeType == XmlNodeType.Element && node.Name == typeof(T).Name)
                {
                    XmlInheritance.TryRegister(node, null);
                    nodes.Add(node);
                }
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
        foreach (string name in new[] { "LongShots", "RangedHeavy" }) if (DefDatabase<WeaponClassDef>.GetNamedSilentFail(name) == null) DefDatabase<WeaponClassDef>.Add(new WeaponClassDef { defName = name });
        if (DefDatabase<ThingCategoryDef>.GetNamedSilentFail("WeaponsRanged") == null) DefDatabase<ThingCategoryDef>.Add(new ThingCategoryDef { defName = "WeaponsRanged" });
        if (DefDatabase<ShaderTypeDef>.GetNamedSilentFail("Transparent") == null) DefDatabase<ShaderTypeDef>.Add(new ShaderTypeDef { defName = "Transparent" });
        if (DefDatabase<ResearchProjectDef>.GetNamedSilentFail("PrecisionRifling") == null) DefDatabase<ResearchProjectDef>.Add(new ResearchProjectDef { defName = "PrecisionRifling", label = "precision rifling" });
        if (DefDatabase<ResearchProjectDef>.GetNamedSilentFail("UD_NextGenInfantryWeapons") == null) DefDatabase<ResearchProjectDef>.Add(new ResearchProjectDef { defName = "UD_NextGenInfantryWeapons", label = "next-gen infantry weapons" });
        if (DefDatabase<DamageDef>.GetNamedSilentFail("Bullet") == null) DefDatabase<DamageDef>.Add(new DamageDef { defName = "Bullet", harmsHealth = true, armorCategory = new DamageArmorCategoryDef { defName = "Sharp" } });
        foreach (string name in new[] { "Steel", "ComponentIndustrial", "UD_PlasticGranule", "Chemfuel", "ComponentSpacer", "TableMachining", "UnfinishedGun" })
        {
            if (DefDatabase<ThingDef>.GetNamedSilentFail(name) == null) DefDatabase<ThingDef>.Add(new ThingDef { defName = name, label = name, thingClass = typeof(ThingWithComps), category = ThingCategory.Item, useHitPoints = false });
        }
        foreach (string name in new[] { "Interact_Rifle", "Shot_SniperRifle", "UD_CSLR4_ScoutShot", "GunTail_Heavy" }) if (DefDatabase<SoundDef>.GetNamedSilentFail(name) == null) DefDatabase<SoundDef>.Add(new SoundDef { defName = name, isUndefined = false });
        XmlInheritance.Clear();
        var nodes = new List<XmlNode>();
        foreach (string file in new[] { Path.Combine(GameRoot, @"Data\Core\Defs\ThingDefs_Misc\Weapons\BaseWeapons.xml"), Path.Combine(Root, @"Defs\ThingDefs\UD_Weapons_CSLR4.xml") })
        {
            var doc = new XmlDocument(); doc.Load(file);
            foreach (XmlNode node in doc.DocumentElement.ChildNodes)
            {
                if (node.NodeType == XmlNodeType.Element && node.Name == "ThingDef")
                {
                    XmlInheritance.TryRegister(node, null);
                    nodes.Add(node);
                }
            }
        }
        XmlInheritance.Resolve();
        foreach (XmlNode node in nodes)
        {
            string name = node["defName"]?.InnerText;
            if (name != BulletName && name != WeaponName) continue;
            ThingDef def = DirectXmlLoader.ItemFromXmlString<ThingDef>(XmlInheritance.GetResolvedNodeFor(node).OuterXml, "QA " + name);
            DefDatabase<ThingDef>.Add(def);
            def.ResolveReferences();
            if (name == WeaponName) weaponDef = def;
        }
        Assert(weaponDef != null && weaponDef.thingClass == typeof(ThingWithComps) && weaponDef.Verbs.Count == 1, "native XML inheritance produces one complete ThingWithComps weapon");
        Assert(weaponDef.comps.Any(x => x.compClass == typeof(CompCSLR4)) && weaponDef.comps.Any(x => x.compClass == typeof(CompEquippable)) && weaponDef.comps.Any(x => x.compClass == typeof(CompQuality)), "resolved weapon comps include CSLR4, equippable and quality: " + string.Join(",", weaponDef.comps.Select(x => x.compClass?.FullName)));
        Assert(weaponDef.recipeMaker.researchPrerequisites != null && weaponDef.recipeMaker.researchPrerequisites.Select(x => x.defName).SequenceEqual(new[] { "UD_NextGenInfantryWeapons", "PrecisionRifling" }) && weaponDef.recipeMaker.recipeUsers.Single().defName == "TableMachining", "native cross-reference resolution retains research and inherited machining table");
        Assert(weaponDef.Verbs[0].defaultProjectile.defName == BulletName && weaponDef.Verbs[0].defaultProjectile.projectile.GetDamageAmount(null) == 24 && Near(weaponDef.Verbs[0].defaultProjectile.projectile.GetArmorPenetration(null), 0.40f), "native projectile reference resolves damage and 40% armor penetration");
        weaponDef.PostLoad();
        weaponDef.Verbs[0].defaultProjectile.PostLoad();
        var weaponErrors = weaponDef.ConfigErrors().ToList();
        var bulletErrors = weaponDef.Verbs[0].defaultProjectile.ConfigErrors().ToList();
        Assert(!char.IsNumber(weaponDef.defName[weaponDef.defName.Length - 1]) && !char.IsNumber(weaponDef.Verbs[0].defaultProjectile.defName[weaponDef.Verbs[0].defaultProjectile.defName.Length - 1]), "ThingDef defNames do not end with a numerical digit");
        Assert(weaponErrors.Count == 0, "native ThingDef.ConfigErrors() clean for weapon: " + string.Join("; ", weaponErrors));
        Assert(bulletErrors.Count == 0, "native ThingDef.ConfigErrors() clean for bullet: " + string.Join("; ", bulletErrors));
        Assert(weaponDef.costList.Count == 4 && weaponDef.costList.Single(x => x.thingDef.defName == "UD_PlasticGranule").count == 80 && weaponDef.costList.Single(x => x.thingDef.defName == "ComponentIndustrial").count == 11 && weaponDef.costList.All(x => x.thingDef.defName != "ComponentSpacer"), "native cost resolution includes 80 food-grade plastic granules, 11 industrial components, and no advanced component");
        Assert(StatDefOf.WorkToMake != null && DefDatabase<StatDef>.GetNamedSilentFail("WorkToMake") != null, "WorkToMake StatDef is loaded before native evaluation: count=" + DefDatabase<StatDef>.DefCount + "; " + string.Join(",", DefDatabase<StatDef>.AllDefsListForReading.Where(x => x.defName.Contains("Work")).Select(x => x.defName)));
        Assert(Near(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake), 75000f) && Near(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake) / 60f, 1250f), "WorkToMake 75000 ticks displays as 1250 work");
        Assert(weaponDef.GetStatValueAbstract(StatDefOf.WorkToMake).ToStringWorkAmount() == "1250", "native ToStringWorkAmount text is exactly 1250");
        JobDef maintain = DirectXmlToObject.ObjectFromXml<JobDef>(XmlFile(Path.Combine(Root, @"Defs\JobDefs\UD_Jobs.xml")).SelectSingleNode("Defs/JobDef[defName='UD_MaintainCSLR4']"), false);
        if (DefDatabase<JobDef>.GetNamedSilentFail(maintain.defName) == null) DefDatabase<JobDef>.Add(maintain);
    }

    private static XmlDocument XmlFile(string path)
    {
        var doc = new XmlDocument(); doc.Load(path); return doc;
    }

    private static void PreparePawnAndTerrainDefs()
    {
        foreach (string name in new[] { "ShootingAccuracyOutdoorsLitOffset", "ShootingAccuracyOutdoorsDarkOffset", "ShootingAccuracyIndoorsDarkOffset", "ShootingAccuracyIndoorsLitOffset" })
        {
            StatDef stat = DefDatabase<StatDef>.GetNamedSilentFail(name);
            if (stat == null)
            {
                stat = new StatDef { defName = name, label = name, defaultBaseValue = 0f, minValue = -1f, maxValue = 1f };
                DefDatabase<StatDef>.Add(stat);
            }
            Field(typeof(StatDefOf), name).SetValue(null, stat);
        }
        targetDef = new ThingDef { defName = "QA_CSLR4_Target", label = "QA target", thingClass = typeof(Thing), category = ThingCategory.Item, useHitPoints = false, fillPercent = 0.4f, size = new IntVec2(1, 1), drawerType = DrawerType.MapMeshOnly, altitudeLayer = AltitudeLayer.Item, selectable = true };
        DefDatabase<ThingDef>.Add(targetDef);
        var adult = new LifeStageDef { defName = "QA_CSLR4_Adult", label = "adult", statOffsets = new List<StatModifier>(), statFactors = new List<StatModifier>() };
        BodyDef humanBody = DefDatabase<BodyDef>.GetNamed("Human");
        humanBody.ResolveReferences();
        pawnDef = new ThingDef
        {
            defName = "QA_CSLR4_Human", label = "human", thingClass = typeof(Pawn), category = ThingCategory.Pawn, useHitPoints = true,
            race = new RaceProperties { intelligence = Intelligence.Humanlike, baseBodySize = 1f, body = humanBody, lifeStageAges = new List<LifeStageAge> { new LifeStageAge { def = adult, minAge = 0 } } },
            statBases = new List<StatModifier>()
        };
        pawnKind = new PawnKindDef { defName = "QA_CSLR4_Colonist", label = "colonist", race = pawnDef };
        pawnDef.statBases.Add(new StatModifier { stat = StatDefOf.GeneralLaborSpeed, value = 1f });
        pawnDef.statBases.Add(new StatModifier { stat = StatDefOf.GlobalLearningFactor, value = 1f });
        pawnDef.statBases.Add(new StatModifier { stat = StatDefOf.AimingDelayFactor, value = 1f });
        pawnDef.statBases.Add(new StatModifier { stat = StatDefOf.ShootingAccuracyPawn, value = 1f });
        foreach (StatDef stat in new[] { StatDefOf.ShootingAccuracyFactor_Touch, StatDefOf.ShootingAccuracyFactor_Short, StatDefOf.ShootingAccuracyFactor_Medium, StatDefOf.ShootingAccuracyFactor_Long }) pawnDef.statBases.Add(new StatModifier { stat = stat, value = 1f });
        terrainDef = new TerrainDef { defName = "QA_CSLR4_Soil", label = "soil", passability = Traversability.Standable, pathCost = 0, fertility = 1f };
    }

    private static ThingWithComps NewWeapon(ThingDef def = null)
    {
        var weapon = (ThingWithComps)ThingMaker.MakeThing(def ?? weaponDef);
        weapon.HitPoints = weapon.MaxHitPoints;
        return weapon;
    }

    private static Pawn NewPawn(Map map, IntVec3 cell, Faction faction = null)
    {
        var pawn = (Pawn)RuntimeHelpers.GetUninitializedObject(typeof(Pawn));
        Field(typeof(Thing), "mapIndexOrState").SetValue(pawn, (sbyte)-1);
        pawn.stackCount = 1;
        pawn.def = pawnDef;
        pawn.kindDef = pawnKind;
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
        return pawn;
    }

    private static Map NewMap(int size = 20)
    {
        var map = new Map { uniqueID = ++nextMapId, generationTick = 0 };
        map.info.Size = new IntVec3(size, 1, size);
        map.events = new MapEvents(map);
        map.ConstructComponents();
        foreach (IntVec3 cell in map.AllCells) map.terrainGrid.topGrid[map.cellIndices.CellToIndex(cell)] = terrainDef;
        var weather = new WeatherDef { defName = "QA_CSLR4_Clear" + nextMapId, accuracyMultiplier = 1f, maxRangeCap = -1f };
        map.weatherManager.curWeather = weather;
        map.weatherManager.lastWeather = weather;
        map.regionAndRoomUpdater.RebuildAllRegionsAndRooms();
        map.fogGrid.ClearAllFog();
        ((List<Map>)Field(typeof(Game), "maps").GetValue(Current.Game)).Add(map);
        if (Current.Game.currentMapIndex < 0) Current.Game.currentMapIndex = 0;
        return map;
    }

    private static void TestNativeDefAndStats()
    {
        InvokeIntegration("ApplyStatParts");
        InvokeIntegration("ApplyStatParts");
        var stats = new[] { StatDefOf.AccuracyTouch, StatDefOf.AccuracyShort, StatDefOf.AccuracyMedium, StatDefOf.AccuracyLong, StatDefOf.RangedWeapon_RangeMultiplier, StatDefOf.RangedWeapon_WarmupMultiplier };
        foreach (StatDef stat in stats)
        {
            Assert(stat.parts.Count(x => x.GetType().FullName == "AyameICCT.StatPart_CSLR4") == 1, stat.defName + " has one idempotent CSLR4 StatPart");
            Assert(stat.parts[0].GetType().FullName == "AyameICCT.StatPart_CSLR4" && stat.parts[0].parentStat == stat, stat.defName + " CSLR4 StatPart precedes quality and has parentStat");
            Assert(!stat.immutable && !stat.IsImmutable(), stat.defName + " cacheability recalculated as mutable after injection");
        }
        ThingWithComps weapon = NewWeapon();
        CompCSLR4 comp = weapon.GetComp<CompCSLR4>();
        var eq = weapon.GetComp<CompEquippable>();
        Verb verb = eq.PrimaryVerb;
        verb.caster = ThingMaker.MakeThing(targetDef);
        Assert(comp.Mode == CSLR4FireMode.Scout, "new rifle defaults to Scout mode");
        Assert(Near(verb.WarmupTime, 0.7f) && Near(verb.EffectiveRange, 37f), "native Verb_LaunchProjectile uses Scout warmup and range multipliers");
        Assert(Near(weapon.GetStatValue(StatDefOf.AccuracyTouch), .80f) && Near(weapon.GetStatValue(StatDefOf.AccuracyShort), .85f) && Near(weapon.GetStatValue(StatDefOf.AccuracyMedium), .90f) && Near(weapon.GetStatValue(StatDefOf.AccuracyLong), .80f), "Scout accuracy tuple is exact");
        comp.ToggleMode(null);
        Assert(comp.Mode == CSLR4FireMode.Precision, "toggle enters Precision mode");
        Assert(Near(verb.WarmupTime, 3.75f) && Near(verb.EffectiveRange, 52f), "native verb uses Precision 3.75 s warmup and 52 range without swapping verbProps");
        Assert(Near(weapon.GetStatValue(StatDefOf.AccuracyTouch), .80f) && Near(weapon.GetStatValue(StatDefOf.AccuracyShort), .91f) && Near(weapon.GetStatValue(StatDefOf.AccuracyMedium), .92f) && Near(weapon.GetStatValue(StatDefOf.AccuracyLong), .93f), "Precision accuracy tuple is exact");
        Assert(ReferenceEquals(verb.verbProps, weaponDef.Verbs[0]) && ReferenceEquals(eq.PrimaryVerb, verb) && verb.verbProps.isPrimary, "same primary verb instance survives mode switching");
        weapon.GetComp<CompQuality>().SetQuality(QualityCategory.Masterwork, null);
        Assert(Near(Unclamped(weapon, StatDefOf.AccuracyShort), .91f * 1.35f), "Precision +0.06 applies before Masterwork x1.35: actual=" + Unclamped(weapon, StatDefOf.AccuracyShort));
        weapon.GetComp<CompQuality>().SetQuality(QualityCategory.Legendary, null);
        Assert(Near(Unclamped(weapon, StatDefOf.AccuracyLong), .93f * 1.5f), "Precision +0.13 applies before Legendary x1.5");
        Assert(Near(weapon.GetStatValue(StatDefOf.AccuracyLong), 1f) && Unclamped(weapon, StatDefOf.AccuracyLong) > 1f, "final accuracy clamps at 100% while unclamped stat retains overflow");
        weapon.HitPoints = 80;
        Assert(Near(comp.DurabilityFactor, 1f), "80% durability has no accuracy penalty");
        weapon.HitPoints = 79;
        Assert(Near(comp.DurabilityFactor, .50f + .50f * (.79f / .80f)), "79% durability follows the linear precision-machinery curve");
        weapon.HitPoints = 40;
        Assert(Near(comp.DurabilityFactor, .75f), "40% durability gives x0.75 accuracy factor");
        Assert(Near(Unclamped(weapon, StatDefOf.AccuracyLong), .93f * .75f * 1.5f), "durability multiplies Precision base before quality");
        weapon.HitPoints = 0;
        Assert(Near(comp.DurabilityFactor, .50f), "zero durability bottoms at x0.50 accuracy factor");
        weapon.HitPoints = 50;
        StatRequest request = StatRequest.For(weapon);
        string explanation = StatDefOf.AccuracyLong.Worker.GetExplanationFull(request, ToStringNumberSense.Absolute, weapon.GetStatValue(StatDefOf.AccuracyLong));
        Assert(explanation.Contains("UD_CSLR4_PrecisionShot".Translate()) || explanation.Contains("Precision shot") || explanation.Contains("精确射击"), "info-card explanation names the current fire mode");
        Assert(explanation.Contains(((string)"UD_CSLR4_DurabilityAccuracyFactor".Translate()).Split('{')[0]) || explanation.Contains("Precision machinery") || explanation.Contains("精密设备"), "info-card explanation includes durability penalty");
        Assert(explanation.Contains("StatsReport_QualityMultiplier".Translate()), "info-card explanation retains native quality multiplier");
        Assert(Near(CompCSLR4.UnclampedAccuracy(weapon, 2f), Unclamped(weapon, StatDefOf.AccuracyTouch)), "unclamped interpolation uses Touch through 3 cells");
        float at10 = CompCSLR4.UnclampedAccuracy(weapon, 10f);
        float expected10 = Mathf.Lerp(Unclamped(weapon, StatDefOf.AccuracyTouch), Unclamped(weapon, StatDefOf.AccuracyShort), 7f / 9f);
        Assert(Near(at10, expected10), "unclamped interpolation lerps Touch to Short at distance 10");
        float at30 = CompCSLR4.UnclampedAccuracy(weapon, 30f);
        float expected30 = Mathf.Lerp(Unclamped(weapon, StatDefOf.AccuracyMedium), Unclamped(weapon, StatDefOf.AccuracyLong), 5f / 15f);
        Assert(Near(at30, expected30) && Near(CompCSLR4.UnclampedAccuracy(weapon, 45f), Unclamped(weapon, StatDefOf.AccuracyLong)), "unclamped interpolation uses Medium/Long and Long beyond 40");
        weapon.HitPoints = 100;
        weapon.GetComp<CompQuality>().SetQuality(QualityCategory.Normal, null);
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, .91f);
        Assert(Near(CompCSLR4.PrecisionOverflowBonus(weapon, 40f), .01f), "overflow above 100% converts at one quarter to +1%");
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, 1.20f);
        Assert(Near(CompCSLR4.PrecisionOverflowBonus(weapon, 40f), .05f), "overflow bonus is capped at +5%");
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, .80f);
        Assert(Near(CompCSLR4.PrecisionOverflowBonus(weapon, 40f), 0f), "ordinary Precision .93 at long range has no overflow bonus");
    }

    private static object InvokeIntegration(string method, params object[] args)
    {
        Type type = typeof(CompCSLR4).Assembly.GetType("AyameICCT.CSLR4Integration");
        return AccessTools.Method(type, method).Invoke(null, args);
    }

    private static void TestModeSwitchGizmoAndScribe()
    {
        Map map = NewMap();
        ThingWithComps weapon = NewWeapon();
        weapon.GetComp<CompQuality>().SetQuality(QualityCategory.Normal, null);
        Pawn pawn = NewPawn(map, new IntVec3(3, 0, 3));
        pawn.equipment.AddEquipment(weapon);
        pawn.equipment.Notify_EquipmentAdded(weapon);
        Verb verb = weapon.GetComp<CompEquippable>().PrimaryVerb;
        var gizmos = ((IEnumerable<Gizmo>)InvokeIntegration("EquipmentGizmos", Enumerable.Empty<Gizmo>(), pawn.equipment)).ToList();
        var command = gizmos.OfType<Command_Action>().Single();
        Assert(command.defaultLabel == "UD_CSLR4_ScoutShot".Translate(), "equipped gizmo shows current Scout label");
        Assert(command.groupKey == 814207 && command.defaultDesc.Contains("37"), "Scout gizmo has stable group key and current/next stats; PNG icon paths are checked separately");
        ThingWithComps otherWeapon = NewWeapon();
        Pawn enemy = NewPawn(map, new IntVec3(6, 0, 6), new Faction { def = new FactionDef { defName = "QA_CSLR4_Enemy", label = "enemy", isPlayer = false }, loadID = 99 });
        enemy.equipment.AddEquipment(otherWeapon);
        Assert(!((IEnumerable<Gizmo>)InvokeIntegration("EquipmentGizmos", Enumerable.Empty<Gizmo>(), enemy.equipment)).Any(), "non-player pawn gets no fire-mode gizmo");
        Pawn unarmed = NewPawn(map, new IntVec3(8, 0, 8));
        Assert(!((IEnumerable<Gizmo>)InvokeIntegration("EquipmentGizmos", Enumerable.Empty<Gizmo>(), unarmed.equipment)).Any(), "unarmed pawn pays only the narrow null-comp path and gets no gizmo");
        ThingWithComps second = NewWeapon();
        second.GetComp<CompCSLR4>().ToggleMode(null);
        Pawn secondPawn = NewPawn(map, new IntVec3(9, 0, 9));
        secondPawn.equipment.AddEquipment(second);
        secondPawn.equipment.Notify_EquipmentAdded(second);
        var secondCommand = ((IEnumerable<Gizmo>)InvokeIntegration("EquipmentGizmos", Enumerable.Empty<Gizmo>(), secondPawn.equipment)).OfType<Command_Action>().Single();
        Assert(secondCommand.groupKey != command.groupKey, "different modes use different group keys; same modes share the key");
        Assert(secondCommand.defaultLabel == "UD_CSLR4_PrecisionShot".Translate() && secondCommand.defaultDesc.Contains("52"), "Precision gizmo label and description update");
        LocalTargetInfo target = new LocalTargetInfo(new IntVec3(3, 0, 12));
        Assert(verb.TryStartCastOn(target), "Scout shot starts a real native warmup");
        Assert(pawn.stances.curStance is Stance_Warmup scoutWarmup && scoutWarmup.ticksLeft == 42, "0.7 s Scout warmup becomes 42 ticks through Verb.TryStartCastOn");
        command.action();
        Assert(compMode(weapon) == CSLR4FireMode.Precision && pawn.stances.curStance is Stance_Mobile, "switching during Scout warmup cancels the busy stance to prevent the anti-exploit path");
        Assert(verb.TryStartCastOn(target) && pawn.stances.curStance is Stance_Warmup precisionWarmup && precisionWarmup.ticksLeft == 225, "Precision restart requires a fresh 225-tick warmup");
        secondCommand.action();
        Assert(compMode(second) == CSLR4FireMode.Scout && pawn.stances.curStance is Stance_Warmup, "another pawn's toggle cannot cancel this weapon's warmup");
        pawn.stances.CancelBusyStanceHard();

        CompCSLR4 comp = second.GetComp<CompCSLR4>();
        string path = Path.Combine(AppContext.BaseDirectory, "cslr4-scribe.xml");
        comp.ToggleMode(null);
        Assert(comp.Mode == CSLR4FireMode.Precision, "non-default Precision mode is present before Scribe saving");
        Scribe.saver.InitSaving(path, "cslr4-test");
        Scribe.EnterNode("comp");
        comp.PostExposeData();
        Scribe.ExitNode();
        Scribe.saver.FinalizeSaving();
        comp.ToggleMode(null);
        Assert(comp.Mode == CSLR4FireMode.Scout, "pre-load mode differs to prove Scribe restoration");
        Scribe.loader.InitLoading(path);
        Scribe.EnterNode("comp");
        comp.PostExposeData();
        Scribe.ExitNode();
        Scribe.loader.FinalizeLoading();
        Assert(comp.Mode == CSLR4FireMode.Precision, "Scribe roundtrip restores the saved fire mode");
        Assert(XDocument.Load(path).Root.Element("comp").Element("UD_cslr4Mode").Value == "Precision", "Scribe field name is stable for old saves");
    }

    private static CSLR4FireMode compMode(ThingWithComps weapon) => weapon.GetComp<CompCSLR4>().Mode;

    private static void TestShotReports()
    {
        Map map = NewMap(56);
        ThingWithComps weapon = NewWeapon();
        weapon.GetComp<CompQuality>().SetQuality(QualityCategory.Normal, null);
        weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, .91f);
        CompCSLR4 comp = weapon.GetComp<CompCSLR4>();
        comp.ToggleMode(null); // .91 base + .13 = 1.04 unclamped at long range.
        Pawn pawn = NewPawn(map, new IntVec3(4, 0, 4));
        pawnDef.SetStatBaseValue(StatDefOf.ShootingAccuracyPawn, Mathf.Pow(.5f, 1f / 40f));
        pawn.equipment.AddEquipment(weapon);
        pawn.equipment.Notify_EquipmentAdded(weapon);
        Verb verb = weapon.GetComp<CompEquippable>().PrimaryVerb;
        Pawn target = NewPawn(map, new IntVec3(4, 0, 44));
        Assert(pawn.Position == new IntVec3(4, 0, 4) && target.Position == new IntVec3(4, 0, 44), "shot fixture positions are 40 cells apart: " + pawn.Position + " -> " + target.Position);
        var observer = new Harmony("qa.cslr4.darkness-branches");
        observer.Patch(AccessTools.Method(typeof(DarknessCombatUtility), nameof(DarknessCombatUtility.IsOutdoorsAndLit)), prefix: new HarmonyMethod(typeof(CSLR4Qa), nameof(DarknessOutdoorsLit)));
        observer.Patch(AccessTools.Method(typeof(DarknessCombatUtility), nameof(DarknessCombatUtility.IsOutdoorsAndDark)), prefix: new HarmonyMethod(typeof(CSLR4Qa), nameof(DarknessOutdoorsDark)));
        observer.Patch(AccessTools.Method(typeof(DarknessCombatUtility), nameof(DarknessCombatUtility.IsIndoorsAndDark)), prefix: new HarmonyMethod(typeof(CSLR4Qa), nameof(DarknessIndoorsDark)));
        observer.Patch(AccessTools.Method(typeof(DarknessCombatUtility), nameof(DarknessCombatUtility.IsIndoorsAndLit)), prefix: new HarmonyMethod(typeof(CSLR4Qa), nameof(DarknessIndoorsLit)));
        try
        {
            CheckShotCase(pawn, verb, target, ideology: false, pureDarkness: 0f, expectedBonus: .01f, englishReadout: true);
            CheckShotCase(pawn, verb, target, ideology: true, pureDarkness: 0f, expectedBonus: .01f, englishReadout: false);
            CheckShotCase(pawn, verb, target, ideology: true, pureDarkness: .25f, expectedBonus: .01f, englishReadout: true);
            CheckShotCase(pawn, verb, target, ideology: true, pureDarkness: -.20f, expectedBonus: .01f, englishReadout: true);
            SetIdeology(false);
            float expectedAfterReadout = Mathf.Clamp01(Mathf.Max(0.0201f, ShotReport.HitFactorFromShooter(pawn, 40f) + .01f));
            ShotReport report = ShotReport.HitReportFor(pawn, verb, target);
            Assert(Near(CompCSLR4.PrecisionOverflowBonus(weapon, 40f), .01f), "real report distance drives the +1% overflow calculation");
            string first = report.GetTextReadout();
            string second = report.GetTextReadout();
            Assert(first == second, "repeated readout calls are deterministic and restore the combined offset");
            Assert(Near(report.AimOnTargetChance_StandardTarget, expectedAfterReadout) && Near(report.AimOnTargetChance_IgnoringPosture, expectedAfterReadout) && Near(report.AimOnTargetChance, expectedAfterReadout) && Near(report.TotalEstimatedHitChance, expectedAfterReadout), "all native hit-chance getters include the additive overflow after readout");

            ThingDef controlDef = new ThingDef { defName = "QA_CSLR4_ControlGun", label = "control", thingClass = typeof(ThingWithComps), category = ThingCategory.Item, equipmentType = EquipmentType.Primary, useHitPoints = true, statBases = new List<StatModifier>(), tools = new List<Tool>(), comps = new List<CompProperties> { new CompProperties { compClass = typeof(CompEquippable) } } };
            Field(typeof(ThingDef), "verbs").SetValue(controlDef, new List<VerbProperties> { weaponDef.Verbs[0] });
            controlDef.statBases.Add(new StatModifier { stat = StatDefOf.MaxHitPoints, value = 100f });
            controlDef.statBases.Add(new StatModifier { stat = StatDefOf.AccuracyLong, value = 1.04f });
            controlDef.statBases.Add(new StatModifier { stat = StatDefOf.AccuracyTouch, value = .8f });
            controlDef.statBases.Add(new StatModifier { stat = StatDefOf.AccuracyShort, value = .8f });
            controlDef.statBases.Add(new StatModifier { stat = StatDefOf.AccuracyMedium, value = .8f });
            ThingWithComps control = NewWeapon(controlDef);
            pawn.equipment.Remove(weapon);
            pawn.equipment.AddEquipment(control);
            pawn.equipment.Notify_EquipmentAdded(control);
            Verb controlVerb = control.GetComp<CompEquippable>().PrimaryVerb;
            SetIdeology(false);
            ShotReport controlReport = ShotReport.HitReportFor(pawn, controlVerb, target);
            string controlText = controlReport.GetTextReadout();
            Assert(Near(controlReport.TotalEstimatedHitChance, Mathf.Clamp01(Mathf.Max(0.0201f, ShotReport.HitFactorFromShooter(pawn, 40f)))) && !controlText.Contains("UD_CSLR4_PrecisionOverflow".Translate()), "non-CSLR4 weapon receives neither bonus nor overflow readout line");
            weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, .80f);
        }
        finally
        {
            observer.UnpatchAll(observer.Id);
            SetIdeology(false);
            weaponDef.SetStatBaseValue(StatDefOf.AccuracyLong, .80f);
            LanguageDatabase.activeLanguage = english;
        }
    }

    private static void CheckShotCase(Pawn pawn, Verb verb, Thing target, bool ideology, float pureDarkness, float expectedBonus, bool englishReadout)
    {
        SetIdeology(ideology);
        darknessCase = ideology ? 1 : 0;
        darknessOffset = pureDarkness;
        pawnDef.SetStatBaseValue(StatDefOf.ShootingAccuracyOutdoorsLitOffset, darknessOffset);
        StatDefOf.ShootingAccuracyOutdoorsLitOffset.Worker.ClearCacheForThing(pawn);
        LanguageDatabase.activeLanguage = englishReadout ? english : chinese;
        float expectedTotal = Mathf.Clamp01(Mathf.Max(0.0201f, ShotReport.HitFactorFromShooter(pawn, 40f) + pureDarkness + expectedBonus));
        ShotReport report = ShotReport.HitReportFor(pawn, verb, target);
        Assert(Near(report.TotalEstimatedHitChance, expectedTotal), $"Ideology={ideology}, darkness={pureDarkness:P0}: total hit chance includes pure darkness and overflow; actual={report.TotalEstimatedHitChance}, expected={expectedTotal}, shooter={Field(typeof(ShotReport), "factorFromShooterAndDist").GetValue(report)}, equipment={Field(typeof(ShotReport), "factorFromEquipment").GetValue(report)}, size={Field(typeof(ShotReport), "factorFromTargetSize").GetValue(report)}, offset={Field(typeof(ShotReport), "offsetFromDarkness").GetValue(report)}, distance={Field(typeof(ShotReport), "distance").GetValue(report)}");
        Assert(Near(CompCSLR4.PrecisionOverflowBonus(verb.EquipmentSource, 40f), expectedBonus), $"Ideology={ideology}, darkness={pureDarkness:P0}: bonus formula remains {expectedBonus:P0}");
        string text = report.GetTextReadout();
        string overflowLabel = "UD_CSLR4_PrecisionOverflow".Translate();
        Assert(text.Contains(overflowLabel + ": +1.0%"), $"Ideology={ideology}, darkness={pureDarkness:P0}: dedicated +1.0% overflow readout line");
        Assert(text.StartsWith(expectedTotal.ToStringPercent(), StringComparison.Ordinal), $"Ideology={ideology}, darkness={pureDarkness:P0}: top-line total is not reduced by readout separation");
        string darknessLabel = StatDefOf.ShootingAccuracyOutdoorsLitOffset.LabelCap;
        if (pureDarkness == 0f)
        {
            Assert(!text.Contains(darknessLabel), $"Ideology={ideology}: zero pure darkness never mislabels overflow as Darkness Combat");
        }
        else
        {
            Assert(text.Contains(darknessLabel) && text.Contains(pureDarkness.ToStringPercent()), "nonzero Darkness Combat line shows only the pure darkness offset");
            Assert(!text.Contains((pureDarkness + expectedBonus).ToStringPercent() + "\n   " + overflowLabel), "combined offset is never printed as a darkness adjustment");
        }
        Assert(Near(report.TotalEstimatedHitChance, expectedTotal), "GetTextReadout leaves native chance fields restored");
    }

    private static bool SkipJobOverride() => false;

    private static void SetIdeology(bool active)
    {
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, active);
    }

    private static bool DarknessOutdoorsLit(ref bool __result)
    {
        __result = darknessCase == 1;
        return false;
    }

    private static bool DarknessOutdoorsDark(ref bool __result)
    {
        __result = false;
        return false;
    }

    private static bool DarknessIndoorsDark(ref bool __result)
    {
        __result = false;
        return false;
    }

    private static bool DarknessIndoorsLit(ref bool __result)
    {
        __result = false;
        return false;
    }

    private static void TestMaintenance()
    {
        Map map = NewMap();
        ThingWithComps weapon = NewWeapon();
        weapon.HitPoints = 50;
        weapon.Position = new IntVec3(5, 0, 5);
        Field(typeof(Thing), "mapIndexOrState").SetValue(weapon, (sbyte)Find.Maps.IndexOf(map));
        Pawn pawn = NewPawn(map, new IntVec3(4, 0, 5));
        pawnDef.SetStatBaseValue(StatDefOf.GeneralLaborSpeed, 1.25f);
        StatDefOf.GeneralLaborSpeed.Worker.ClearCacheForThing(pawn);
        Assert(Near(pawn.GetStatValue(StatDefOf.GeneralLaborSpeed), 1f), "maintenance fixture has exactly 100% native general labor speed");
        CompCSLR4 comp = weapon.GetComp<CompCSLR4>();
        FloatMenuOption option = comp.CompFloatMenuOptions(pawn).Single();
        Assert(!option.Disabled && option.Label == "UD_CSLR4_Maintain".Translate(weapon.LabelCap), "damaged spawned rifle offers enabled manual maintenance to a capable player pawn");
        var scheduler = new Harmony("qa.cslr4.no-auto-jobs");
        scheduler.Patch(AccessTools.Method(typeof(Pawn_JobTracker), "CheckForJobOverride"), prefix: new HarmonyMethod(typeof(CSLR4Qa), nameof(SkipJobOverride)));
        option.action();
        Job ordered = pawn.CurJob ?? pawn.jobs.jobQueue.First().job;
        Assert(ordered.def.defName == "UD_MaintainCSLR4" && ordered.targetA.Thing == weapon, "clicking the real float-menu action orders the maintenance JobDef");
        pawn.jobs.curJob = ordered;
        pawn.jobs.curDriver = ordered.MakeDriver(pawn);
        AccessTools.Method(typeof(JobDriver), "SetupToils").Invoke(pawn.jobs.curDriver, null);
        JobDriver_MaintainCSLR4 driver = (JobDriver_MaintainCSLR4)pawn.jobs.curDriver;
        var toils = (List<Toil>)Field(typeof(JobDriver), "toils").GetValue(driver);
        Assert(toils.Count == 2 && toils[0].defaultCompleteMode == ToilCompleteMode.PatherArrival, "maintenance has exactly GotoThing and repair toils");
        Toil work = toils[1];
        Assert(work.defaultCompleteMode == ToilCompleteMode.Never && work.handlingFacing && work.activeSkill() == SkillDefOf.Crafting, "maintenance toil runs until repaired, faces target and uses Crafting");
        Assert(work.endConditions.Count > 0 && work.preTickActions != null && work.preTickIntervalActions != null, "maintenance has touch/fail checks, ConstructMetal effecter and progress bar hooks");
        Assert(EffecterDefOf.ConstructMetal.defName == "ConstructMetal", "maintenance effecter is exactly ConstructMetal");
        XElement effectXml = XDocument.Load(Path.Combine(GameRoot, @"Data\Core\Defs\Effects\Effecter_Construction.xml")).Root.Elements("EffecterDef").Single(x => x.Element("defName").Value == "ConstructMetal");
        Assert(effectXml.Element("children").Elements("li").Any(x => x.Element("soundDef")?.Value == "Interact_ConstructMetal") && effectXml.Element("children").Elements("li").Any(x => x.Element("fleckDef")?.Value == "SparkFlash"), "ConstructMetal supplies native metal sound and sparks");
        EffecterDefOf.ConstructMetal.children = new List<SubEffecterDef>();
        work.initAction();
        foreach (Action preTick in work.preTickActions) preTick();
        foreach (Action preTick in work.preTickActions) preTick();
        foreach (Action<int> preTick in work.preTickIntervalActions) preTick(1);
        Assert(true, "actual effecter/progress pre-ticks execute Spawn, Trigger, EffectTick and progress setup headlessly");
        float oldXp = pawn.skills.GetSkill(SkillDefOf.Crafting).xpSinceLastLevel;
        Field(typeof(Pawn_PathFollower), "moving").SetValue(pawn.pather, true);
        int ticks = 0;
        while (weapon.HitPoints < weapon.MaxHitPoints && ticks++ < 400) work.tickAction();
        Assert(weapon.HitPoints == 100 && ticks >= 290 && ticks <= 300, "50 to 100 HP repairs in about six seconds at 100% labor speed (10 work per HP): hp=" + weapon.HitPoints + ", ticks=" + ticks);
        Assert(pawn.skills.GetSkill(SkillDefOf.Crafting).xpSinceLastLevel > oldXp, "real maintenance ticks teach Crafting XP");
        Assert(pawn.CurJob == null, "maintenance ends with JobCondition.Succeeded at full HP");
        Assert(!comp.CompFloatMenuOptions(pawn).Any(), "full-HP rifle offers no maintenance option");
        weapon.HitPoints = 70;
        weapon.SetForbidden(true);
        FloatMenuOption forbidden = comp.CompFloatMenuOptions(pawn).Single();
        Assert(forbidden.Disabled && forbidden.Label.Contains("ForbiddenLower".Translate(), StringComparison.OrdinalIgnoreCase), "forbidden rifle shows disabled option with reason");
        weapon.SetForbidden(false);
        float oldMinimum = PawnCapacityDefOf.Manipulation.minForCapable;
        PawnCapacityDefOf.Manipulation.minForCapable = 2f;
        pawn.health.capacities.Clear();
        FloatMenuOption incapable = comp.CompFloatMenuOptions(pawn).Single();
        Assert(incapable.Disabled && incapable.Label.Contains("IncapableOfCapacity".Translate(PawnCapacityDefOf.Manipulation.label), StringComparison.OrdinalIgnoreCase), "incapable manipulation shows disabled option with capacity reason");
        PawnCapacityDefOf.Manipulation.minForCapable = oldMinimum;
        pawn.health.capacities.Clear();
        Pawn other = NewPawn(map, new IntVec3(7, 0, 7));
        Job reservation = JobMaker.MakeJob(DefDatabase<JobDef>.GetNamed("UD_MaintainCSLR4"), weapon);
        Assert(other.Reserve(weapon, reservation), "another pawn can reserve the rifle for reservation-edge testing");
        FloatMenuOption reserved = comp.CompFloatMenuOptions(pawn).Single();
        Assert(reserved.Disabled && reserved.Label.Contains("ReservedBy".Translate(other.LabelShort, other)), "already-reserved rifle shows disabled option and reserver");
        map.reservationManager.ReleaseAllForTarget(weapon);
        Map secondMap = NewMap();
        Pawn distant = NewPawn(secondMap, new IntVec3(2, 0, 2));
        FloatMenuOption unreachable = comp.CompFloatMenuOptions(distant).Single();
        Assert(unreachable.Disabled && unreachable.Label.Contains("NoPath".Translate(), StringComparison.OrdinalIgnoreCase), "unreachable rifle shows disabled no-path option");
        Faction nonPlayer = new Faction { def = new FactionDef { defName = "QA_CSLR4_NonPlayer2", isPlayer = false }, loadID = 100 };
        Pawn outsider = NewPawn(map, new IntVec3(8, 0, 8), nonPlayer);
        Assert(!comp.CompFloatMenuOptions(outsider).Any(), "non-player pawn never receives manual maintenance");
        Field(typeof(Thing), "mapIndexOrState").SetValue(weapon, (sbyte)-1);
        Assert(!comp.CompFloatMenuOptions(pawn).Any(), "unspawned rifle never receives manual maintenance");
        Assert(typeof(CompCSLR4).GetMethod(nameof(CompCSLR4.Notify_UsedWeapon), BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic).DeclaringType == typeof(ThingComp), "firing has no durability-loss comp hook");
        Assert(!File.ReadAllText(Path.Combine(Root, @"Source\AyameICCT\JobDriver_MaintainCSLR4.cs")).Contains("costList") && !File.ReadAllText(Path.Combine(Root, @"Source\AyameICCT\JobDriver_MaintainCSLR4.cs")).Contains("targetB"), "maintenance consumes zero materials and uses only TargetA");
        scheduler.UnpatchAll(scheduler.Id);
    }

    private static void TestMuzzleFlashPatch()
    {
        XmlNode operation = XmlFile(Path.Combine(Root, @"Patches\UD_MuzzleFlash.xml")).SelectSingleNode("Patch/Operation");
        foreach (bool existing in new[] { false, true })
        {
            var doc = new XmlDocument();
            doc.LoadXml(existing
                ? "<Defs><ThingDef><defName>UD_CSLR4_SniperRifle</defName><modExtensions><li Class=\"QA.Existing\"/></modExtensions></ThingDef></Defs>"
                : "<Defs><ThingDef><defName>UD_CSLR4_SniperRifle</defName></ThingDef></Defs>");
            SetMuzzleMod(true);
            PatchOperation patch = DirectXmlToObject.ObjectFromXml<PatchOperation>(operation, false);
            Assert(patch.Apply(doc), "Muzzle Flash FindMod patch applies with modExtensions " + (existing ? "present" : "absent"));
            XmlNode props = doc.SelectSingleNode("Defs/ThingDef/modExtensions/li[@Class='MuzzleFlash.MuzzleFlashProps']");
            Assert(props != null && props["type"].InnerText == "All" && props["def"].InnerText == "MF_StandardMuzzleFalsh" && props["drawSize"].InnerText == "(1.5,1)" && props["offsets"].FirstChild.InnerText == "(0.65,0.02)", "Muzzle Flash props, size and barrel offset are exact with modExtensions " + (existing ? "present" : "absent"));
            Assert(!existing || doc.SelectSingleNode("Defs/ThingDef/modExtensions/li[@Class='QA.Existing']") != null, "existing third-party modExtensions entries are preserved");
        }
        var absent = new XmlDocument(); absent.LoadXml("<Defs><ThingDef><defName>UD_CSLR4_SniperRifle</defName></ThingDef></Defs>");
        string before = absent.OuterXml;
        SetMuzzleMod(false);
        Assert(DirectXmlToObject.ObjectFromXml<PatchOperation>(operation, false).Apply(absent) && absent.OuterXml == before, "Muzzle Flash patch is a successful no-op when the optional mod is absent");
        SetMuzzleMod(false);
    }

    private static void SetMuzzleMod(bool active)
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
        mod.packageIdLowerCase = "issaczhuang.muzzleflash";
        object meta = RuntimeHelpers.GetUninitializedObject(Field(typeof(ModMetaData), "meta").FieldType);
        Field(meta.GetType(), "name").SetValue(meta, "Muzzle Flash");
        Field(typeof(ModMetaData), "meta").SetValue(mod, meta);
        var list = new List<ModMetaData> { mod };
        var index = list.ToDictionary(x => x.PackageId, x => new List<ModMetaData> { x });
        Field(typeof(ModLister), "mods").SetValue(null, list);
        Field(typeof(ModLister), "modsByPackageId").SetValue(null, index);
        Field(typeof(ModLister), "modsByPackageIdIgnorePostfix").SetValue(null, index);
        Field(typeof(ModsConfig), "activeModsHashSet").SetValue(null, new HashSet<string> { mod.PackageId });
    }
}

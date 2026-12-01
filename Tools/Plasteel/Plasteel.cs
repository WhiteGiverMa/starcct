using System.Collections;
using System.Globalization;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Xml;
using System.Xml.Linq;
using AyameICCT;
using Fortified;
using HarmonyLib;
using Mono.Cecil;
using RimWorld;
using RimWorld.Planet;
using UFRecipes;
using Verse;
using Verse.AI;
using Verse.Sound;

internal static partial class Program
{
    private const string PlasteelRoot = @"G:\dev\starcct";
    private const string WorkshopRoot = @"A:\SteamLibrary\steamapps\workshop\content\294100";
    private const string WasteRecipeName = "AyameICCT_Process_Wastepack_Plasteel";
    private static readonly string[] SynthesisNames = { "AyameICCT_Make_Plasteel", "AyameICCT_Make_Plasteel_Bulk", WasteRecipeName };
    private static readonly List<Thing> Dissolved = new();
    private static readonly List<(Map? map, IntVec3 cell, int count)> DissolutionNotifications = new();
    private static int dissolutionFlecks;
    private static int dissolutionSounds;
    private static int dissolutionCompCalls;
    private static int infestationChanceRolls;
    private static bool forceInfestationRoll;
    private static ThingDef plasteelDef = null!;
    private static ThingDef wastepackDef = null!;
    private static ThingDef slagDef = null!;
    private static ThingDef steelDef = null!;
    private static ThingDef chemfuelDef = null!;
    private static ThingDef granuleDef = null!;
    private static TerrainDef pollutableSoil = null!;
    private static TerrainDef sealedFloor = null!;
    private static ResearchProjectDef synthesisResearch = null!;
    private static ushort plasteelHash = 40000;
    private static readonly List<string> PlasteelErrors = new();

    private sealed class DissolutionObserver : StorytellerComp
    {
        public override void Notify_DissolutionEvent(Thing thing)
        {
            Dissolved.Add(thing);
            DissolutionNotifications.Add((thing.MapHeld, thing.Position, thing.stackCount));
            if (thing.def != ThingDefOf.Wastepack || !thing.Spawned || thing.MapHeld == null || !thing.Position.InBounds(thing.MapHeld))
                throw new InvalidOperationException("Invalid native dissolution storyteller target");
        }
    }

    private static void TestPlasteel()
    {
        var errors = new Harmony("qa.plasteel.xml-errors");
        errors.Patch(AccessTools.Method(typeof(Log), nameof(Log.Error), new[] { typeof(string) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(CapturePlasteelError)));
        TestPlasteelResearch();
        TestPlasteelProtectedContent();
        TestPlasteelPatch();
        PreparePlasteelDefs();
        TestPlasteelLoading();
        List<RecipeDef> recipes = LoadPlasteelRecipes(true, true);
        TestPlasteelRecipeContracts(recipes);
        TestPlasteelInheritance(recipes);
        TestPlasteelProductsAndCounter(recipes);
        Check(PlasteelErrors.Count == 0, "plasteel: game research/recipe XML loaders, optional references, patch and native counters report no game errors: " + string.Join("; ", PlasteelErrors));
        errors.UnpatchAll(errors.Id);
        PrepareDissolutionRuntime();
        TestPlasteelDissolution(recipes);
        TestPlasteelVanillaToil(recipes);
        TestPlasteelAutomaticTables(recipes);
        TestPlasteelWorldAndStoryteller(recipes[2]);
        TestPlasteelLocalization();
        TestPlasteelLegacySaves();
    }

    private static void CapturePlasteelError(string text) => PlasteelErrors.Add(text);

    private static void TestPlasteelProtectedContent()
    {
        string plastic = File.ReadAllText(Path.Combine(PlasteelRoot, @"Defs\RecipeDefs\AyameICCT_Recipes_Plastic.xml")).Replace("\r\n", "\n", StringComparison.Ordinal);
        string Hash(string value) => Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(value)));
        Check(Hash(plastic) == "2E385CC719B165FD82EDEF80F1B020275BB8D62176E892DF7D57A471EBFD5573"
            && XDocument.Parse(plastic).Root!.Elements("RecipeDef").Count() == 14,
            "plasteel: original fourteen plastic recipes remain byte-identical after newline normalization");
        string readme = File.ReadAllText(Path.Combine(PlasteelRoot, "README.md"));
        string prefix = readme[..readme.IndexOf("# \"The Slop Line\"", StringComparison.Ordinal)].Replace("\r\n", "\n", StringComparison.Ordinal);
        Check(Hash(prefix) == "A7E812188C7C30B223FE64480D0375DD7C509B5D8215D502943E4A2C164170B3", "plasteel: protected README prefix remains exactly unchanged");
    }

    private static XmlDocument XmlFile(string relative)
    {
        var document = new XmlDocument();
        document.Load(Path.Combine(PlasteelRoot, relative));
        return document;
    }

    private static void TestPlasteelResearch()
    {
        XElement xml = XDocument.Load(Path.Combine(PlasteelRoot, @"Defs\ResearchProjectDefs\AyameICCT_ResearchProjects.xml")).Root!.Elements().Single();
        Check(xml.Name == "ResearchProjectDef" && xml.Element("defName")!.Value == "AyameICCT_PlasteelSynthesis", "plasteel: independent research def requires fresh research");
        Check(xml.Element("baseCost")!.Value == "2000" && xml.Element("techLevel")!.Value == "Spacer", "plasteel: research costs 2000 and is Spacer tech");
        Check(xml.Element("prerequisites")!.Elements().Select(x => x.Value).SequenceEqual(new[] { "BiofuelRefining", "Machining" }), "plasteel: research has exactly biofuel refining and machining prerequisites");
        var packs = new[] { "Core", "Royalty", "Ideology", "Biotech", "Anomaly", "Odyssey" };
        var projects = packs.SelectMany(pack => Directory.EnumerateFiles(Path.Combine(GameRoot, "Data", pack, "Defs"), "*.xml", SearchOption.AllDirectories)
            .SelectMany(file => XDocument.Load(file).Root!.Elements("ResearchProjectDef").Select(node => (pack, node))))
            .Where(x => x.node.Element("defName") != null && (x.node.Element("tab")?.Value ?? "Main") == "Main").ToList();
        Check(projects.Count == 124, "plasteel: scanned all 124 Main-page Core + five DLC research nodes");
        float x = float.Parse(xml.Element("researchViewX")!.Value, CultureInfo.InvariantCulture);
        float y = float.Parse(xml.Element("researchViewY")!.Value, CultureInfo.InvariantCulture);
        foreach (var project in projects)
        {
            float px = float.Parse(project.node.Element("researchViewX")?.Value ?? "0", CultureInfo.InvariantCulture);
            float py = float.Parse(project.node.Element("researchViewY")?.Value ?? "0", CultureInfo.InvariantCulture);
            // Native research cards are 140x50 in a 190x100 layout grid.
            Check(Math.Abs(x - px) >= 140f / 190f || Math.Abs(y - py) >= 50f / 100f,
                "plasteel: research rectangle avoids " + project.pack + "/" + project.node.Element("defName")!.Value);
        }
        Console.WriteLine($"RESEARCH SCAN: {projects.Count} Main nodes; synthesis at ({x}, {y}).");
        foreach (string prerequisite in new[] { "BiofuelRefining", "Machining" })
            if (DefDatabase<ResearchProjectDef>.GetNamedSilentFail(prerequisite) == null)
                DefDatabase<ResearchProjectDef>.Add(new ResearchProjectDef { defName = prerequisite });
        synthesisResearch = DirectXmlLoader.ItemFromXmlString<ResearchProjectDef>(xml.ToString(), "QA synthesis research");
        DefDatabase<ResearchProjectDef>.Add(synthesisResearch);
        Check(synthesisResearch.baseCost == 2000f && synthesisResearch.techLevel == TechLevel.Spacer && synthesisResearch.prerequisites.Count == 2,
            "plasteel: actual game XML deserializer resolves research values and cross-references");
    }

    private static ModMetaData QaMod(string id, string name)
    {
        var mod = (ModMetaData)RuntimeHelpers.GetUninitializedObject(typeof(ModMetaData));
        mod.packageIdLowerCase = id.ToLowerInvariant();
        object meta = RuntimeHelpers.GetUninitializedObject(Field(typeof(ModMetaData), "meta").FieldType);
        Field(meta.GetType(), "name").SetValue(meta, name);
        Field(typeof(ModMetaData), "meta").SetValue(mod, meta);
        return mod;
    }

    private static void SetPlasteelMods(params ModMetaData[] mods)
    {
        var index = mods.ToDictionary(m => m.PackageId, m => new List<ModMetaData> { m });
        Field(typeof(ModLister), "mods").SetValue(null, mods.ToList());
        Field(typeof(ModLister), "modsByPackageId").SetValue(null, index);
        Field(typeof(ModLister), "modsByPackageIdIgnorePostfix").SetValue(null, index);
        Field(typeof(ModsConfig), "activeModsHashSet").SetValue(null, mods.Select(m => m.PackageId).ToHashSet());
    }

    private static void TestPlasteelPatch()
    {
        XElement about = XDocument.Load(Path.Combine(PlasteelRoot, @"About\About.xml")).Root!;
        Check(about.Element("loadAfter")!.Elements().Select(n => n.Value).SequenceEqual(new[] { "brrainz.harmony", "godlyannihilator.CraftablePlasteel", "torann.CraftablePlasteel", "Ancot.MiliraRace" }),
            "plasteel: Harmony, both Craftable package ids and Milira load before ICCT");
        Check(about.Element("modDependencies")!.Elements().Select(n => n.Element("packageId")!.Value).SequenceEqual(new[] { "brrainz.harmony" }),
            "plasteel: optional compatibility adds no hard mod dependency");
        string source = Path.Combine(WorkshopRoot, @"3227657835\Defs");
        var original = new XmlDocument();
        original.LoadXml("<Defs/> ");
        foreach (string file in Directory.EnumerateFiles(source, "*.xml"))
        {
            var doc = new XmlDocument(); doc.Load(file);
            foreach (XmlNode node in doc.DocumentElement!.ChildNodes)
                if (node.NodeType == XmlNodeType.Element) original.DocumentElement!.AppendChild(original.ImportNode(node, true));
        }
        Check(original.SelectNodes("Defs/ResearchProjectDef")!.Count == 1 && original.SelectNodes("Defs/RecipeDef")!.Count == 5,
            "plasteel: real installed Craftable Plasteel sample contains one research and five recipes");
        XmlNode operation = XmlFile(@"Patches\AyameICCT_CraftablePlasteel.xml").SelectSingleNode("Patch/Operation")!;
        foreach (var active in new[] { ("godlyannihilator.craftableplasteel", "Craftable Plasteel 1.6"), ("torann.craftableplasteel", "Craftable Plasteel") })
        {
            SetPlasteelMods(QaMod(active.Item1, active.Item2));
            var doc = (XmlDocument)original.CloneNode(true);
            var sentinel = doc.CreateElement("RecipeDef"); sentinel.InnerXml = "<defName>QA_UnrelatedRecipe</defName>"; doc.DocumentElement!.AppendChild(sentinel);
            PatchOperation patch = DirectXmlToObject.ObjectFromXml<PatchOperation>(operation, false);
            Check(patch.Apply(doc), "plasteel: native FindMod/Remove succeeds with " + active.Item1);
            Check(doc.SelectNodes("Defs/ResearchProjectDef")!.Count == 0 && doc.SelectNodes("Defs/RecipeDef")!.Count == 1
                && doc.SelectSingleNode("Defs/RecipeDef/defName")!.InnerText == "QA_UnrelatedRecipe", "plasteel: replaces exactly original 1+5 defs and preserves unrelated recipe for " + active.Item1);
        }
        SetPlasteelMods();
        var absent = new XmlDocument(); absent.LoadXml("<Defs><RecipeDef><defName>QA_UnrelatedRecipe</defName></RecipeDef></Defs>");
        string before = absent.OuterXml;
        Check(DirectXmlToObject.ObjectFromXml<PatchOperation>(operation, false).Apply(absent) && absent.OuterXml == before,
            "plasteel: native FindMod is a successful no-op without Craftable Plasteel");
    }

    private static ThingDef ReadPlasteelResource(string name, string file)
    {
        var all = Directory.EnumerateFiles(Path.Combine(GameRoot, "Data", "Core", "Defs"), "*.xml", SearchOption.AllDirectories)
            .Concat(Directory.EnumerateFiles(Path.Combine(GameRoot, "Data", "Biotech", "Defs"), "*.xml", SearchOption.AllDirectories))
            .SelectMany(path => XDocument.Load(path).Root!.Elements("ThingDef")).ToList();
        XElement xml = XDocument.Load(file).Root!.Elements("ThingDef").Single(n => n.Element("defName")?.Value == name);
        var chain = ChangfenThingChain(xml, all);
        string? Text(string field) => chain.Select(n => n.Element(field)?.Value).FirstOrDefault(v => v != null);
        var def = new ThingDef
        {
            defName = name, label = Text("label") ?? name, thingClass = typeof(ThingWithComps), category = ThingCategory.Item,
            useHitPoints = false, stackLimit = int.Parse(Text("stackLimit") ?? "75", CultureInfo.InvariantCulture),
            drawerType = DrawerType.MapMeshOnly, altitudeLayer = AltitudeLayer.Item,
            selectable = true, alwaysHaulable = true, resourceReadoutPriority = ResourceCountPriority.Middle,
            shortHash = ++plasteelHash, thingCategories = new List<ThingCategoryDef> { DefDatabase<ThingCategoryDef>.GetNamedSilentFail("QA_PlasteelResources") ?? Category("QA_PlasteelResources") }
        };
        DefDatabase<ThingDef>.Add(def);
        return def;
    }

    private static void PreparePlasteelDefs()
    {
        Field(typeof(ModLister), "biotechInstalled").SetValue(null, true);
        var pack = (ModContentPack)RuntimeHelpers.GetUninitializedObject(typeof(ModContentPack));
        Field(typeof(ModContentPack), "rootDirInt").SetValue(pack, new DirectoryInfo(PlasteelRoot));
        Field(typeof(ModContentPack), "packageIdInt").SetValue(pack, AyameICCTMod.PackageId);
        Field(typeof(ModContentPack), "packageIdPlayerFacingInt").SetValue(pack, AyameICCTMod.PackageId);
        Field(typeof(ModContentPack), "nameInt").SetValue(pack, "Interstellar Cha Chaan Teng");
        pack.assemblies = new ModAssemblyHandler(pack);
        pack.assetBundles = new ModAssetBundlesHandler(pack);
        pack.assemblies.loadedAssemblies.Add(typeof(AyameICCTMod).Assembly);
        pack.assemblies.loadedAssemblies.Add(typeof(ModExtension_RecipeInheritance).Assembly);
        LoadedModManager.RunningModsListForReading.Add(pack);
        Field(typeof(GenTypes), "allTypesCached").SetValue(null, null);
        string manufactured = Path.Combine(GameRoot, @"Data\Core\Defs\ThingDefs_Items\Items_Resource_Manufactured.xml");
        string resources = Path.Combine(GameRoot, @"Data\Core\Defs\ThingDefs_Items\Items_Resource_Stuff.xml");
        plasteelDef = ReadPlasteelResource("Plasteel", resources);
        steelDef = ReadPlasteelResource("Steel", resources);
        chemfuelDef = ReadPlasteelResource("Chemfuel", manufactured);
        slagDef = ReadPlasteelResource("ChunkSlagSteel", Path.Combine(GameRoot, @"Data\Core\Defs\ThingDefs_Misc\Various_Stone.xml"));
        wastepackDef = ReadPlasteelResource("Wastepack", Path.Combine(GameRoot, @"Data\Biotech\Defs\ThingDefs_Items\Items_Resource_Manufactured.xml"));
        granuleDef = DefDatabase<ThingDef>.GetNamed("AyameICCT_PlasticGranule");
        granuleDef.shortHash = ++plasteelHash;
        ThingDefOf.Plasteel = plasteelDef; ThingDefOf.Steel = steelDef; ThingDefOf.Wastepack = wastepackDef;
        XElement wasteXml = XDocument.Load(Path.Combine(GameRoot, @"Data\Biotech\Defs\ThingDefs_Items\Items_Resource_Manufactured.xml"))
            .Root!.Elements("ThingDef").Single(n => n.Element("defName")?.Value == "Wastepack");
        var props = wasteXml.Element("comps")!.Elements("li").Select(n =>
        {
            var doc = new XmlDocument(); doc.LoadXml(n.ToString());
            return DirectXmlToObject.ObjectFromXml<CompProperties>(doc.DocumentElement, false);
        }).ToList();
        wastepackDef.comps.AddRange(props);
        Check(wastepackDef.stackLimit == 5 && slagDef.stackLimit == 1 && wastepackDef.GetCompProperties<CompProperties_DissolutionEffectPollution>().cellsToPollutePerDissolution == 6,
            "plasteel: native wastepack/slag stack limits and six pollution cells read from real game XML");
        foreach (string name in new[] { "GeneralLaborSpeed", "WorkTableEfficiencyFactor" })
        {
            var stat = new StatDef { defName = name, defaultBaseValue = 1f, minValue = 0f, maxValue = 100f };
            typeof(StatDefOf).GetField(name)!.SetValue(null, stat);
            DefDatabase<StatDef>.Add(stat);
        }
        DefDatabase<EffecterDef>.Add(new EffecterDef { defName = "Smelt" });
        DefDatabase<SoundDef>.Add(new SoundDef { defName = "Recipe_Smelt" });
        foreach (string name in new[] { "ElectricSmelter", "Milira_SunBlastFurnace" })
            DefDatabase<ThingDef>.Add(new ThingDef { defName = name, label = name, shortHash = ++plasteelHash,
                thingClass = name == "ElectricSmelter" ? typeof(Building_WorkTable) : typeof(Milira.Building_SunBlastFurnace), category = ThingCategory.Building,
                building = new BuildingProperties(), hasInteractionCell = true, interactionCellOffset = new IntVec3(0, 0, -1), useHitPoints = false });
    }

    private static List<RecipeDef> LoadPlasteelRecipes(bool biotech, bool milira)
    {
        var mods = new List<ModMetaData>();
        if (biotech) mods.Add(QaMod("ludeon.rimworld.biotech", "Biotech"));
        if (milira) mods.Add(QaMod("ancot.milirarace", "Milira Race"));
        SetPlasteelMods(mods.ToArray());
        ThingDef? sun = DefDatabase<ThingDef>.GetNamedSilentFail("Milira_SunBlastFurnace");
        if (!milira && sun != null) AccessTools.Method(typeof(DefDatabase<ThingDef>), "Remove").Invoke(null, new object[] { sun });
        if (milira && sun == null) DefDatabase<ThingDef>.Add(new ThingDef { defName = "Milira_SunBlastFurnace", label = "sun blast furnace", shortHash = ++plasteelHash,
            thingClass = typeof(Milira.Building_SunBlastFurnace), category = ThingCategory.Building, building = new BuildingProperties(),
            hasInteractionCell = true, interactionCellOffset = new IntVec3(0, 0, -1), useHitPoints = false });
        Field(typeof(ModsConfig), "biotechActive").SetValue(null, biotech);
        XmlInheritance.Clear();
        LoadedModManager.ParseAndProcessXML(XmlFile(@"Defs\RecipeDefs\AyameICCT_Recipes_Plasteel.xml"), new Dictionary<XmlNode, LoadableXmlAsset>());
        var result = ((List<Def>)Field(typeof(LoadedModManager), "patchedDefs").GetValue(null)!).Cast<RecipeDef>().ToList();
        DirectXmlCrossRefLoader.ResolveAllWantedCrossReferences(FailMode.LogErrors);
        DirectXmlCrossRefLoader.Clear();
        foreach (RecipeDef recipe in result) recipe.ResolveReferences();
        XmlInheritance.Clear();
        return result;
    }

    private static void TestPlasteelLoading()
    {
        foreach (bool biotech in new[] { false, true })
        foreach (bool milira in new[] { false, true })
        {
            List<RecipeDef> recipes = LoadPlasteelRecipes(biotech, milira);
            Check(recipes.Select(r => r.defName).SequenceEqual(SynthesisNames.Take(biotech ? 3 : 2)),
                $"plasteel: actual game MayRequire loader has correct recipe set (Biotech={biotech}, Milira={milira})");
            Check(recipes.All(r => r.researchPrerequisite == synthesisResearch && r.recipeUsers.Select(t => t.defName)
                .SequenceEqual(milira ? new[] { "ElectricSmelter", "Milira_SunBlastFurnace" } : new[] { "ElectricSmelter" })),
                $"plasteel: actual cross-reference loader resolves research and soft recipe users (Biotech={biotech}, Milira={milira})");
        }
    }

    private static void TestPlasteelRecipeContracts(List<RecipeDef> recipes)
    {
        var xml = XDocument.Load(Path.Combine(PlasteelRoot, @"Defs\RecipeDefs\AyameICCT_Recipes_Plasteel.xml")).Root!.Elements("RecipeDef").ToArray();
        XElement sun = XDocument.Load(Path.Combine(WorkshopRoot, @"3256974620\1.6\Defs\ThingDefs_Buildings\Buildings_Production.xml")).Root!
            .Elements("ThingDef").Single(n => n.Element("defName")?.Value == "Milira_SunBlastFurnace");
        Check(sun.Element("thingClass")!.Value == "Milira.Building_SunBlastFurnace" && sun.Element("hasInteractionCell")!.Value == "True",
            "plasteel: real installed Milira sunblast furnace identity and interaction cell confirmed");
        for (int i = 0; i < recipes.Count; i++)
        {
            RecipeDef recipe = recipes[i];
            var expected = i == 2 ? new[] { ("Wastepack", 15), ("Steel", 70), ("AyameICCT_PlasticGranule", 70), ("Chemfuel", 60) }
                : new[] { ("Steel", i == 0 ? 60 : 240), ("Chemfuel", i == 0 ? 60 : 240) };
            Check(recipe.workAmount == (i == 1 ? 8000f : 3000f), recipe.defName + " exact work amount");
            Check(recipe.ingredients.Count == expected.Length, recipe.defName + " exact ingredient slot count");
            for (int j = 0; j < expected.Length; j++)
                Check(recipe.ingredients[j].filter.AllowedThingDefs.Select(t => t.defName).SequenceEqual(new[] { expected[j].Item1 })
                    && recipe.ingredients[j].GetBaseCount() == expected[j].Item2 && recipe.ingredients[j].IsFixedIngredient,
                    recipe.defName + " singleton fixed ingredient " + expected[j]);
            Check(recipe.fixedIngredientFilter.AllowedThingDefs.Select(t => t.defName).ToHashSet().SetEquals(expected.Select(t => t.Item1)), recipe.defName + " exact fixed filter");
            Check(recipe.workSpeedStat == StatDefOf.GeneralLaborSpeed && recipe.workSkill == null && recipe.skillRequirements.NullOrEmpty()
                && recipe.unfinishedThingDef == null, recipe.defName + " general labor, no skill requirement/XP/unfinished thing");
            Check(recipe.effectWorking.defName == "Smelt" && recipe.soundWorking.defName == "Recipe_Smelt", recipe.defName + " industrial smelting audiovisuals");
            Check(new[] { "skillRequirements", "workSkill", "unfinishedThingDef" }.All(field => xml[i].Element(field) == null), recipe.defName + " XML omits skill and unfinished fields");
            Check(recipe.products[0].thingDef == plasteelDef && recipe.products[0].count == (i == 1 ? 100 : 25), recipe.defName + " plasteel is first and exact quantity");
            Check(!xml[i].Element("recipeUsers")!.Value.Contains("DMS_Furnace", StringComparison.Ordinal), recipe.defName + " DMS uses inheritance rather than hardcoded user");
            Check(xml[i].Element("recipeUsers")!.Elements().Single(n => n.Value == "Milira_SunBlastFurnace").Attribute("MayRequire")!.Value == "Ancot.MiliraRace",
                recipe.defName + " Milira user has the exact optional package-id gate");
        }
        Check(xml[2].Attribute("MayRequire")!.Value == "Ludeon.RimWorld.Biotech" && xml.Take(2).All(n => n.Attribute("MayRequire") == null), "plasteel: only waste recipe requires Biotech");
        Check(recipes[2].products.Skip(1).Select(p => (p.thingDef.defName, p.count)).SequenceEqual(new[] { ("Wastepack", 5), ("ChunkSlagSteel", 2) }),
            "plasteel: waste recipe has exactly five intact wastepacks and two slag chunks");
    }

    private static void TestPlasteelInheritance(List<RecipeDef> recipes)
    {
        foreach (RecipeDef recipe in recipes) DefDatabase<RecipeDef>.Add(recipe);
        XElement xml = XDocument.Load(Path.Combine(WorkshopRoot, @"3819799478\1.7\Defs\Things_Building\DMS_Production.xml"))
            .Root!.Elements("ThingDef").Single(n => n.Element("defName")?.Value == "DMS_Furnace");
        XElement extensionXml = xml.Element("modExtensions")!.Elements().Single(n => n.Attribute("Class")?.Value == "Fortified.ModExtension_RecipeInheritance");
        var doc = new XmlDocument(); doc.LoadXml(extensionXml.ToString());
        var extension = (ModExtension_RecipeInheritance)DirectXmlToObject.ObjectFromXml<DefModExtension>(doc.DocumentElement, false);
        DirectXmlCrossRefLoader.ResolveAllWantedCrossReferences(FailMode.LogErrors); DirectXmlCrossRefLoader.Clear();
        var furnace = new ThingDef { defName = "DMS_Furnace", modExtensions = new List<DefModExtension> { extension }, recipes = new List<RecipeDef>() };
        DefDatabase<ThingDef>.Add(furnace);
        ThingDef smelter = DefDatabase<ThingDef>.GetNamed("ElectricSmelter");
        Field(typeof(ThingDef), "allRecipesCached").SetValue(smelter, null);
        Check(extension.inheritRecipesFrom.SequenceEqual(new[] { smelter }), "plasteel: real DMS furnace extension inherits exactly ElectricSmelter");
        foreach (RecipeDef recipe in recipes)
        {
            Check(extension.Allows(recipe), recipe.defName + " actual Fortified extension Allows returns true");
            Check(smelter.AllRecipes.Contains(recipe), recipe.defName + " exists in actual ElectricSmelter.AllRecipes");
        }
        RuntimeHelpers.RunClassConstructor(typeof(RecipeInheritanceUtility).TypeHandle);
        foreach (RecipeDef recipe in recipes)
            Check(furnace.AllRecipes.Count(r => r == recipe) == 1 && furnace.recipes.Contains(recipe), recipe.defName + " actually inherited by Fortified startup into DMS_Furnace exactly once");
        Check(recipes[2].ProducedThingDef == null && extension.Allows(recipes[2]), "plasteel: multi-product ProducedThingDef=null does not block DMS inheritance");
    }

    private static Building_WorkTable PlasteelTable(Map map, string name = "ElectricSmelter", IntVec3? at = null)
    {
        var table = (Building_WorkTable)ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed(name));
        table.Position = at ?? map.Center;
        table.SpawnSetup(map, false);
        return table;
    }

    private static Bill_Production PlasteelBill(Building_WorkTable table, RecipeDef recipe)
    {
        var bill = Bill(recipe);
        BillRepeatModeDefOf.Forever ??= new BillRepeatModeDef { defName = "Forever" };
        BillRepeatModeDefOf.RepeatCount ??= new BillRepeatModeDef { defName = "RepeatCount" };
        BillRepeatModeDefOf.TargetCount ??= new BillRepeatModeDef { defName = "TargetCount" };
        bill.repeatMode = BillRepeatModeDefOf.Forever;
        table.BillStack.AddBill(bill);
        return bill;
    }

    private static List<Thing> PlasteelIngredients(RecipeDef recipe) => recipe.ingredients
        .Select(i => MadeThing(i.filter.AnyAllowedDef, (int)i.GetBaseCount())).ToList();

    private static Pawn VirtualPlasteelWorker()
    {
        var worker = new Pawn { def = new ThingDef { defName = "QA_PlasteelVirtualWorker", category = ThingCategory.Pawn,
            race = new RaceProperties { intelligence = Intelligence.Humanlike } } };
        worker.health = new Pawn_HealthTracker(worker);
        worker.ForceSetStateToUnspawned();
        return worker;
    }

    private static void TestPlasteelProductsAndCounter(List<RecipeDef> recipes)
    {
        var worker = VirtualPlasteelWorker();
        foreach (RecipeDef recipe in recipes)
        {
            List<Thing> products = GenRecipe.MakeRecipeProducts(recipe, worker, PlasteelIngredients(recipe), null, null).ToList();
            Check(products[0].def == plasteelDef && products.Where(t => t.def == plasteelDef).Sum(t => t.stackCount) == recipe.products[0].count,
                recipe.defName + " actual GenRecipe primary product count");
            Check(products.All(t => t.stackCount >= 1 && t.stackCount <= t.def.stackLimit), recipe.defName + " every actual GenRecipe product obeys stack limit");
            if (recipe.defName == WasteRecipeName)
            {
                Check(products.Where(t => t.def == slagDef).Count() == 2 && products.Where(t => t.def == slagDef).All(t => t.stackCount == 1)
                    && products.Where(t => t.def == slagDef).Distinct().Count() == 2, "plasteel: two independent legal stackCount=1 slag instances");
                Check(products.Where(t => t.def == wastepackDef).Sum(t => t.stackCount) == 5 && products.Count == 4, "plasteel: normal co-smelting yields 25+5+1+1 objects");
            }
        }
        RecipeDef waste = recipes[2];
        Check(waste.UIIconThing == plasteelDef && waste.WorkerCounter is RecipeWorkerCounter_FirstProduct && waste.WorkerCounter.CanCountProducts(Bill(waste)),
            "plasteel: explicit plasteel icon and custom first-product target-count support");
        Check(!new RecipeWorkerCounter { recipe = waste }.CanCountProducts(Bill(waste)), "plasteel: native counter control rejects multi-product target count");
        Map map = NewBlankMap(24);
        var table = PlasteelTable(map);
        Bill_Production bill = PlasteelBill(table, waste);
        foreach (var pair in new[] { (plasteelDef, 13), (plasteelDef, 22), (wastepackDef, 5), (slagDef, 1) })
        {
            Thing thing = MadeThing(pair.Item1, pair.Item2); thing.Position = map.Center; thing.SpawnSetup(map, false);
        }
        Check(waste.WorkerCounter.CountProducts(bill) == 35, "plasteel: actual custom counter counts 35 plasteel units, not two stacks or byproducts");
        var stockpile = new Zone_Stockpile { zoneManager = map.zoneManager, settings = new StorageSettings { filter = new ThingFilter() } };
        stockpile.settings.filter.SetDisallowAll(); stockpile.settings.filter.SetAllow(plasteelDef, true);
        Check(waste.WorkerCounter.CanPossiblyStore(bill, stockpile.slotGroup), "plasteel: first-product counter permits plasteel storage group");
        stockpile.settings.filter.SetAllow(plasteelDef, false); stockpile.settings.filter.SetAllow(wastepackDef, true);
        Check(!waste.WorkerCounter.CanPossiblyStore(bill, stockpile.slotGroup), "plasteel: first-product counter rejects wastepack-only storage group");
        var storeDef = new ThingDef { defName = "QA_PlasteelStore", label = "store", thingClass = typeof(QaKeyStore), category = ThingCategory.Item, useHitPoints = false, shortHash = ++plasteelHash };
        DefDatabase<ThingDef>.Add(storeDef);
        var store = (QaKeyStore)ThingMaker.MakeThing(storeDef); store.Position = new IntVec3(4, 0, 4); store.SpawnSetup(map, false);
        store.contents.TryAdd(MadeThing(plasteelDef, 11), false); store.contents.TryAdd(MadeThing(wastepackDef, 5), false);
        Check(waste.WorkerCounter.CountProducts(bill) == 46, "plasteel: first-product counter includes real IHaulSource units, ignores container byproducts");
        bill.SetIncludeGroup(stockpile.slotGroup);
        Check(waste.WorkerCounter.CountProducts(bill) == 0, "plasteel: first-product counter obeys include-only empty storage group");
        bill.SetIncludeGroup(null);
        table.def.statBases = new List<StatModifier> { new StatModifier { stat = StatDefOf.WorkTableEfficiencyFactor, value = 2f } };
        foreach (RecipeDef recipe in recipes)
        {
            List<Thing> products = GenRecipe.MakeRecipeProducts(recipe, worker, new List<Thing>(), null, table).ToList();
            Check(products.All(t => t.stackCount >= 1 && t.stackCount <= t.def.stackLimit) && products.Where(t => t.def == plasteelDef).Sum(t => t.stackCount) == recipe.products[0].count * 2,
                recipe.defName + " efficiency x2 still produces only legal stacks with exact total");
        }
        table.def.statBases.Clear();
    }

    private static void ObserveFleck(FleckCreationData fleckData)
    {
        if (fleckData.def == FleckDefOf.Fleck_WastePackDissolutionSource) dissolutionFlecks++;
    }

    private static void ObserveSound(SoundDef soundDef)
    {
        if (soundDef == SoundDefOf.WastepackDissolution) dissolutionSounds++;
    }

    private static void ObserveDissolution() => dissolutionCompCalls++;

    private static void PrepareDissolutionRuntime()
    {
        Field(typeof(ModLister), "biotechInstalled").SetValue(null, true);
        pollutableSoil = new TerrainDef { defName = "QA_PlasteelSoil", canBePolluted = true, passability = Traversability.Standable };
        sealedFloor = new TerrainDef { defName = "QA_PlasteelSealedFloor", canBePolluted = false, passability = Traversability.Standable };
        FleckDefOf.Fleck_WastePackDissolutionSource = new FleckDef { defName = "Fleck_WastePackDissolutionSource", fleckSystemClass = typeof(FleckSystemStatic), solidTime = 1f };
        DefDatabase<FleckDef>.Add(FleckDefOf.Fleck_WastePackDissolutionSource);
        SoundDefOf.WastepackDissolution = new SoundDef { defName = "WastepackDissolution" };
        Current.Game.storyteller = new Storyteller { storytellerComps = new List<StorytellerComp> { new DissolutionObserver() } };
        var observer = new Harmony("qa.plasteel.observer");
        observer.Patch(AccessTools.Method(typeof(FleckManager), nameof(FleckManager.CreateFleck)), postfix: new HarmonyMethod(typeof(Program), nameof(ObserveFleck)));
        observer.Patch(AccessTools.Method(typeof(SoundStarter), nameof(SoundStarter.PlayOneShot)), postfix: new HarmonyMethod(typeof(Program), nameof(ObserveSound)));
        observer.Patch(AccessTools.Method(typeof(CompDissolution), nameof(CompDissolution.TriggerDissolutionEvent)), postfix: new HarmonyMethod(typeof(Program), nameof(ObserveDissolution)));
        Check(Harmony.GetPatchInfo(AccessTools.Method(typeof(Bill_Production), nameof(Bill_Production.Notify_IterationCompleted))).Postfixes.Count(p => p.owner == AyameICCTMod.PackageId) == 1,
            "plasteel: exactly one production completion hook is installed");
        Check(Harmony.GetPatchInfo(AccessTools.Method(typeof(GenRecipe), nameof(GenRecipe.MakeRecipeProducts))).Postfixes.Count(p => p.owner == AyameICCTMod.PackageId) == 1,
            "plasteel: exactly one lazy product stack-normalization hook is installed");
    }

    private static Map PollutionMap(bool home = true, bool blocked = false)
    {
        Map map = NewBlankMap(32);
        map.flecks = new FleckManager(map);
        map.wasSpawnedViaGravShipLanding = home;
        for (int i = 0; i < map.terrainGrid.topGrid.Length; i++) map.terrainGrid.topGrid[i] = pollutableSoil;
        if (blocked)
            foreach (IntVec3 cell in CellRect.CenteredOn(map.Center, 3)) map.terrainGrid.topGrid[map.cellIndices.CellToIndex(cell)] = sealedFloor;
        return map;
    }

    private static void AssertLeak(Map map, int before, int callsBefore, string scenario)
    {
        Console.WriteLine($"DISSOLUTION: {scenario}; pollution={map.pollutionGrid.TotalPollution - before}, calls={dissolutionCompCalls - callsBefore}, notifications={DissolutionNotifications.Count}, biotech={ModsConfig.BiotechActive}, comps={string.Join(",", wastepackDef.comps.Select(c => c.compClass.Name))}");
        Check(map.pollutionGrid.TotalPollution - before == 30, "plasteel: " + scenario + " adds exactly 30 pollution cells");
        Check(dissolutionCompCalls - callsBefore == 1 && DissolutionNotifications.Count > 0 && DissolutionNotifications[^1].map == map
            && DissolutionNotifications[^1].cell.InBounds(map) && DissolutionNotifications[^1].count == 5, "plasteel: " + scenario + " has exactly one native five-pack dissolution and valid storyteller notification");
        Check(Dissolved[^1].Destroyed && !Dissolved[^1].Spawned && !map.listerThings.ThingsOfDef(wastepackDef).Contains(Dissolved[^1]),
            "plasteel: " + scenario + " leaked waste is fully destroyed and deregistered");
    }

    private static void TestPlasteelDissolution(List<RecipeDef> recipes)
    {
        RecipeDef waste = recipes[2];
        foreach (bool blocked in new[] { false, true })
        {
            Map map = PollutionMap(blocked: blocked);
            Building_WorkTable table = PlasteelTable(map);
            var bill = PlasteelBill(table, waste);
            Thing existing = MadeThing(plasteelDef, 7); existing.Position = table.InteractionCell; existing.SpawnSetup(map, false);
            var worker = VirtualPlasteelWorker();
            List<Thing> inputs = PlasteelIngredients(waste);
            int before = map.pollutionGrid.TotalPollution, calls = dissolutionCompCalls;
            List<Thing> products = GenRecipe.MakeRecipeProducts(waste, worker, inputs, null, table).ToList();
            Check(map.pollutionGrid.TotalPollution == before && dissolutionCompCalls == calls, "plasteel: product enumeration alone has no completion side effects");
            if (blocked)
            {
                PollutionUtility.GrowPollutionAt(table.InteractionCell, map, 30);
                Check(map.pollutionGrid.TotalPollution == 0, "plasteel: real uncorrected native GrowPollutionAt reproduces sealed-floor zero-pollution bug");
            }
            foreach (Thing input in inputs) waste.Worker.ConsumeIngredient(input, waste, map);
            bill.Notify_IterationCompleted(worker, inputs);
            AssertLeak(map, before, calls, blocked ? "sealed-floor fallback" : "ordinary soil");
            Check(existing.Spawned && !existing.Destroyed && existing.stackCount == 7, "plasteel: native dissolution registration preserves existing floor item");
            Check(products.Where(t => t.def == wastepackDef).Sum(t => t.stackCount) == 5 && products.All(t => !t.Destroyed)
                && products[0].stackCount == 25 && inputs.All(t => t.Destroyed), "plasteel: inputs consumed, complete 25+5+2 output survives the leak");
            Check(dissolutionFlecks == Dissolved.Count && dissolutionSounds == Dissolved.Count, "plasteel: each leak invokes native source fleck and dissolution sound");
            if (blocked)
            {
                IntVec3 root = DissolutionNotifications[^1].cell;
                int nearest = map.AllCells.Where(c => map.pollutionGrid.EverPollutable(c)).Min(c => c.DistanceToSquared(table.InteractionCell));
                Check(root.DistanceToSquared(table.InteractionCell) == nearest, "plasteel: sealed-floor fallback chooses nearest valid pollution root by distance");
            }
        }
        {
            Map map = PollutionMap(home: false);
            Check(!map.IsPlayerHome, "plasteel: away-map goodwill scenario is actually non-player-home");
            var pending = (IList)Field(typeof(CompDissolutionEffect_Goodwill), "pendingGoodwillEvents").GetValue(null)!;
            pending.Clear();
            var table = PlasteelTable(map);
            int calls = dissolutionCompCalls;
            PlasteelBill(table, waste).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            AssertLeak(map, 0, calls, "away-map empty-ingredient virtual worker");
            Check(pending.Count == 1 && (int)Field(pending[0]!.GetType(), "amount").GetValue(pending[0])! == 5,
                "plasteel: real CompDissolutionEffect_Goodwill queues exactly five packs on non-home map");
        }
        foreach (RecipeDef recipe in recipes.Take(2))
        {
            Map map = PollutionMap(); var table = PlasteelTable(map); int calls = dissolutionCompCalls;
            var products = GenRecipe.MakeRecipeProducts(recipe, VirtualPlasteelWorker(), PlasteelIngredients(recipe), null, table).ToList();
            PlasteelBill(table, recipe).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            Check(map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls && products.Sum(t => t.stackCount) == recipe.products[0].count,
                recipe.defName + " never causes pollution or waste dissolution");
        }
        {
            Map map = PollutionMap(); foreach (IntVec3 cell in map.AllCells) map.terrainGrid.topGrid[map.cellIndices.CellToIndex(cell)] = sealedFloor;
            var table = PlasteelTable(map); int calls = dissolutionCompCalls;
            PlasteelBill(table, waste).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            Check(map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls + 1 && Dissolved[^1].Destroyed,
                "plasteel: entirely unpollutable map still dissolves safely and notifies storyteller");
        }
        {
            Map map = PollutionMap(); var table = PlasteelTable(map); int calls = dissolutionCompCalls;
            var worker = VirtualPlasteelWorker(); Check(worker.Map == null && !worker.Spawned, "plasteel: automatic worker fixture is truly unspawned with null Map");
            PlasteelBill(table, waste).Notify_IterationCompleted(worker, new List<Thing>());
            AssertLeak(map, 0, calls, "unspawned worker + actual map bill giver");
        }
        {
            Map map = PollutionMap();
            foreach (IntVec3 cell in map.AllCells) map.pollutionGrid.SetPolluted(cell, true, true);
            int total = map.pollutionGrid.TotalPollution;
            int calls = dissolutionCompCalls;
            PlasteelBill(PlasteelTable(map), waste).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            Check(map.pollutionGrid.TotalPollution == total && dissolutionCompCalls == calls + 1 && Dissolved[^1].Destroyed,
                "plasteel: fully polluted map gracefully retains full pollution and dissolves waste once");
        }
        {
            Map map = PollutionMap(); var table = PlasteelTable(map); var bill = PlasteelBill(table, waste);
            Pawn worker = QaWorkerOn(map, new IntVec3(4, 0, 4));
            table.DeSpawn();
            int calls = dissolutionCompCalls;
            bill.Notify_IterationCompleted(worker, new List<Thing>());
            AssertLeak(map, 0, calls, "worker fallback after bill giver loses MapHeld");
            Check(DissolutionNotifications[^1].cell == worker.Position, "plasteel: fallback root is valid worker PositionHeld");
        }
    }

    private static void TestPlasteelVanillaToil(List<RecipeDef> recipes)
    {
        Field(typeof(ModsConfig), "ideologyActive").SetValue(null, false);
        Field(typeof(ModsConfig), "odysseyActive").SetValue(null, false);
        var scheduler = new Harmony("qa.plasteel.no-next-job");
        scheduler.Patch(AccessTools.Method(typeof(Pawn_JobTracker), nameof(Pawn_JobTracker.EndCurrentJob)),
            prefix: new HarmonyMethod(typeof(Program), nameof(NoNextJob)));
        BillStoreModeDefOf.DropOnFloor ??= new BillStoreModeDef { defName = "DropOnFloor" };
        try
        {
            foreach (RecipeDef recipe in recipes)
            foreach (string user in new[] { "ElectricSmelter", "Milira_SunBlastFurnace" })
            {
                Map map = PollutionMap();
                Building_WorkTable table = PlasteelTable(map, user);
                Bill_Production bill = PlasteelBill(table, recipe);
                bill.SetStoreMode(BillStoreModeDefOf.DropOnFloor);
                Pawn worker = QaWorkerOn(map, table.InteractionCell);
                worker.skills = new Pawn_SkillTracker(worker);
                if (worker.skills.skills.Count == 0) worker.skills.skills.Add(new SkillRecord(worker, new SkillDef { defName = "QA_Crafting" }));
                foreach (SkillRecord skill in worker.skills.skills) { skill.xpSinceLastLevel = 123f; skill.xpSinceMidnight = 45f; }
                var xp = worker.skills.skills.Select(s => (s.xpSinceLastLevel, s.xpSinceMidnight)).ToArray();
                List<Thing> inputs = PlasteelIngredients(recipe);
                var job = new Job(new JobDef { defName = "QA_PlasteelDoBill", driverClass = typeof(JobDriver_DoBill) }, table)
                {
                    bill = bill, placedThings = inputs.Select(t => new ThingCountClass(t, t.stackCount)).ToList()
                };
                var driver = new JobDriver_DoBill { pawn = worker, job = job, ticksSpentDoingRecipeWork = 3000 };
                worker.jobs.curJob = job; worker.jobs.curDriver = driver;
                Toil toil = Toils_Recipe.FinishRecipeAndStartStoringProduct();
                toil.actor = worker;
                int calls = dissolutionCompCalls;
                toil.initAction();
                if (recipe.defName == WasteRecipeName) AssertLeak(map, 0, calls, user + " actual FinishRecipeAndStartStoringProduct");
                else Check(map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls, recipe.defName + " " + user + " actual vanilla finish is pollution-free");
                Check(inputs.All(t => t.Destroyed) && job.placedThings == null, recipe.defName + " " + user + " actual finish consumes every ingredient");
                Console.WriteLine($"VANILLA FINISH: {recipe.defName} {user}; plasteel={map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount)}, efficiency={table.GetStatValue(StatDefOf.WorkTableEfficiencyFactor)}, carry={worker.carryTracker.CarriedThing}; things={string.Join(",", map.listerThings.ThingsOfDef(plasteelDef).Select(t => t.ThingID + ":" + t.stackCount))}");
                Check(map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount) == recipe.products[0].count,
                    recipe.defName + " " + user + " actual finish drops exact plasteel quantity");
                Check(xp.SequenceEqual(worker.skills.skills.Select(s => (s.xpSinceLastLevel, s.xpSinceMidnight))),
                    recipe.defName + " " + user + " actual completion leaves every skill XP field unchanged");
                if (recipe.defName == WasteRecipeName)
                    Check(map.listerThings.ThingsOfDef(wastepackDef).Sum(t => t.stackCount) == 5 && map.listerThings.ThingsOfDef(slagDef).Count == 2,
                        "plasteel: " + user + " actual completion preserves intact waste and both separate slag chunks");
            }
        }
        finally { scheduler.UnpatchAll(scheduler.Id); }
    }

    private static void NoNextJob(ref bool startNewJob, ref bool canReturnToPool)
    {
        startNewJob = false;
        canReturnToPool = false;
    }

    private static void TestPlasteelAutomaticTables(List<RecipeDef> recipes)
    {
        using var fortified = AssemblyDefinition.ReadAssembly(Path.Combine(WorkshopRoot, @"3498575851\1.7\Assemblies\Fortified.dll"));
        using var ufli = AssemblyDefinition.ReadAssembly(Path.Combine(WorkshopRoot, @"3651799915\1.7\Assemblies\UFRecipes.dll"));
        foreach (var specification in new[] { (fortified, "Fortified.Building_WorkTableAutonomous", "Finish"), (ufli, "UFRecipes.Building_SuperWorkbench", "Produce"), (ufli, "UFRecipes.Building_SuperWorkbench", "TryProduceFreeCraft") })
        {
            var method = specification.Item1.MainModule.GetType(specification.Item2).Methods.Single(m => m.Name == specification.Item3);
            Check(method.Body.Instructions.Any(i => i.Operand is MethodReference call && call.Name == "Notify_IterationCompleted"),
                "plasteel: actual installed " + specification.Item2 + "." + specification.Item3 + " reaches shared completion hook");
        }
        Check(recipes.Count == 3, "plasteel: automatic-table suite uses all three production recipes");
        TestActualDmsFinish(recipes);
        TestActualUfliProduce(recipes);
    }

    private static ThingDef AutomaticTableDef(string name, Type type)
    {
        var def = new ThingDef
        {
            defName = name, label = name, shortHash = ++plasteelHash, thingClass = type, category = ThingCategory.Building,
            building = new BuildingProperties(), useHitPoints = false, hasInteractionCell = true,
            interactionCellOffset = new IntVec3(0, 0, -1), statBases = new List<StatModifier>()
        };
        DefDatabase<ThingDef>.Add(def);
        return def;
    }

    private static List<Thing> FillAutomaticInputs(ThingOwner owner, RecipeDef recipe)
    {
        var inputs = new List<Thing>();
        foreach (IngredientCount ingredient in recipe.ingredients)
        {
            int left = (int)ingredient.GetBaseCount();
            ThingDef def = ingredient.filter.AnyAllowedDef;
            while (left > 0)
            {
                int count = Math.Min(left, def.stackLimit);
                Thing thing = MadeThing(def, count);
                if (!owner.TryAdd(thing, false)) throw new InvalidOperationException("Failed to fill automatic inputs");
                inputs.Add(thing);
                left -= count;
            }
        }
        return inputs;
    }

    private static void TestActualDmsFinish(List<RecipeDef> recipes)
    {
        ThingDef def = AutomaticTableDef("QA_DmsRuntimeFurnace", typeof(Fortified.Building_WorkTableAutonomous));
        foreach (RecipeDef recipe in recipes)
        {
            Map map = PollutionMap();
            var table = (Fortified.Building_WorkTableAutonomous)ThingMaker.MakeThing(def);
            table.Position = map.Center; table.SpawnSetup(map, false);
            table.activeBill = PlasteelBill(table, recipe);
            List<Thing> inputs = FillAutomaticInputs(table.innerContainer, recipe);
            int calls = dissolutionCompCalls;
            Pawn worker = VirtualPlasteelWorker();
            table.Finish(worker);
            if (recipe.defName == WasteRecipeName) AssertLeak(map, 0, calls, "actual Fortified automatic Finish");
            else Check(map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls, recipe.defName + " actual Fortified Finish has no leak");
            Check(table.activeBill == null && table.innerContainer.Count == 0 && inputs.All(t => t.Destroyed), recipe.defName + " actual Fortified Finish completes and consumes container inputs");
            Check(map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount) == recipe.products[0].count, recipe.defName + " actual Fortified Finish yields exact plasteel");
            Check(map.listerThings.AllThings.Where(t => recipe.products.Any(p => p.thingDef == t.def)).All(t => t.stackCount <= t.def.stackLimit), recipe.defName + " actual Fortified placed products obey stack limits");
            if (recipe.defName == WasteRecipeName)
                Check(map.listerThings.ThingsOfDef(wastepackDef).Sum(t => t.stackCount) == 5 && map.listerThings.ThingsOfDef(slagDef).Count == 2,
                    "plasteel: actual Fortified Finish preserves five output wastepacks and two slag objects");
        }
    }

    private static void TestActualUfliProduce(List<RecipeDef> recipes)
    {
        Field(typeof(Game), "components").SetValue(Current.Game, new List<GameComponent>());
        UFRecipesMod.Settings = null;
        var def = AutomaticTableDef("QA_UfliPrinter", typeof(Building_SuperWorkbench));
        foreach (RecipeDef recipe in recipes)
        foreach (bool free in new[] { false, true })
        {
            Map map = PollutionMap();
            var table = (Building_SuperWorkbench)ThingMaker.MakeThing(def);
            table.Position = map.Center;
            // Only register the real building; its production methods run unchanged. Ambient sound setup needs Unity audio.
            Field(typeof(Thing), "mapIndexOrState").SetValue(table, (sbyte)Current.Game.Maps.IndexOf(map));
            map.listerThings.Add(table); map.thingGrid.Register(table);
            table.activeBill = PlasteelBill(table, recipe);
            var inputs = free ? new List<Thing>() : FillAutomaticInputs(table.innerContainer, recipe);
            if (free) SuperWorkbenchMechineSpirit.Grant(table, UFMechineSpiritKind.FreeCraft);
            int calls = dissolutionCompCalls;
            Pawn worker = VirtualPlasteelWorker();
            Check(worker.Map == null && table.Map == map, "plasteel: actual UFLI " + (free ? "free" : "normal") + " production uses null-map virtual worker and real bill giver");
            table.Produce(worker);
            Console.WriteLine($"UFLI: {recipe.defName} free={free}, active={table.activeBill != null}, inner={table.innerContainer.Count}, destroyed={inputs.Count(t => t.Destroyed)}, paused={table.paused}, plasteel={map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount)}");
            if (recipe.defName == WasteRecipeName) AssertLeak(map, 0, calls, "actual UFLI " + (free ? "TryProduceFreeCraft" : "Produce"));
            else Check(map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls, recipe.defName + " actual UFLI production has no leak (free=" + free + ")");
            Check(table.activeBill == null && table.innerContainer.Count == 0 && inputs.All(t => t.Destroyed), recipe.defName + " actual UFLI finishes and consumes inputs (free=" + free + ")");
            Check(map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount) == recipe.products[0].count, recipe.defName + " actual UFLI exact primary output (free=" + free + ")");
            if (recipe.defName == WasteRecipeName)
                Check(map.listerThings.ThingsOfDef(wastepackDef).Sum(t => t.stackCount) == 5 && map.listerThings.ThingsOfDef(slagDef).Count == 2,
                    "plasteel: actual UFLI output keeps five intact waste and two legal slag instances (free=" + free + ")");
        }
        foreach (bool free in new[] { false, true })
        {
            Map map = PollutionMap();
            var table = (Building_SuperWorkbench)ThingMaker.MakeThing(def);
            table.Position = map.Center;
            Field(typeof(Thing), "mapIndexOrState").SetValue(table, (sbyte)Current.Game.Maps.IndexOf(map));
            map.listerThings.Add(table); map.thingGrid.Register(table);
            table.activeBill = PlasteelBill(table, recipes[2]);
            var inputs = free ? new List<Thing>() : FillAutomaticInputs(table.innerContainer, recipes[2]);
            if (free) SuperWorkbenchMechineSpirit.Grant(table, UFMechineSpiritKind.FreeCraft);
            int calls = dissolutionCompCalls;
            List<ThingCategoryDef> categories = plasteelDef.thingCategories;
            plasteelDef.thingCategories = null;
            try { table.Produce(VirtualPlasteelWorker()); }
            finally { plasteelDef.thingCategories = categories; }
            Check(table.activeBill != null && (free || table.paused) && map.pollutionGrid.TotalPollution == 0 && dissolutionCompCalls == calls,
                "plasteel: real UFLI delivery rejection before completion causes no leak (free=" + free + ")");
            Check(inputs.All(t => !t.Destroyed), "plasteel: real UFLI aborted iteration preserves inputs and never reaches completion hook (free=" + free + ")");
        }
        {
            Map map = PollutionMap();
            var table = (Building_SuperWorkbench)ThingMaker.MakeThing(def);
            table.Position = map.Center;
            Field(typeof(Thing), "mapIndexOrState").SetValue(table, (sbyte)Current.Game.Maps.IndexOf(map));
            table.activeBill = PlasteelBill(table, recipes[2]);
            SuperWorkbenchMechineSpirit.Grant(table, UFMechineSpiritKind.FreeCraft);
            int calls = dissolutionCompCalls;
            List<ThingCategoryDef> categories = wastepackDef.thingCategories;
            wastepackDef.thingCategories = null;
            try { table.Produce(VirtualPlasteelWorker()); }
            finally { wastepackDef.thingCategories = categories; }
            AssertLeak(map, 0, calls, "UFLI partial free-craft delivery counted complete by native bill");
            Check(table.activeBill == null && map.listerThings.ThingsOfDef(plasteelDef).Sum(t => t.stackCount) == 25,
                "plasteel: UFLI partial free-craft success still charges exactly one completion leak");
        }
        {
            var outputDef = AutomaticTableDef("QA_UfliOutputContainer", typeof(Building_SuperWorkbench));
            outputDef.comps.Add(new CompProperties_UFAutoOutput { maxStacks = 32, autoEjectWhenFull = false });
            var outputTable = (Building_SuperWorkbench)ThingMaker.MakeThing(outputDef);
            Comp_UFAutoOutput output = outputTable.GetComp<Comp_UFAutoOutput>();
            List<Thing> products = GenRecipe.MakeRecipeProducts(recipes[2], VirtualPlasteelWorker(), new List<Thing>(), null, null).ToList();
            foreach (Thing product in products) Check(output.TryAccept(product), "plasteel: actual UFLI Comp_UFAutoOutput accepts legal " + product.def.defName + " stack");
            Check(output.Contents.All(t => t.stackCount >= 1 && t.stackCount <= t.def.stackLimit)
                && output.Contents.Count(t => t.def == slagDef && t.stackCount == 1) == 2,
                "plasteel: actual UFLI output container retains two independent legal slag chunks");
        }
    }

    private static void TestPlasteelWorldAndStoryteller(RecipeDef wasteRecipe)
    {
        TestPlasteelWorldTile(wasteRecipe);
        TestPlasteelInfestationNotification(wasteRecipe);
    }

    private static void TestPlasteelWorldTile(RecipeDef wasteRecipe)
    {
        World world = Current.Game.World;
        WorldGrid? oldGrid = world.grid;
        var layer = (PlanetLayer)RuntimeHelpers.GetUninitializedObject(typeof(PlanetLayer));
        Field(typeof(PlanetLayer), "layerId").SetValue(layer, 77);
        Field(typeof(PlanetLayer), "def").SetValue(layer, new PlanetLayerDef { defName = "QA_PlasteelWorldLayer" });
        var tile = new Tile { tile = new PlanetTile(0, 77) };
        Field(typeof(Tile), "biome").SetValue(tile, new BiomeDef { defName = "QA_PlasteelDryland" });
        Field(typeof(PlanetLayer), "tiles").SetValue(layer, new List<Tile> { tile });
        var grid = new WorldGrid();
        Field(typeof(WorldGrid), "planetLayers").SetValue(grid, new Dictionary<int, PlanetLayer> { [77] = layer });
        world.grid = grid;
        var parent = new MapParent { def = new WorldObjectDef { defName = "QA_PlasteelWorldParent" } };
        Field(typeof(WorldObject), "tile").SetValue(parent, tile.tile);
        var table = new Building_WorkTable { def = DefDatabase<ThingDef>.GetNamed("ElectricSmelter") };
        parent.rewards = new ThingOwner<Thing>(parent);
        parent.rewards.TryAdd(table, false);
        var pendingWorld = (IList)Field(typeof(CompDissolutionEffect_Pollution), "pendingWorldEvents").GetValue(null)!;
        var pendingGoodwill = (IList)Field(typeof(CompDissolutionEffect_Goodwill), "pendingGoodwillEvents").GetValue(null)!;
        pendingWorld.Clear(); pendingGoodwill.Clear();
        int notifications = DissolutionNotifications.Count;
        try
        {
            Check(table.MapHeld == null && table.Tile.Valid, "plasteel: world-only bill giver has valid native Tile but no MapHeld");
            PlasteelBill(table, wasteRecipe).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            Check(pendingWorld.Count == 1 && Math.Abs((float)Field(pendingWorld[0]!.GetType(), "amount").GetValue(pendingWorld[0])! - 0.0025f) < 0.000001f,
                "plasteel: no-map completion queues native 5x0.0005 world pollution");
            Check(pendingGoodwill.Count == 1 && (int)Field(pendingGoodwill[0]!.GetType(), "amount").GetValue(pendingGoodwill[0])! == 5,
                "plasteel: no-map completion queues native five-pack goodwill event");
            Check(DissolutionNotifications.Count == notifications, "plasteel: world-only dissolution does not pass a null map to storyteller infestation");
        }
        finally { world.grid = oldGrid; pendingWorld.Clear(); pendingGoodwill.Clear(); }
    }

    private static void TestPlasteelInfestationNotification(RecipeDef wasteRecipe)
    {
        // The observer above receives native Storyteller notifications. Also drive the real probability component.
        Map map = PollutionMap();
        Map source = PollutionMap(home: false);
        var parent = new PocketMapParent { sourceMap = source, def = new WorldObjectDef { defName = "QA_PollutionPocketParent" } };
        map.info.parent = parent;
        var storyteller = Find.Storyteller;
        Field(typeof(Difficulty), "minThreatPointsRangeCeilingCurveCached").SetValue(storyteller.difficulty, new SimpleCurve { new CurvePoint(0f, 35f) });
        storyteller.def = new StorytellerDef
        {
            defName = "QA_PlasteelStoryteller",
            pointsFactorFromDaysPassed = new SimpleCurve { new CurvePoint(0f, 1f) },
            pointsFactorFromAdaptDays = new SimpleCurve { new CurvePoint(0f, 1f) }
        };
        XElement xml = XDocument.Load(Path.Combine(GameRoot, @"Data\Core\Defs\Storyteller\Storytellers.xml")).Descendants("li")
            .First(n => n.Attribute("Class")?.Value == "StorytellerCompProperties_DissolutionTriggered");
        XElement incidentXml = XDocument.Load(Path.Combine(GameRoot, @"Data\Biotech\Defs\Storyteller\Incidents_Map_Threats.xml")).Root!.Elements("IncidentDef").Single();
        var incident = new IncidentDef
        {
            defName = "WastepackInfestation", baseChance = float.Parse(incidentXml.Element("baseChance")!.Value, CultureInfo.InvariantCulture),
            category = new IncidentCategoryDef { defName = "QA_Special" }, workerClass = typeof(IncidentWorker_WastepackInfestation)
        };
        DefDatabase<IncidentDef>.Add(incident);
        var node = new XmlDocument(); node.LoadXml(xml.ToString());
        var props = (StorytellerCompProperties_DissolutionTriggered)DirectXmlToObject.ObjectFromXml<StorytellerCompProperties>(node.DocumentElement, false);
        DirectXmlCrossRefLoader.ResolveAllWantedCrossReferences(FailMode.LogErrors); DirectXmlCrossRefLoader.Clear();
        var component = new StorytellerComp_DissolutionTriggered { props = props };
        Check(props.thing == wastepackDef && props.incident == incident && props.delayTicks == 120 && incident.baseChance == 0.012f,
            "plasteel: real storyteller XML uses Wastepack identity, 1.2% base chance and 120 tick delay");
        float chance = (float)AccessTools.Method(typeof(StorytellerComp), "IncidentChanceFinal").Invoke(component, new object[] { incident, map })!;
        Check(Math.Abs(chance - 0.012f) < 0.000001f, "plasteel: actual native IncidentChanceFinal keeps vanilla 1.2% dissolution probability");
        storyteller.storytellerComps.Add(component);
        var probability = new Harmony("qa.plasteel.infestion-probability");
        probability.Patch(AccessTools.Method(typeof(Rand), nameof(Rand.Chance)),
            prefix: new HarmonyMethod(typeof(Program), nameof(ObserveInfestationRoll)));
        try
        {
            forceInfestationRoll = false;
            int calls = dissolutionCompCalls;
            PlasteelBill(PlasteelTable(map), wasteRecipe).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            AssertLeak(map, 0, calls, "actual native StorytellerComp_DissolutionTriggered");
            Check(infestationChanceRolls == 1 && storyteller.incidentQueue.Count == 0,
                "plasteel: one five-pack dissolution makes exactly one native 1.2% infestation roll; failed roll queues nothing");
            Check(DissolutionNotifications[^1].map == map && DissolutionNotifications[^1].cell.InBounds(map),
                "plasteel: actual native infestation component receives a valid map and spawn center");

            IncidentTargetTagDef tag = new IncidentTargetTagDef { defName = "QA_PlasteelIncidentTarget" };
            incident.targetTags = new List<IncidentTargetTagDef> { tag };
            parent.def.IncidentTargetTags = new List<IncidentTargetTagDef> { tag };
            source.storyState ??= new StoryState(source);
            map.storyState ??= new StoryState(map);
            // Native CanFireNow's cached feasibility is its normal same-tick boundary; no insect spawning runs offline.
            Field(typeof(IncidentWorker), "lastCheckCanRunTick").SetValue(incident.Worker, Find.TickManager.TicksGame);
            Field(typeof(IncidentWorker), "lastCanRunResult").SetValue(incident.Worker, true);
            forceInfestationRoll = true;
            calls = dissolutionCompCalls;
            int queueBefore = storyteller.incidentQueue.Count;
            PlasteelBill(PlasteelTable(map, at: new IntVec3(5, 0, 5)), wasteRecipe).Notify_IterationCompleted(VirtualPlasteelWorker(), new List<Thing>());
            AssertLeak(map, 30, calls, "successful native storyteller infestation probability branch");
            Check(infestationChanceRolls == 2 && storyteller.incidentQueue.Count == queueBefore + 1,
                "plasteel: successful native dissolution chance queues exactly one infestation through actual incident queue");
            var queued = ((List<QueuedIncident>)Field(typeof(IncidentQueue), "queuedIncidents").GetValue(storyteller.incidentQueue)!).Last();
            Check(queued.FiringIncident.def == incident && queued.FiringIncident.parms.target == map
                && queued.FiringIncident.parms.spawnCenter == DissolutionNotifications[^1].cell && queued.FireTick == Find.TickManager.TicksGame + 120,
                "plasteel: queued native infestation retains correct map, spawn center and 120 tick delay");
        }
        finally { storyteller.storytellerComps.Remove(component); probability.UnpatchAll(probability.Id); }
    }

    private static bool ObserveInfestationRoll(float chance, ref bool __result)
    {
        if (Math.Abs(chance - 0.012f) > 0.000001f) return true;
        infestationChanceRolls++;
        __result = forceInfestationRoll;
        return false;
    }

    private const string RetiredPlasteelResearch = "TechPlasteelCrafting";
    private static readonly string[] RetiredPlasteelRecipes =
    {
        "MakePlasteelFromMachining", "MakePlasteelFromMachining_5", "MakePlasteelFromMachining_10",
        "MakePlasteelFromRefining", "MakePlasteelFromRefining_5"
    };
    private static readonly List<string> LegacySaveErrors = new();
    private static readonly List<string> LegacySaveWarnings = new();
    private static readonly HashSet<LoadSaveMode> LegacySavePhases = new();

    private sealed class PlasteelLegacySave : IExposable
    {
        public ResearchManager research = new();
        public Fortified.Building_WorkTableAutonomous table = new();
        public List<UnfinishedThing> unfinished = new();
        public ResearchProjectDef? retiredResearchReference;
        public List<RecipeDef>? retiredRecipeReferences;

        public void ExposeData()
        {
            LegacySavePhases.Add(Scribe.mode);
            Scribe_Deep.Look(ref research, "researchManager");
            Scribe_Deep.Look(ref table, "table");
            Scribe_Collections.Look(ref unfinished, "unfinished", LookMode.Deep);
            Scribe_Defs.Look(ref retiredResearchReference, "retiredResearchReference");
            Scribe_Collections.Look(ref retiredRecipeReferences, "retiredRecipeReferences", LookMode.Def);
        }
    }

    private static void CaptureLegacyError(string text) => LegacySaveErrors.Add(text);
    private static void CaptureLegacyWarning(string text) => LegacySaveWarnings.Add(text);

    private static bool LegacyPlayerRuntime(ref bool __result)
    {
        // Without a UnityRuntime, Waylith's Application.isEditor defaults true. Emulate the player, not compatibility itself.
        __result = false;
        return false;
    }

    private static XElement LegacyBillXml(string recipe, int id, string kind = "Bill_ProductionWithUft")
    {
        return new XElement("li", new XAttribute("Class", kind), new XElement("loadID", id), new XElement("recipe", recipe),
            new XElement("suspended", "True"), new XElement("repeatMode", "Forever"), new XElement("repeatCount", 7),
            new XElement("targetCount", 99), new XElement("ingredientSearchRadius", 42),
            new XElement("ingredientFilter", new XAttribute("IsNull", "True")),
            new XElement("storeMode", "DropOnFloor"), new XElement("playerCustomName", "preserved " + id));
    }

    private static XElement LegacyDictionaryXml(string label, string[] keys, string[] values)
    {
        return new XElement(label, new XElement("keys", keys.Select(k => new XElement("li", k))),
            new XElement("values", values.Select(v => new XElement("li", v))));
    }

    private static XDocument LegacyPlasteelSaveXml(List<string> mods, string active, bool oldCurrent)
    {
        var bills = new List<XElement> { LegacyBillXml(SynthesisNames[0], 432, "Bill_Production") };
        for (int i = 0; i < RetiredPlasteelRecipes.Length; i++)
            bills.Add(LegacyBillXml(RetiredPlasteelRecipes[i], i == 3 ? 434 : 440 + i, i % 2 == 0 ? "Bill_Production" : "Bill_ProductionWithUft"));
        bills.Add(LegacyBillXml(SynthesisNames[1], 433));
        bills[^1].Add(new XElement("boundUft", "Thing_QA_LegacyUnfinished900011"));
        XElement Unfinished(string recipe, string bill, int id) => new XElement("li", new XAttribute("Class", "UnfinishedThing"),
            new XElement("def", "QA_LegacyUnfinished"), new XElement("id", "QA_LegacyUnfinished" + id),
            new XElement("pos", "(3, 0, 3)"), new XElement("map", -1), new XElement("stackCount", 1),
            new XElement("recipe", recipe), new XElement("bill", bill), new XElement("creator", "null"),
            new XElement("creatorName", "legacy worker"), new XElement("workLeft", 321),
            new XElement("ingredients", new XElement("li", new XAttribute("Class", "ThingWithComps"),
                new XElement("def", "Steel"), new XElement("id", "Steel" + (id + 100)), new XElement("stackCount", 40))));
        var unfinished = new List<XElement>();
        for (int i = 0; i < RetiredPlasteelRecipes.Length; i++)
            unfinished.Add(Unfinished(RetiredPlasteelRecipes[i], "Bill_" + RetiredPlasteelRecipes[i] + "_" + (i == 3 ? 434 : 440 + i), 900000 + i));
        unfinished.Add(Unfinished(SynthesisNames[0], "Bill_MakePlasteelFromRefining_434", 900010));
        unfinished.Add(Unfinished(SynthesisNames[1], "Bill_" + SynthesisNames[1] + "_433", 900011));
        return new XDocument(new XElement("savegame",
            new XElement("meta", new XElement("gameVersion", VersionControl.CurrentVersionStringWithRev),
                new XElement("modIds", mods.Select(m => new XElement("li", m))),
                new XElement("modNames", mods.Select(m => new XElement("li", m)))),
            new XElement("game",
                new XElement("researchManager", new XElement("currentProj", oldCurrent ? RetiredPlasteelResearch : "Machining"),
                    LegacyDictionaryXml("progress", new[] { "BiofuelRefining", RetiredPlasteelResearch, "Machining" }, new[] { "123.25", "2000", "567.5" }),
                    LegacyDictionaryXml("techprints", new[] { RetiredPlasteelResearch, "Machining", "BiofuelRefining" }, new[] { "8", "2", "1" }),
                    LegacyDictionaryXml("knowledge", new[] { "Machining", "BiofuelRefining", RetiredPlasteelResearch }, new[] { "7.75", "4.5", "9.5" }),
                    new XElement("currentKnowledgeProjects")),
                new XElement("table", new XAttribute("Class", "Fortified.Building_WorkTableAutonomous"),
                    new XElement("def", "QA_LegacyFurnace"), new XElement("id", "QA_LegacyFurnace899990"),
                    new XElement("billStack", new XElement("bills", bills)), new XElement("activeBill", active),
                    new XElement("prepared", "True"), new XElement("totalWorkAmount", "2500"), new XElement("curWorkAmount", "1250"),
                    new XElement("innerContainer", new XAttribute("Class", GenTypes.GetTypeNameWithoutIgnoredNamespaces(typeof(ThingOwner<Thing>))), new XElement("innerList"))),
                new XElement("unfinished", unfinished), new XElement("retiredResearchReference", RetiredPlasteelResearch),
                new XElement("retiredRecipeReferences", RetiredPlasteelRecipes.Select(r => new XElement("li", r))))));
    }

    private static void TestPlasteelLegacySaves()
    {
        var observer = new Harmony("qa.plasteel.legacy-save-log");
        observer.Patch(AccessTools.Method(typeof(Log), nameof(Log.Error), new[] { typeof(string) }), prefix: new HarmonyMethod(typeof(Program), nameof(CaptureLegacyError)));
        observer.Patch(AccessTools.Method(typeof(Log), nameof(Log.Warning), new[] { typeof(string) }), prefix: new HarmonyMethod(typeof(Program), nameof(CaptureLegacyWarning)));
        observer.Patch(AccessTools.PropertyGetter(typeof(UnityEngine.Application), nameof(UnityEngine.Application.isEditor)), prefix: new HarmonyMethod(typeof(Program), nameof(LegacyPlayerRuntime)));
        var runningMods = LoadedModManager.RunningModsListForReading.ToList();
        var assemblyLists = runningMods.ToDictionary(pack => pack, pack => pack.assemblies.loadedAssemblies.ToList());
        ResearchManager previousResearch = Current.Game.researchManager;
        bool previousAnomaly = ModsConfig.AnomalyActive;
        try
        {
            AutomaticTableDef("QA_LegacyFurnace", typeof(Fortified.Building_WorkTableAutonomous));
            if (DefDatabase<ResearchTabDef>.DefCount == 0) DefDatabase<ResearchTabDef>.Add(new ResearchTabDef { defName = "Main" });
            foreach (BillRepeatModeDef mode in new[] { BillRepeatModeDefOf.Forever, BillRepeatModeDefOf.RepeatCount, BillRepeatModeDefOf.TargetCount })
                if (DefDatabase<BillRepeatModeDef>.GetNamedSilentFail(mode.defName) == null) DefDatabase<BillRepeatModeDef>.Add(mode);
            foreach (BillStoreModeDef mode in new[] { BillStoreModeDefOf.DropOnFloor })
                if (DefDatabase<BillStoreModeDef>.GetNamedSilentFail(mode.defName) == null) DefDatabase<BillStoreModeDef>.Add(mode);
            foreach (XElement research in XDocument.Load(Path.Combine(GameRoot, @"Data\Core\Defs\ResearchProjectDefs\ResearchProjects_2_Electricity.xml")).Root!.Elements("ResearchProjectDef")
                .Where(node => node.Element("defName")?.Value is "BiofuelRefining" or "Machining"))
            {
                ResearchProjectDef def = DefDatabase<ResearchProjectDef>.GetNamed(research.Element("defName")!.Value);
                def.baseCost = float.Parse(research.Element("baseCost")!.Value, CultureInfo.InvariantCulture);
                def.techLevel = Enum.Parse<TechLevel>(research.Element("techLevel")!.Value);
            }
            Check(DefDatabase<ResearchProjectDef>.GetNamed("BiofuelRefining").baseCost == 700f
                && DefDatabase<ResearchProjectDef>.GetNamed("Machining").baseCost == 1000f,
                "plasteel legacy: preserved vanilla research fixtures use actual Core XML research costs");
            DefDatabase<ThingDef>.Add(new ThingDef { defName = "QA_LegacyUnfinished", label = "unfinished component", thingClass = typeof(UnfinishedThing),
                category = ThingCategory.Item, stackLimit = 1, useHitPoints = false, shortHash = ++plasteelHash });
            foreach (ModContentPack pack in runningMods) pack.assemblies.loadedAssemblies.Add(typeof(Program).Assembly);
            GenTypes.ClearCache();
            Field(typeof(ModsConfig), "anomalyActive").SetValue(null, false);
            Check(BackCompatibility.WasDefRemoved(RetiredPlasteelResearch, typeof(ResearchProjectDef))
                && !BackCompatibility.WasDefRemoved(RetiredPlasteelResearch, typeof(RecipeDef))
                && DefDatabase<ResearchProjectDef>.GetNamedSilentFail(RetiredPlasteelResearch) == null,
                "plasteel legacy: retired research is registered by exact name/type without restoring a ResearchProjectDef");
            foreach (string retired in RetiredPlasteelRecipes)
                Check(BackCompatibility.WasDefRemoved(retired, typeof(RecipeDef))
                    && !BackCompatibility.WasDefRemoved(retired, typeof(ResearchProjectDef))
                    && DefDatabase<RecipeDef>.GetNamedSilentFail(retired) == null,
                    "plasteel legacy: exact retired recipe registered without restoring playable def " + retired);
            Check(!BackCompatibility.WasDefRemoved("MakePlasteelFromRefining_Extra", typeof(RecipeDef))
                && !BackCompatibility.WasDefRemoved(SynthesisNames[0], typeof(RecipeDef)),
                "plasteel legacy: unrelated recipe names and new recipes are not marked removed");
            foreach (bool installed in new[] { true, false })
            foreach (bool changed in new[] { false, true })
            foreach (bool oldCurrent in new[] { true, false })
            foreach (bool retiredActive in new[] { true, false })
            {
                string scenario = $"installed={installed}, changed={changed}, oldCurrent={oldCurrent}, retiredActive={retiredActive}";
                LoadedModManager.RunningModsListForReading.Clear();
                LoadedModManager.RunningModsListForReading.AddRange(runningMods);
                if (installed)
                {
                    var craftable = (ModContentPack)RuntimeHelpers.GetUninitializedObject(typeof(ModContentPack));
                    Field(typeof(ModContentPack), "packageIdInt").SetValue(craftable, "godlyannihilator.craftableplasteel");
                    Field(typeof(ModContentPack), "rootDirInt").SetValue(craftable, new DirectoryInfo(Path.Combine(WorkshopRoot, "3227657835")));
                    craftable.assemblies = new ModAssemblyHandler(craftable); craftable.assetBundles = new ModAssetBundlesHandler(craftable);
                    LoadedModManager.RunningModsListForReading.Add(craftable);
                }
                var ids = LoadedModManager.RunningModsListForReading.Select(m => m.PackageId).ToList();
                if (changed) ids.Add(installed ? "qa.previouslyloadedmod" : "godlyannihilator.craftableplasteel");
                var xml = LegacyPlasteelSaveXml(ids, retiredActive ? "Bill_MakePlasteelFromRefining_434" : "Bill_" + SynthesisNames[1] + "_433", oldCurrent);
                string path = Path.Combine(AppContext.BaseDirectory, "qa-plasteel-legacy-save.xml");
                xml.Save(path);
                LegacySaveErrors.Clear(); LegacySaveWarnings.Clear(); LegacySavePhases.Clear();
                PlasteelLegacySave loaded = null!;
                Scribe.loader.InitLoading(path);
                ScribeMetaHeaderUtility.LoadGameDataHeader(ScribeMetaHeaderUtility.ScribeHeaderMode.Map, false);
                Check((bool)AccessTools.Method(typeof(BackCompatibility), "CheckSaveIdenticalToCurrentEnvironment").Invoke(null, null)! == !changed,
                    "plasteel legacy: actual save-environment fast-path is " + !changed + " (" + scenario + ")");
                Scribe_Deep.Look(ref loaded, "game");
                Current.Game.researchManager = loaded.research;
                // Inspect the live cross-reference worklist before FinalizeLoading registers any load IDs.
                int registeredOldBills = Scribe.loader.crossRefs.crossReferencingExposables.OfType<Bill>().Count(b => b.recipe == null || RetiredPlasteelRecipes.Contains(b.recipe.defName));
                Scribe.loader.FinalizeLoading();
                Console.WriteLine($"LEGACY SCRIBE: {scenario}; errors={LegacySaveErrors.Count}, warnings={LegacySaveWarnings.Count}, badBillsRegistered={registeredOldBills}; {string.Join(" | ", LegacySaveErrors.Concat(LegacySaveWarnings))}");
                Check(LegacySaveErrors.Count == 0, "plasteel legacy: complete Scribe load has zero errors (" + scenario + ")");
                Check(LegacySaveWarnings.Count == 0, "plasteel legacy: complete Scribe load has zero warnings (" + scenario + ")");
                Check(Scribe.mode == LoadSaveMode.Inactive && LegacySavePhases.SetEquals(new[] { LoadSaveMode.LoadingVars, LoadSaveMode.ResolvingCrossRefs, LoadSaveMode.PostLoadInit }),
                    "plasteel legacy: actual LoadingVars -> ResolveAllCrossReferences -> PostLoadInit -> FinalizeLoading executed (" + scenario + ")");
                Check(registeredOldBills == 0 && loaded.table.BillStack.Count == 2, "plasteel legacy: all five retired bills removed before instantiation (" + scenario + ")");
                Check(loaded.table.BillStack.Bills.Select(b => b.GetUniqueLoadID()).SequenceEqual(new[] { "Bill_" + SynthesisNames[0] + "_432", "Bill_" + SynthesisNames[1] + "_433" })
                    && loaded.table.BillStack.Bills.All(b => b.suspended && b.ingredientSearchRadius == 42f && ((Bill_Production)b).repeatCount == 7),
                    "plasteel legacy: normal bill identities, ordering and settings survive (" + scenario + ")");
                Check(retiredActive
                    ? loaded.table.activeBill == null && !loaded.table.prepared && loaded.table.totalWorkAmount == 0f && loaded.table.curWorkAmount == 0f
                    : loaded.table.activeBill == loaded.table.BillStack.Bills[1] && loaded.table.prepared && loaded.table.totalWorkAmount == 2500f && loaded.table.curWorkAmount == 1250f,
                    "plasteel legacy: only retired activeBill and automatic work state reset; valid active job preserved (" + scenario + ")");
                var progress = (Dictionary<ResearchProjectDef, float>)Field(typeof(ResearchManager), "progress").GetValue(loaded.research)!;
                Check(progress.Where(p => p.Key != synthesisResearch).Count() == 2 && progress[DefDatabase<ResearchProjectDef>.GetNamed("BiofuelRefining")] == 123.25f
                    && progress[DefDatabase<ResearchProjectDef>.GetNamed("Machining")] == 567.5f,
                    "plasteel legacy: unrelated research progress preserved exactly (" + scenario + ")");
                Check(loaded.research.GetProgress(synthesisResearch) == 0f && !synthesisResearch.IsFinished,
                    "plasteel legacy: new plasteel research stays unfinished at zero with no old progress migration (" + scenario + ")");
                Check(loaded.research.GetProject() == (oldCurrent ? null : DefDatabase<ResearchProjectDef>.GetNamed("Machining")),
                    "plasteel legacy: retired current research cleared, other current research preserved (" + scenario + ")");
                var techprints = (Dictionary<ResearchProjectDef, int>)Field(typeof(ResearchManager), "techprints").GetValue(loaded.research)!;
                var knowledge = (Dictionary<ResearchProjectDef, float>)Field(typeof(ResearchManager), "anomalyKnowledge").GetValue(loaded.research)!;
                Check(techprints.Count == 2 && techprints[DefDatabase<ResearchProjectDef>.GetNamed("Machining")] == 2
                    && techprints[DefDatabase<ResearchProjectDef>.GetNamed("BiofuelRefining")] == 1
                    && knowledge.Count == 2 && knowledge[DefDatabase<ResearchProjectDef>.GetNamed("Machining")] == 7.75f
                    && knowledge[DefDatabase<ResearchProjectDef>.GetNamed("BiofuelRefining")] == 4.5f,
                    "plasteel legacy: dictionary key/value pairing retained across progress, techprints and knowledge (" + scenario + ")");
                Check(loaded.unfinished.Count == 7 && loaded.unfinished.Take(6).All(u => u.BoundBill == null)
                    && loaded.unfinished.Take(5).All(u => u.Recipe == null) && loaded.unfinished[5].Recipe.defName == SynthesisNames[0]
                    && loaded.unfinished[^1].BoundBill == loaded.table.BillStack.Bills[1],
                    "plasteel legacy: retired unfinished links cleared while unrelated unfinished recipe/bill survives (" + scenario + ")");
                Check(loaded.unfinished.All(u => u.ingredients.Count == 1 && u.ingredients[0].def == steelDef && u.ingredients[0].stackCount == 40 && u.workLeft == 321f),
                    "plasteel legacy: unfinished work and ingredient stacks retained for cancellation (" + scenario + ")");
                Check(loaded.retiredResearchReference == null && loaded.retiredRecipeReferences!.Count == 5 && loaded.retiredRecipeReferences.All(r => r == null),
                    "plasteel legacy: all six retired Def names are quietly null through native ScribeExtractor (" + scenario + ")");
                Map cancelMap = PollutionMap();
                // Cancellation placement does not need full region generation; keep the synthetic map's region state clean.
                Field(typeof(RegionAndRoomUpdater), "initialized").SetValue(cancelMap.regionAndRoomUpdater, true);
                AccessTools.Method(typeof(RegionDirtyer), "SetAllClean").Invoke(cancelMap.regionDirtyer, null);
                UnfinishedThing cancellable = loaded.unfinished[3];
                cancellable.Position = cancelMap.Center; cancellable.SpawnSetup(cancelMap, false);
                cancellable.Destroy(DestroyMode.Cancel);
                Check(cancellable.Destroyed && cancelMap.listerThings.ThingsOfDef(steelDef).Sum(t => t.stackCount) == 30,
                    "plasteel legacy: actual unfinished cancellation returns native 75% of forty steel (" + scenario + ")");
                Check(LegacySaveErrors.Count == 0 && LegacySaveWarnings.Count == 0,
                    "plasteel legacy: load and native cancellation remain entirely red/yellow-log free (" + scenario + "): " + string.Join(" | ", LegacySaveErrors.Concat(LegacySaveWarnings)));
            }
        }
        finally
        {
            Scribe.ForceStop();
            Current.Game.researchManager = previousResearch;
            Field(typeof(ModsConfig), "anomalyActive").SetValue(null, previousAnomaly);
            LoadedModManager.RunningModsListForReading.Clear(); LoadedModManager.RunningModsListForReading.AddRange(runningMods);
            foreach (ModContentPack pack in runningMods)
            {
                pack.assemblies.loadedAssemblies.Clear();
                pack.assemblies.loadedAssemblies.AddRange(assemblyLists[pack]);
            }
            GenTypes.ClearCache();
            observer.UnpatchAll(observer.Id);
        }
    }

    private static void TestPlasteelLocalization()
    {
        var expected = SynthesisNames.SelectMany(n => new[] { n + ".label", n + ".description", n + ".jobString" }).ToHashSet();
        Dictionary<string, string>? previous = null;
        foreach (string language in new[] { "ChineseSimplified", "English" })
        {
            string root = Path.Combine(PlasteelRoot, "Languages", language);
            var recipes = XDocument.Load(Path.Combine(root, @"DefInjected\RecipeDef\AyameICCT_Recipes_Plasteel.xml")).Root!.Elements().ToDictionary(n => n.Name.LocalName, n => n.Value);
            var research = XDocument.Load(Path.Combine(root, @"DefInjected\ResearchProjectDef\AyameICCT_ResearchProjects.xml")).Root!.Elements().ToDictionary(n => n.Name.LocalName, n => n.Value);
            Check(recipes.Keys.ToHashSet().SetEquals(expected) && recipes.Values.All(v => !string.IsNullOrWhiteSpace(v)), "plasteel: " + language + " has all nine recipe texts");
            Check(research.Keys.ToHashSet().SetEquals(new[] { "AyameICCT_PlasteelSynthesis.label", "AyameICCT_PlasteelSynthesis.description" }) && research.Values.All(v => !string.IsNullOrWhiteSpace(v)), "plasteel: " + language + " has both research texts");
            var keyed = Directory.EnumerateFiles(Path.Combine(root, "Keyed"), "*.xml").SelectMany(file => XDocument.Load(file).Root!.Elements()).ToDictionary(n => n.Name.LocalName, n => n.Value);
            Check(keyed["AyameICCT_ModDescription"].Contains(language == "English" ? "plasteel" : "玻璃钢", StringComparison.Ordinal)
                && keyed["AyameICCT_ModDescription"].Contains(language == "English" ? "waste" : "垃圾", StringComparison.Ordinal), "plasteel: " + language + " mod description includes synthesis and waste treatment");
            if (previous != null) Check(keyed.Keys.ToHashSet().SetEquals(previous.Keys), "plasteel: all bilingual Keyed key sets match");
            previous = keyed;
            if (language == "English")
            {
                foreach (XElement xml in XDocument.Load(Path.Combine(PlasteelRoot, @"Defs\RecipeDefs\AyameICCT_Recipes_Plasteel.xml")).Root!.Elements())
                foreach (string field in new[] { "label", "description", "jobString" })
                    Check(recipes[xml.Element("defName")!.Value + "." + field] == xml.Element(field)!.Value, "plasteel: English fallback matches injected " + xml.Element("defName")!.Value + "." + field);
            }
        }
    }
}

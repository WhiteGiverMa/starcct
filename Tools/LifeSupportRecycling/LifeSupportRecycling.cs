using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Xml.Linq;
using AyameICCT;
using HarmonyLib;
using Mono.Cecil;
using RimWorld;
using RimWorld.Planet;
using Verse;
using Verse.AI;

internal static class Program
{
    private sealed class DropRecord
    {
        public Map Map;
        public IntVec3 Spot;
        public List<int> StackCounts = new List<int>();
        public int TotalCount => StackCounts.Sum();
    }

    private static readonly List<DropRecord> Drops = new List<DropRecord>();
    private static readonly List<string> Letters = new List<string>();
    private static readonly List<string> MessagesLog = new List<string>();
    private static readonly HashSet<Map> BlockedDropMaps = new HashSet<Map>();
    private static int nextId;
    private static int tradeDropSpotCalls;

    private static ThingDef lifeSupportDef;
    private static ThingDef minifiedDef;
    private static ThingDef gravEngineDef;
    private static ThingDef wallDef;
    private static ThingDef keyDef;
    private static ThingDef consoleDef;
    private static Faction playerFaction;
    private static Faction enemyFaction;

    private static readonly Type RecycleType = typeof(GameComponent_LifeSupportRecycling).Assembly
        .GetType("AyameICCT.LifeSupportRecycling", throwOnError: true);
    private static readonly Type ShopPurchaseType = typeof(GameComponent_LifeSupportRecycling).Assembly
        .GetType("AyameICCT.ShopPurchase", throwOnError: true);
    private static readonly Type DialogType = typeof(GameComponent_LifeSupportRecycling).Assembly
        .GetType("AyameICCT.CommsConsoleShop+Dialog_ShopMerchant", throwOnError: true);

    private static int Main(string[] args)
    {
        string root = args.Length > 0 ? args[0] : @"G:\dev\starcct";
        string workDir = args.Length > 1 ? args[1] : Path.GetTempPath();

        try
        {
            CheckLocalization(root);
            CheckZeroTickIL(Path.Combine(root, @"Assemblies\AyameICCT.dll"));
            SetupRuntimeHarness();
            CheckHarmonyInstall();
            CheckGravshipExclusionAndProtection();
            CheckDialogFlowAndDuplicatePrevention();
            CheckDestroyedUnitAndGravAnchorNonExploit();
            CheckGravshipLaunchWithCoexistingHomeColony();
            CheckNonGravshipHomeDeliveryAndStackLimit();
            CheckWipeoutPocketMapScribeAndLoadedGameFallback(workDir);
            CheckZeroRemainingUnitsCleanup();
            CheckOverCapacitySnapshotProtection();
            CheckPlayerArrivalChannelsAndNonPlayerRejection();
            CheckBlockedAndSpaceLandingPromotion();
            Assert(tradeDropSpotCalls == 0, "Vanilla DropCellFinder.TradeDropSpot must never be called");
            Assert(LogErrors.Count == 0, "Unexpected Verse.Log.Error calls: " + string.Join(" | ", LogErrors));
            Console.WriteLine("ALL LIFE SUPPORT RECYCLING CHECKS PASSED.");
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("FAIL: " + ex);
            return 1;
        }
    }

    private static void CheckLocalization(string root)
    {
        string zhPath = Path.Combine(root, @"Languages\ChineseSimplified\Keyed\AyameICCT.xml");
        string enPath = Path.Combine(root, @"Languages\English\Keyed\AyameICCT.xml");
        Dictionary<string, string> zh = ReadKeyedXml(zhPath);
        Dictionary<string, string> en = ReadKeyedXml(enPath);

        string[] expectedKeys =
        {
            "AyameICCT_RecycleButton",
            "AyameICCT_RecycleButtonRegistered",
            "AyameICCT_RecycleTitle",
            "AyameICCT_RecycleBody",
            "AyameICCT_RecycleConfirm",
            "AyameICCT_RecycleDefer",
            "AyameICCT_RecycleRegisteredHint",
            "AyameICCT_RecycleRegisteredMsg",
            "AyameICCT_RecycleAlreadyRegistered",
            "AyameICCT_RecycleNoEligibleUnits",
            "AyameICCT_RecycleSettledNone",
            "AyameICCT_RecycleSettledPendingGravship",
            "AyameICCT_RecycleSettledPendingGeneral",
            "AyameICCT_RecycleDeliveredLetterLabel",
            "AyameICCT_RecycleDeliveredLetterText"
        };

        foreach (string k in expectedKeys)
        {
            Assert(zh.ContainsKey(k) && !string.IsNullOrWhiteSpace(zh[k]), "Missing zh key: " + k);
            Assert(en.ContainsKey(k) && !string.IsNullOrWhiteSpace(en[k]), "Missing en key: " + k);
        }

        Assert(zh["AyameICCT_RecycleButton"] == "回收古代维生技术", "Unexpected entry label");
        Assert(zh["AyameICCT_RecycleBody"] ==
            "确认后将向星际有机公司科学院提供本地图的位置，离开地图时每剩余1个生命维持单元，茶餐厅都会在你进入新地图时回报你1个重构密钥",
            "Unexpected description copy");
        Assert(zh["AyameICCT_RecycleConfirm"] == "确认", "Unexpected confirm label");
        Assert(zh["AyameICCT_RecycleDefer"] == "推迟", "Unexpected defer label");
        Pass("localization has all 15 bilingual keys and exact Chinese UI copy");
    }

    private static void CheckZeroTickIL(string dllPath)
    {
        using AssemblyDefinition asm = AssemblyDefinition.ReadAssembly(dllPath);
        TypeDefinition compType = asm.MainModule.GetType("AyameICCT.GameComponent_LifeSupportRecycling");
        Assert(compType != null, "Missing GameComponent_LifeSupportRecycling type");
        string[] forbiddenMethods = { "GameComponentTick", "GameComponentUpdate", "GameComponentOnGUI" };
        foreach (string m in forbiddenMethods)
        {
            Assert(compType.Methods.All(md => md.Name != m), "GameComponent must not override " + m);
        }
        foreach (TypeDefinition t in asm.MainModule.Types)
        {
            if (t.Name.Contains("LifeSupport", StringComparison.OrdinalIgnoreCase))
            {
                string baseName = t.BaseType?.Name ?? "";
                Assert(baseName != "MapComponent" && baseName != "ThingComp",
                    "LifeSupport feature must not introduce MapComponent/ThingComp: " + t.FullName);
            }
        }
        Pass("zero-tick architecture verified via Mono.Cecil IL inspection");
    }

    private static void SetupRuntimeHarness()
    {
        Harmony harness = new Harmony("ayame.icct.qa.lifesupport.harness");
        harness.Patch(AccessTools.PropertyGetter(typeof(ModsConfig), nameof(ModsConfig.OdysseyActive)),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReturnTruePrefix)));
        harness.Patch(AccessTools.PropertyGetter(typeof(ModsConfig), nameof(ModsConfig.BiotechActive)),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReturnTruePrefix)));
        harness.Patch(AccessTools.Method(typeof(DropCellFinder), nameof(DropCellFinder.TradeDropSpot), new[] { typeof(Map) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(TradeDropSpotPrefix)));
        harness.Patch(AccessTools.Method(typeof(DropCellFinder), nameof(DropCellFinder.TryFindDropSpotNear),
                new[] { typeof(IntVec3), typeof(Map), typeof(IntVec3).MakeByRefType(), typeof(bool), typeof(bool), typeof(int), typeof(bool), typeof(IntVec2?), typeof(bool) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(TryFindDropSpotNearPrefix)));
        harness.Patch(AccessTools.Method(typeof(CellFinderLoose), nameof(CellFinderLoose.TryGetRandomCellWith),
                new[] { typeof(Predicate<IntVec3>), typeof(Map), typeof(int), typeof(IntVec3).MakeByRefType() }),
            prefix: new HarmonyMethod(typeof(Program), nameof(TryGetRandomCellWithPrefix)));
        harness.Patch(AccessTools.Method(typeof(DropCellFinder), nameof(DropCellFinder.IsGoodDropSpot),
                new[] { typeof(IntVec3), typeof(Map), typeof(bool), typeof(bool), typeof(bool) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(IsGoodDropSpotPrefix)));
        harness.Patch(AccessTools.Method(typeof(DropPodUtility), nameof(DropPodUtility.MakeDropPodAt),
                new[] { typeof(IntVec3), typeof(Map), typeof(ActiveTransporterInfo), typeof(Faction) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(MakeDropPodAtPrefix)));
        harness.Patch(AccessTools.Method(typeof(LetterStack), nameof(LetterStack.ReceiveLetter),
                new[] { typeof(TaggedString), typeof(TaggedString), typeof(LetterDef), typeof(LookTargets), typeof(Faction), typeof(Quest), typeof(List<ThingDef>), typeof(string), typeof(int), typeof(bool) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReceiveLetterPrefix)));
        harness.Patch(AccessTools.Method(typeof(Messages), nameof(Messages.Message),
                new[] { typeof(string), typeof(LookTargets), typeof(MessageTypeDef), typeof(bool) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(MessagePrefix)));
        harness.Patch(AccessTools.Method(typeof(ThingMaker), nameof(ThingMaker.MakeThing),
                new[] { typeof(ThingDef), typeof(ThingDef) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(MakeThingPrefix)));
        harness.Patch(AccessTools.Method(typeof(PawnCapacitiesHandler), nameof(PawnCapacitiesHandler.CapableOf),
                new[] { typeof(PawnCapacityDef) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReturnTruePrefix)));
        harness.Patch(AccessTools.Method(typeof(ForbidUtility), nameof(ForbidUtility.IsForbidden),
                new[] { typeof(Thing), typeof(Pawn) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReturnFalsePrefix)));
        harness.Patch(AccessTools.Method(typeof(ReachabilityImmediate), nameof(ReachabilityImmediate.CanReachImmediate),
                new[] { typeof(IntVec3), typeof(LocalTargetInfo), typeof(Map), typeof(PathEndMode), typeof(Pawn) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(ReturnTruePrefix)));
        harness.Patch(AccessTools.Method(typeof(Log), nameof(Log.Error), new[] { typeof(string) }),
            prefix: new HarmonyMethod(typeof(Program), nameof(LogErrorPrefix)));

        lifeSupportDef = new ThingDef
        {
            defName = "LifeSupportUnit",
            label = "life support unit",
            size = IntVec2.One,
            thingClass = typeof(Building_LifeSupportUnit),
            building = new BuildingProperties { isAttachment = true }
        };
        minifiedDef = new ThingDef
        {
            defName = "MinifiedThing",
            label = "minified thing",
            size = IntVec2.One,
            thingClass = typeof(MinifiedThing)
        };
        ThingDef minifiedGravEngineDef = new ThingDef
        {
            defName = "MinifiedGravEngine",
            label = "minified grav engine",
            size = IntVec2.One,
            thingClass = typeof(MinifiedThing)
        };
        gravEngineDef = new ThingDef
        {
            defName = "GravEngine",
            label = "grav engine",
            size = IntVec2.One,
            thingClass = typeof(Building_GravEngine),
            minifiedDef = minifiedGravEngineDef
        };
        wallDef = new ThingDef
        {
            defName = "Wall",
            label = "wall",
            size = IntVec2.One,
            thingClass = typeof(Building),
            building = new BuildingProperties { supportsWallAttachments = true }
        };
        keyDef = new ThingDef
        {
            defName = "AyameICCT_ReprogrammingKey",
            label = "reprogramming key",
            stackLimit = 10,
            thingClass = typeof(ThingWithComps)
        };
        consoleDef = new ThingDef
        {
            defName = "CommsConsole",
            label = "comms console",
            size = IntVec2.One,
            thingClass = typeof(Building)
        };

        ThingDefOf.LifeSupportUnit = lifeSupportDef;
        ThingDefOf.MinifiedThing = minifiedDef;
        ThingDefOf.GravEngine = gravEngineDef;
        ThingDefOf.CommsConsole = consoleDef;
        PawnCapacityDefOf.Talking = new PawnCapacityDef { defName = "Talking" };
        MessageTypeDefOf.NeutralEvent = new MessageTypeDef { defName = "NeutralEvent" };
        MessageTypeDefOf.PositiveEvent = new MessageTypeDef { defName = "PositiveEvent" };
        MessageTypeDefOf.RejectInput = new MessageTypeDef { defName = "RejectInput" };
        LetterDefOf.PositiveEvent = new LetterDef { defName = "PositiveEvent" };

        RegisterDef(lifeSupportDef);
        RegisterDef(minifiedDef);
        RegisterDef(minifiedGravEngineDef);
        RegisterDef(gravEngineDef);
        RegisterDef(wallDef);
        RegisterDef(keyDef);
        RegisterDef(consoleDef);
        DefDatabase<DesignationDef>.Add(new DesignationDef { defName = "DummyQA", index = 0, shortHash = 1 });

        playerFaction = (Faction)RuntimeHelpers.GetUninitializedObject(typeof(Faction));
        playerFaction.def = new FactionDef { isPlayer = true };
        SetField(playerFaction, "loadID", 1);
        enemyFaction = (Faction)RuntimeHelpers.GetUninitializedObject(typeof(Faction));
        enemyFaction.def = new FactionDef();
        SetField(enemyFaction, "loadID", 2);

        LoadedLanguage lang = (LoadedLanguage)RuntimeHelpers.GetUninitializedObject(typeof(LoadedLanguage));
        SetField(lang, "workerInt", new LanguageWorker_Default());
        SetField(lang, "keyedReplacements", new Dictionary<string, LoadedLanguage.KeyedReplacement>());
        SetField(lang, "info", new LanguageInfo());
        SetField(lang, "dataIsLoaded", true);
        LanguageDatabase.activeLanguage = lang;
        LanguageDatabase.defaultLanguage = lang;

        FieldInfo prefsDataField = typeof(Prefs).GetField("data", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
        if (prefsDataField != null)
        {
            prefsDataField.SetValue(null, new PrefsData());
        }

        FieldInfo mainThreadField = typeof(UnityData).GetField("mainThreadId", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
        if (mainThreadField != null)
        {
            mainThreadField.SetValue(null, Environment.CurrentManagedThreadId);
        }

        ResetGame();
        Pass("runtime harness initialized with real RimWorld 1.7 assemblies");
    }

    private static void CheckHarmonyInstall()
    {
        Harmony modHarmony = new Harmony("ayame.icct.qa.lifesupport.mod");
        InvokeStatic(RecycleType, "Install", modHarmony);
        void Check(Type type, string method, string prefix = null, string postfix = null, string finalizer = null, Type[] signature = null)
        {
            var info = Harmony.GetPatchInfo(AccessTools.Method(type, method, signature));
            Assert(info != null, method + " not patched");
            void Verify(IEnumerable<HarmonyLib.Patch> patches, string name)
            {
                if (name != null) Assert(patches.Any(p => p.owner == modHarmony.Id && p.PatchMethod == AccessTools.Method(RecycleType, name)),
                    method + " missing " + name);
            }
            Verify(info.Prefixes, prefix);
            Verify(info.Postfixes, postfix);
            Verify(info.Finalizers, finalizer);
        }
        Check(typeof(GravshipUtility), "AbandonMap", "AbandonMapPrefix", finalizer: "AbandonMapFinalizer");
        Check(typeof(GravshipUtility), "GenerateGravship", "GenerateGravshipPrefix", finalizer: "GenerateGravshipFinalizer");
        Check(typeof(WorldComponent_GravshipController), "TakeoffEnded", finalizer: "ClearLaunchSnapshot");
        Check(typeof(Game), "DeinitAndRemoveMap", "DeinitAndRemoveMapPrefix");
        Check(typeof(Scenario), "PostGravshipLanded", postfix: "PostGravshipLandedPostfix");
        Check(typeof(ShipJob_Unload), "UnloadThingFromShuttle", postfix: "ShuttleUnloadPostfix");
        Check(typeof(ActiveTransporter), "PodOpen", "PodOpenPrefix", "PodOpenPostfix");
        Check(typeof(CaravanEnterMapUtility), "Enter", postfix: "CaravanEnteredMapPostfix", signature:
            new[] { typeof(Caravan), typeof(Map), typeof(Func<Pawn, IntVec3>), typeof(CaravanDropInventoryMode), typeof(bool) });
        Assert(Harmony.GetPatchInfo(AccessTools.Method(typeof(MapComponentUtility), "MapGenerated"))?.Owners.Contains(modHarmony.Id) != true,
            "Generation alone must not trigger delivery");
        Pass("8 Harmony targets: owner, exact prefix/postfix/finalizer and no MapGenerated hook");
    }

    private static void CheckGravshipExclusionAndProtection()
    {
        ResetGame();
        Map map = CreateMap(101, isPlayerHome: false);

        // Player gravship substructure: (5,5)..(9,9)
        HashSet<IntVec3> shipCells = RectCells(5, 5, 9, 9);
        Building_GravEngine playerEngine = AddGravEngine(map, playerFaction, new IntVec3(7, 0, 7), shipCells);
        Assert(playerEngine.ValidSubstructureNoRegen.Count == 25, "GravEngine ValidSubstructureNoRegen should have 25 cells");

        // 1) Closed cabin wall on substructure: wall at (6,5), unit at (6,6) facing South (attaches to (6,5))
        AddWall(map, new IntVec3(6, 0, 5));
        Thing shipCabinUnit = AddLifeSupport(map, new IntVec3(6, 0, 6), Rot4.South);

        // 2) Exterior hull wall: wall at (9,7), unit cell (10,7) is OUTSIDE substructure, facing West (attaches to (9,7))
        AddWall(map, new IntVec3(9, 0, 7));
        Thing shipHullOutsideUnit = AddLifeSupport(map, new IntVec3(10, 0, 7), Rot4.West);

        // 3) Isolated single wall on substructure (not an enclosed room): wall at (7,8), unit at (7,9) facing South
        AddWall(map, new IntVec3(7, 0, 8));
        Thing shipIsolatedWallUnit = AddLifeSupport(map, new IntVec3(7, 0, 9), Rot4.South);

        // 4) Unattached floor-placed unit directly on substructure (no wall at (8,7))
        Thing shipFloorUnit = AddLifeSupport(map, new IntVec3(8, 0, 6), Rot4.North);

        // 5) Minified LifeSupportUnit lying on substructure floor at (6,8)
        MinifiedThing shipMinifiedUnit = AddMinifiedLifeSupport(map, new IntVec3(6, 0, 8));

        Assert((int)InvokeStatic(RecycleType, "CountEligibleUnits", map) == 0,
            "Player gravship units must all be excluded (got non-zero)");
        Assert(!(bool)InvokeStatic(RecycleType, "HasEligibleUnits", map),
            "HasEligibleUnits must be false when only player gravship units exist");

        Building console = CreateConsole(map);
        object dialogNoWild = CreateDialog(console, null);
        bool showsNoWild = (bool)GetProp(dialogNoWild, "ShowsRecycleEntry");
        Assert(!showsNoWild,
            $"Comms dialog must NOT show recycle entry when only player gravship units exist " +
            $"(recycleEligibleOnOpen={GetField(dialogNoWild, "recycleEligibleOnOpen")}, " +
            $"isReg={InvokeStatic(RecycleType, "IsMapRegistered", map)}, " +
            $"countNow={InvokeStatic(RecycleType, "CountEligibleUnits", map)}, " +
            $"subCount={playerEngine.ValidSubstructureNoRegen?.Count})");

        // Now add 3 off-ship wild units:
        // a) Wild wall-mounted unit outside substructure
        AddWall(map, new IntVec3(2, 0, 2));
        Thing wildWallUnit = AddLifeSupport(map, new IntVec3(2, 0, 3), Rot4.South);
        // b) Wild minified unit outside substructure
        MinifiedThing wildMinifiedUnit = AddMinifiedLifeSupport(map, new IntVec3(12, 0, 12));
        // c) Non-player (enemy) gravship unit must still count as eligible
        AddGravEngine(map, enemyFaction, new IntVec3(15, 0, 15), RectCells(14, 14, 16, 16));
        AddWall(map, new IntVec3(15, 0, 14));
        Thing enemyShipUnit = AddLifeSupport(map, new IntVec3(15, 0, 15), Rot4.South);

        Assert((int)InvokeStatic(RecycleType, "CountEligibleUnits", map) == 3,
            "Expected exactly 3 off-ship eligible units");

        object dialogWithWild = CreateDialog(console, null);
        Assert((bool)GetProp(dialogWithWild, "ShowsRecycleEntry"),
            "Comms dialog must show recycle entry when off-ship wild units exist");

        // Confirm registration and settle; verify all 5 player gravship units remain intact & spawned
        object[] regArgs = { map, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Expected registration to succeed");
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", map);

        Thing[] protectedUnits = { shipCabinUnit, shipHullOutsideUnit, shipIsolatedWallUnit, shipFloorUnit, shipMinifiedUnit };
        foreach (Thing u in protectedUnits)
        {
            Assert(!u.Destroyed && u.Spawned, "Player gravship unit must never be destroyed or despawned");
        }
        Assert(wildWallUnit != null && wildMinifiedUnit != null && enemyShipUnit != null, "Wild units constructed");
        GameComponent_LifeSupportRecycling comp = GetComp();
        Assert(PendingGeneral(comp) == 3, "Expected exactly 3 keys settled (excluding all 5 player ship units)");
        Pass("player gravship exclusion & protection verified across closed cabin, exterior hull, isolated wall, floor, minified, and enemy ship");
    }

    private static void CheckDialogFlowAndDuplicatePrevention()
    {
        ResetGame();
        Map map = CreateMap(102, isPlayerHome: false);
        AddWall(map, new IntVec3(3, 0, 3));
        Thing wild = AddLifeSupport(map, new IntVec3(3, 0, 4), Rot4.South);
        Building console = CreateConsole(map);
        Pawn actor = CreateActor(map);

        object dialog = CreateDialog(console, actor);
        Assert((bool)GetProp(dialog, "ShowsRecycleEntry"), "Dialog should show recycle entry");

        // Switch to recycle view then Defer -> map must remain unregistered and view returns to Main
        SetField(dialog, "view", Enum.ToObject(DialogType.GetNestedType("ShopView", BindingFlags.NonPublic)
            ?? typeof(GameComponent_LifeSupportRecycling).Assembly.GetType("AyameICCT.CommsConsoleShop+ShopView", true), 3));
        InvokeInstance(dialog, "DeferRecycle");
        Assert(!(bool)InvokeStatic(RecycleType, "IsMapRegistered", map), "Defer must not register map");
        Assert(Convert.ToInt32(GetField(dialog, "view")) == 0, "Defer must return to Main view");

        // Reopen / Confirm -> registers map
        InvokeInstance(dialog, "ConfirmRecycle");
        Assert((bool)InvokeStatic(RecycleType, "IsMapRegistered", map), "Confirm must register map");

        // Duplicate registration attempt -> AlreadyRegistered
        object[] dupArgs = { map, null };
        bool dupOk = (bool)InvokeStaticOut(RecycleType, "TryRegisterMap", dupArgs);
        Assert(!dupOk && dupArgs[1].ToString() == "AlreadyRegistered", "Duplicate registration must be blocked");

        // Registration survives, but an empty map must hide the entry.
        MarkDestroyed(wild);
        object dialogAfterDestroy = CreateDialog(console, null);
        Assert(!(bool)GetProp(dialogAfterDestroy, "ShowsRecycleEntry"),
            "Registered map with no eligible units must hide entry");
        Pass("UI Defer/Confirm flow and duplicate-registration lock verified");
    }

    private static void CheckDestroyedUnitAndGravAnchorNonExploit()
    {
        ResetGame();
        Map map = CreateMap(103, isPlayerHome: false);
        AddWall(map, new IntVec3(2, 0, 2));
        Thing u1 = AddLifeSupport(map, new IntVec3(2, 0, 3), Rot4.South);
        AddWall(map, new IntVec3(4, 0, 2));
        Thing u2 = AddLifeSupport(map, new IntVec3(4, 0, 3), Rot4.South);
        AddWall(map, new IntVec3(6, 0, 2));
        Thing u3 = AddLifeSupport(map, new IntVec3(6, 0, 3), Rot4.South);

        object[] regArgs = { map, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register map failed");

        // Destroy u1 before leaving
        MarkDestroyed(u1);
        Assert((int)InvokeStatic(RecycleType, "CountEligibleUnits", map) == 2, "Destroyed unit must not count");

        // Simulate GravAnchor takeoff: old map is NOT removed; gravship lands on another map
        Map otherMap = CreateMap(104, isPlayerHome: false);
        InvokeStatic(RecycleType, "OnGravshipLanded", otherMap);
        Assert(Drops.Count == 0, "GravAnchor-retained map must not pay out while map remains open");
        Assert((bool)InvokeStatic(RecycleType, "IsMapRegistered", map), "Registration must stay active until map actually closes");

        // Second takeoff/landing also pays 0
        InvokeStatic(RecycleType, "OnGravshipLanded", otherMap);
        Assert(Drops.Count == 0, "Repeated GravAnchor takeoff/landing cannot farm keys");

        // When the map is finally closed/abandoned, it settles exactly the 2 remaining intact units once
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", map);
        Assert(PendingGeneral(GetComp()) == 2, "Expected 2 keys when GravAnchor map finally closes");
        Assert(!(bool)InvokeStatic(RecycleType, "IsMapRegistered", map), "Registration must be consumed once closed");
        Assert(u2 != null && u3 != null, "Remaining units intact");
        Pass("destroyed-unit deduction and GravAnchor anti-farming verified");
    }

    private static void CheckGravshipLaunchWithCoexistingHomeColony()
    {
        ResetGame();
        Map homeMap = CreateMap(201, isPlayerHome: true);
        Map shipSiteMap = CreateMap(202, isPlayerHome: false);
        SetCurrentMap(homeMap);

        AddWall(shipSiteMap, new IntVec3(2, 0, 2));
        AddLifeSupport(shipSiteMap, new IntVec3(2, 0, 3), Rot4.South);
        AddWall(shipSiteMap, new IntVec3(4, 0, 2));
        AddLifeSupport(shipSiteMap, new IntVec3(4, 0, 3), Rot4.South);

        object[] regArgs = { shipSiteMap, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register shipSiteMap failed");

        // Simulate GravshipUtility.AbandonMap prefix -> DeinitAndRemoveMap -> finalizer while gravship is in transit
        SetGravshipInTransit(true);
        InvokeStatic(RecycleType, "AbandonMapPrefix", shipSiteMap);
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", shipSiteMap);
        InvokeStatic(RecycleType, "AbandonMapFinalizer", new object[] { null });

        GameComponent_LifeSupportRecycling comp = GetComp();
        Assert(Drops.Count == 0, "Gravship launch must NOT drop immediately at home colony");
        Assert(PendingGravship(comp) == 2 && PendingGeneral(comp) == 0,
            "Gravship launch must hold 2 keys in PendingGravshipKeys");

        // Destination map generates while gravship is still in transit -> must wait for PostGravshipLanded
        Map destMap = CreateMap(203, isPlayerHome: false);
        MapComponentUtility.MapGenerated(destMap);
        Assert(Drops.Count == 0 && PendingGravship(comp) == 2,
            "MapGenerated during gravship transit must not prematurely drop keys");

        // Gravship finishes landing -> delivers 2 keys to destMap and sends letter
        SetGravshipInTransit(false);
        destMap.wasSpawnedViaGravShipLanding = true;
        InvokeStatic(RecycleType, "OnGravshipLanded", destMap);
        Assert(Drops.Count == 1 && Drops[0].Map == destMap && Drops[0].TotalCount == 2,
            "Expected 2 keys delivered to gravship destination map");
        Assert(PendingGravship(comp) == 0 && PendingGeneral(comp) == 0, "Pending keys must be cleared after landing delivery");
        Assert(Letters.Count == 1, "Expected delivery notification letter");
        Pass("gravship launch with coexisting ground colony waits for PostGravshipLanded and delivers to new map");
    }

    private static void CheckNonGravshipHomeDeliveryAndStackLimit()
    {
        ResetGame();
        keyDef.stackLimit = 2; // Verify dynamic def.stackLimit splitting (3 keys -> [2, 1])

        Map homeMap = CreateMap(301, isPlayerHome: true);
        Map raidMap = CreateMap(302, isPlayerHome: false);
        SetCurrentMap(raidMap);

        AddWall(raidMap, new IntVec3(2, 0, 2));
        AddLifeSupport(raidMap, new IntVec3(2, 0, 3), Rot4.South);
        AddWall(raidMap, new IntVec3(4, 0, 2));
        AddLifeSupport(raidMap, new IntVec3(4, 0, 3), Rot4.South);
        AddWall(raidMap, new IntVec3(6, 0, 2));
        AddLifeSupport(raidMap, new IntVec3(6, 0, 3), Rot4.South);

        object[] regArgs = { raidMap, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register raidMap failed");

        // Non-gravship exit (caravan / shuttle / abandon)
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", raidMap);

        Assert(Drops.Count == 1 && Drops[0].Map == homeMap, "Expected immediate delivery to home colony");
        Assert(Drops[0].TotalCount == 3, "Expected 3 total keys");
        Assert(Drops[0].StackCounts.SequenceEqual(new[] { 2, 1 }),
            "Expected dynamic stackLimit=2 split [2, 1], got [" + string.Join(",", Drops[0].StackCounts) + "]");
        Assert(PendingGeneral(GetComp()) == 0, "No pending keys should remain after immediate home delivery");
        Assert(Letters.Count == 1, "Expected delivery letter at home colony");
        keyDef.stackLimit = 10;
        Pass("non-gravship exit delivers immediately to home colony with dynamic def.stackLimit pre-splitting");
    }

    private static void CheckWipeoutPocketMapScribeAndLoadedGameFallback(string workDir)
    {
        ResetGame();
        Map pocketMap = CreateMap(401, isPlayerHome: true, isPocketMap: true);
        Map siteMap = CreateMap(402, isPlayerHome: false);

        AddWall(siteMap, new IntVec3(2, 0, 2));
        AddLifeSupport(siteMap, new IntVec3(2, 0, 3), Rot4.South);
        AddWall(siteMap, new IntVec3(4, 0, 2));
        AddLifeSupport(siteMap, new IntVec3(4, 0, 3), Rot4.South);

        object[] regArgs = { siteMap, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register siteMap failed");

        // Leave siteMap when only an underground pocket map exists -> cannot drop underground, must persist pending
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", siteMap);
        GameComponent_LifeSupportRecycling comp = GetComp();
        Assert(Drops.Count == 0 && PendingGeneral(comp) == 2,
            "Underground pocket map must be rejected and 2 keys persisted in PendingGeneralKeys");

        // Also add a stale registration (777) and stranded PendingGravshipKeys (1) to test Scribe round-trip + LoadedGame recovery
        TryReg(comp, 777);
        AddGravshipPending(comp, 1);

        string savePath = Path.Combine(workDir, "recycle-scribe-test.xml");
        Scribe.saver.InitSaving(savePath, "savegame");
        try
        {
            Scribe.EnterNode("comp");
            comp.ExposeData();
            Scribe.ExitNode();
        }
        finally
        {
            Scribe.saver.FinalizeSaving();
        }

        GameComponent_LifeSupportRecycling loaded = new GameComponent_LifeSupportRecycling(Current.Game);
        Scribe.loader.InitLoading(savePath);
        try
        {
            Scribe.EnterNode("comp");
            loaded.ExposeData();
            Scribe.ExitNode();
        }
        finally
        {
            Scribe.loader.FinalizeLoading();
        }

        Assert(PendingGeneral(loaded) == 2 && PendingGravship(loaded) == 1 && IsReg(loaded, 777),
            "Scribe ExposeData round-trip mismatch");

        // Legacy save compatibility (empty XML node)
        string legacyPath = Path.Combine(workDir, "recycle-legacy-test.xml");
        File.WriteAllText(legacyPath, "<?xml version=\"1.0\" encoding=\"utf-8\"?><savegame><comp /></savegame>");
        GameComponent_LifeSupportRecycling legacy = new GameComponent_LifeSupportRecycling(Current.Game);
        Scribe.loader.InitLoading(legacyPath);
        try
        {
            Scribe.EnterNode("comp");
            legacy.ExposeData();
            Scribe.ExitNode();
        }
        finally
        {
            Scribe.loader.FinalizeLoading();
        }
        Assert(RegisteredCount(legacy) == 0 && PendingGeneral(legacy) == 0 && PendingGravship(legacy) == 0,
            "Legacy empty save load must initialize cleanly");

        // Install loaded comp into current game (only pocketMap remains -> still cannot drop)
        Current.Game.components.Clear();
        Current.Game.components.Add(loaded);
        Find.Maps.Remove(siteMap);
        loaded.LoadedGame();
        Assert(!IsReg(loaded, 777), "LoadedGame must prune stale map registration 777");
        Assert(PendingGravship(loaded) == 0 && PendingGeneral(loaded) == 3,
            "LoadedGame with no gravship in transit must promote stranded gravship key into PendingGeneralKeys (total 3)");
        Assert(Drops.Count == 0, "Must remain pending while only pocketMap exists");

        // Now player enters a new surface map via caravan -> delivers all 3 keys!
        Map surfaceMap = CreateMap(403, isPlayerHome: false);
        CreateActor(surfaceMap);
        InvokeStatic(RecycleType, "CaravanEnteredMapPostfix", CaravanOf(playerFaction), surfaceMap);
        Assert(Drops.Count == 1 && Drops[0].Map == surfaceMap && Drops[0].TotalCount == 3,
            "Expected all 3 pending keys delivered on entering new surface map");
        Assert(PendingGeneral(loaded) == 0 && PendingGravship(loaded) == 0,
            "All pending balances must be cleared after delivery");
        Assert(pocketMap != null, "Pocket map retained");
        Pass("wipeout/pocket-map persistence, Scribe ExposeData round-trip, legacy save compatibility, and LoadedGame fallback verified");
    }

    private static void CheckZeroRemainingUnitsCleanup()
    {
        ResetGame();
        Map homeMap = CreateMap(501, isPlayerHome: true);
        Map siteMap = CreateMap(502, isPlayerHome: false);
        AddWall(siteMap, new IntVec3(2, 0, 2));
        Thing u = AddLifeSupport(siteMap, new IntVec3(2, 0, 3), Rot4.South);

        object[] regArgs = { siteMap, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register siteMap failed");
        MarkDestroyed(u);

        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", siteMap);
        Assert(Drops.Count == 0 && PendingGeneral(GetComp()) == 0 && PendingGravship(GetComp()) == 0,
            "Zero remaining units must drop nothing and leave 0 pending");
        Assert(!(bool)InvokeStatic(RecycleType, "IsMapRegistered", siteMap), "Registration must be cleaned up");
        Assert(homeMap != null, "Home map present");
        Pass("zero-remaining-units settlement cleans up cleanly with no drop");
    }

    private static void CheckOverCapacitySnapshotProtection()
    {
        ResetGame();
        Map siteMap = CreateMap(601, isPlayerHome: false);
        HashSet<IntVec3> validDeck = RectCells(5, 5, 7, 7);
        HashSet<IntVec3> fullConnectedDeck = RectCells(5, 5, 9, 9);
        Building_GravEngine engine = AddGravEngine(siteMap, playerFaction, new IntVec3(6, 0, 6), validDeck, fullConnectedDeck);

        // Player unit mounted on over-capacity connected substructure wall (9,6) -> excluded from wild count
        AddWall(siteMap, new IntVec3(9, 0, 5));
        Thing overCapPlayerUnit = AddLifeSupport(siteMap, new IntVec3(9, 0, 6), Rot4.South);

        // One genuinely wild off-ship unit
        AddWall(siteMap, new IntVec3(2, 0, 2));
        Thing wildUnit = AddLifeSupport(siteMap, new IntVec3(2, 0, 3), Rot4.South);

        Assert((int)InvokeStatic(RecycleType, "CountEligibleUnits", siteMap) == 1,
            "Over-capacity connected substructure unit must be excluded before launch");

        object[] regArgs = { siteMap, null };
        Assert((bool)InvokeStaticOut(RecycleType, "TryRegisterMap", regArgs), "Register siteMap failed");

        // Snapshot before GenerateGravship removes the engine, then simulate engine removed while over-capacity unit stays behind
        InvokeStatic(RecycleType, "GenerateGravshipPrefix", engine);
        siteMap.listerThings.Remove(engine);
        MarkDestroyed(engine);

        InvokeStatic(RecycleType, "AbandonMapPrefix", siteMap);
        InvokeStatic(RecycleType, "OnMapAboutToBeRemoved", siteMap);
        InvokeStatic(RecycleType, "AbandonMapFinalizer", new object[] { null });
        InvokeStatic(RecycleType, "ClearLaunchSnapshot");

        GameComponent_LifeSupportRecycling comp = GetComp();
        Assert(PendingGravship(comp) == 1 && PendingGeneral(comp) == 0,
            "Launch snapshot must protect left-behind over-capacity player unit during AbandonMap settlement");
        Assert(!overCapPlayerUnit.Destroyed && wildUnit != null, "Units intact");

        // Failed GenerateGravship cleans snapshot via finalizer
        InvokeStatic(RecycleType, "GenerateGravshipFinalizer", new Exception("abort"), null);
        Pass("over-capacity connected substructure & GenerateGravship launch snapshot protection verified");
    }

    private static void CheckPlayerArrivalChannelsAndNonPlayerRejection()
    {
        ResetGame();
        GameComponent_LifeSupportRecycling comp = GetComp();
        InvokeInstance(comp, "AddPendingGeneralKeys", 2);

        Map surfaceMap = CreateMap(701, isPlayerHome: false);
        Pawn playerColonist = CreateActor(surfaceMap);
        Pawn enemyPawn = CreateActor(surfaceMap, enemyFaction);

        // Enemy caravan & MapGenerated must not deliver
        InvokeStatic(RecycleType, "CaravanEnteredMapPostfix", CaravanOf(enemyFaction), surfaceMap);
        MapComponentUtility.MapGenerated(surfaceMap);
        Assert(Drops.Count == 0 && PendingGeneral(comp) == 2,
            "Non-player caravan and MapGenerated must not deliver pending keys");

        // Shuttle unloading non-colonist must not deliver
        InvokeStatic(RecycleType, "ShuttleUnloadPostfix", enemyPawn);
        Assert(Drops.Count == 0 && PendingGeneral(comp) == 2,
            "Shuttle unloading non-colonist must not deliver pending keys");

        // Shuttle unloading player colonist delivers immediately
        InvokeStatic(RecycleType, "ShuttleUnloadPostfix", playerColonist);
        Assert(Drops.Count == 1 && Drops[0].Map == surfaceMap && Drops[0].TotalCount == 2 && PendingGeneral(comp) == 0,
            "Shuttle unloading player colonist must deliver pending keys");

        // Transport pod open releasing player colonist delivers pending keys
        InvokeInstance(comp, "AddPendingGeneralKeys", 1);
        Map podMap = CreateMap(702, isPlayerHome: false);
        Pawn podColonist = CreateActor(podMap);
        ActiveTransporter pod = (ActiveTransporter)RuntimeHelpers.GetUninitializedObject(typeof(ActiveTransporter));
        ActiveTransporterInfo info = new ActiveTransporterInfo();
        ((List<Thing>)GetField(info.innerContainer, "innerList")).Add(podColonist);
        SetField(pod, "contents", info);
        object[] podArgs = { pod, null };
        InvokeStaticOut(RecycleType, "PodOpenPrefix", podArgs);
        InvokeStatic(RecycleType, "PodOpenPostfix", podArgs[1]);
        Assert(Drops.Count == 2 && Drops[1].Map == podMap && Drops[1].TotalCount == 1 && PendingGeneral(comp) == 0,
            "ActiveTransporter.PodOpen releasing player colonist must deliver pending keys");
        Pass("player arrival channels (caravan/shuttle/pod) and non-player/MapGenerated guards verified");
    }

    private static void CheckBlockedAndSpaceLandingPromotion()
    {
        ResetGame();
        GameComponent_LifeSupportRecycling comp = GetComp();
        AddGravshipPending(comp, 2);

        Map blockedSpaceMap = CreateMap(801, isPlayerHome: false);
        CreateActor(blockedSpaceMap);
        BlockedDropMaps.Add(blockedSpaceMap);

        // Landing on a sealed/space map with no valid drop spot promotes gravship keys to general without error or loss
        InvokeStatic(RecycleType, "OnGravshipLanded", blockedSpaceMap);
        Assert(Drops.Count == 0, "Blocked/space map must not drop pods");
        Assert(PendingGravship(comp) == 0 && PendingGeneral(comp) == 2,
            "Failed landing drop must promote PendingGravshipKeys to PendingGeneralKeys");

        // Later arrival on a valid surface map delivers the promoted keys
        Map validSurfaceMap = CreateMap(802, isPlayerHome: false);
        CreateActor(validSurfaceMap);
        InvokeStatic(RecycleType, "TryDeliverPendingForTerminal", validSurfaceMap);
        Assert(Drops.Count == 1 && Drops[0].Map == validSurfaceMap && Drops[0].TotalCount == 2,
            "Promoted keys must deliver cleanly on next valid map");
        Assert(PendingGeneral(comp) == 0 && PendingGravship(comp) == 0,
            "All pending balances must be cleared after deferred delivery");
        Pass("blocked/space landing promotion and deferred recovery without TradeDropSpot verified");
    }

    // --- Harness helpers ---

    private static void ResetGame()
    {
        Drops.Clear();
        Letters.Clear();
        MessagesLog.Clear();
        BlockedDropMaps.Clear();

        Game game = (Game)RuntimeHelpers.GetUninitializedObject(typeof(Game));
        SetField(game, "maps", new List<Map>());
        SetField(game, "components", new List<GameComponent>());
        SetField(game, "worldInt", CreateWorld());
        SetField(game, "tickManager", new TickManager());
        SetField(game, "letterStack", RuntimeHelpers.GetUninitializedObject(typeof(LetterStack)));
        game.components.Add(new GameComponent_LifeSupportRecycling(game));

        Current.Game = game;
        Current.ProgramState = ProgramState.Playing;
        SetGravshipInTransit(false);
    }

    private static World CreateWorld()
    {
        World world = (World)RuntimeHelpers.GetUninitializedObject(typeof(World));
        FactionManager fm = (FactionManager)RuntimeHelpers.GetUninitializedObject(typeof(FactionManager));
        SetField(fm, "ofPlayer", playerFaction);
        SetField(fm, "allFactions", new List<Faction> { playerFaction, enemyFaction });
        SetField(world, "factionManager", fm);
        SetField(world, "components", new List<WorldComponent>());
        return world;
    }

    private static void SetGravshipInTransit(bool inTransit)
    {
        Gravship ship = inTransit ? (Gravship)RuntimeHelpers.GetUninitializedObject(typeof(Gravship)) : null;
        SetPropOrField(Current.Game, "Gravship", "gravship", ship);
    }

    private static void SetCurrentMap(Map map)
    {
        SetField(Current.Game, "currentMapIndex", (sbyte)Find.Maps.IndexOf(map));
    }

    private static Map CreateMap(int uniqueId, bool isPlayerHome, bool isPocketMap = false)
    {
        Map map = (Map)RuntimeHelpers.GetUninitializedObject(typeof(Map));
        map.uniqueID = uniqueId;
        map.info = new MapInfo { Size = new IntVec3(20, 1, 20) };
        TrySetField(map.info, "isPocketMap", isPocketMap);
        map.generatorDef = new MapGeneratorDef { defName = isPocketMap ? "UndergroundQA" : "SurfaceQA", isUnderground = isPocketMap };
        WorldObjectDef parentDef = new WorldObjectDef { defName = isPlayerHome ? "SettlementQA" : "SiteQA", canBePlayerHome = isPlayerHome };
        if (isPocketMap)
        {
            PocketMapParent pocketParent = (PocketMapParent)RuntimeHelpers.GetUninitializedObject(typeof(PocketMapParent));
            pocketParent.def = parentDef;
            SetField(pocketParent, "factionInt", isPlayerHome ? playerFaction : enemyFaction);
            map.info.parent = pocketParent;
        }
        else
        {
            MapParent parent = (MapParent)RuntimeHelpers.GetUninitializedObject(typeof(MapParent));
            parent.def = parentDef;
            SetField(parent, "factionInt", isPlayerHome ? playerFaction : enemyFaction);
            map.info.parent = parent;
        }

        map.cellIndices = new CellIndices(map);
        map.thingGrid = new ThingGrid(map);
        map.roofGrid = new RoofGrid(map);
        map.listerThings = new ListerThings(ListerThingsUse.Global);
        map.listerBuildings = new ListerBuildings();
        map.mapPawns = new MapPawns(map);
        map.components = new List<MapComponent>();
        SetField(map, "spawnedThings", new ThingOwner<Thing>(map));
        map.passingShipManager = new PassingShipManager(map);
        map.designationManager = new DesignationManager(map);
        map.gameConditionManager = (GameConditionManager)RuntimeHelpers.GetUninitializedObject(typeof(GameConditionManager));
        SetField(map.gameConditionManager, "ownerMap", map);
        SetField(map.gameConditionManager, "activeConditions", new List<GameCondition>());

        Find.Maps.Add(map);
        return map;
    }

    private static Building_GravEngine AddGravEngine(Map map, Faction faction, IntVec3 pos, HashSet<IntVec3> validSubstructure, HashSet<IntVec3> allConnectedSubstructure = null)
    {
        Building_GravEngine engine = (Building_GravEngine)RuntimeHelpers.GetUninitializedObject(typeof(Building_GravEngine));
        InitSpawnedThing(engine, gravEngineDef, map, pos, Rot4.North, faction);
        SetField(engine, "validSubstructure", validSubstructure);
        SetField(engine, "allConnectedSubstructure", allConnectedSubstructure ?? new HashSet<IntVec3>(validSubstructure));
        TrySetField(engine, "substructureDirty", false);
        return engine;
    }

    private static Building AddWall(Map map, IntVec3 pos)
    {
        Building wall = (Building)RuntimeHelpers.GetUninitializedObject(typeof(Building));
        InitSpawnedThing(wall, wallDef, map, pos, Rot4.North, null);
        return wall;
    }

    private static Building_LifeSupportUnit AddLifeSupport(Map map, IntVec3 pos, Rot4 rot)
    {
        Building_LifeSupportUnit unit = (Building_LifeSupportUnit)RuntimeHelpers.GetUninitializedObject(typeof(Building_LifeSupportUnit));
        InitSpawnedThing(unit, lifeSupportDef, map, pos, rot, null);
        return unit;
    }

    private static MinifiedThing AddMinifiedLifeSupport(Map map, IntVec3 pos)
    {
        Building_LifeSupportUnit inner = (Building_LifeSupportUnit)RuntimeHelpers.GetUninitializedObject(typeof(Building_LifeSupportUnit));
        inner.def = lifeSupportDef;
        inner.stackCount = 1;
        SetField(inner, "mapIndexOrState", (sbyte)-1);

        MinifiedThing minified = (MinifiedThing)RuntimeHelpers.GetUninitializedObject(typeof(MinifiedThing));
        SetField(minified, "mapIndexOrState", (sbyte)-1);
        ThingOwner<Thing> innerContainer = new ThingOwner<Thing>(minified, oneStackOnly: true);
        ((List<Thing>)GetField(innerContainer, "innerList")).Add(inner);
        inner.holdingOwner = innerContainer;
        SetField(minified, "innerContainer", innerContainer);
        Assert(minified.InnerThing == inner, "MinifiedThing.InnerThing mismatch");
        InitSpawnedThing(minified, minifiedDef, map, pos, Rot4.North, null);
        return minified;
    }

    private static Building CreateConsole(Map map)
    {
        Building_CommsConsole console = (Building_CommsConsole)RuntimeHelpers.GetUninitializedObject(typeof(Building_CommsConsole));
        SetField(console, "comps", null);
        CompPowerTrader power = (CompPowerTrader)RuntimeHelpers.GetUninitializedObject(typeof(CompPowerTrader));
        SetField(power, "powerOnInt", true);
        SetField(console, "powerComp", power);
        InitSpawnedThing(console, consoleDef, map, new IntVec3(1, 0, 1), Rot4.North, playerFaction);
        return console;
    }

    private static Caravan CaravanOf(Faction faction)
    {
        Caravan caravan = (Caravan)RuntimeHelpers.GetUninitializedObject(typeof(Caravan));
        SetField(caravan, "factionInt", faction);
        return caravan;
    }

    private static Pawn CreateActor(Map map, Faction faction = null)
    {
        Faction actorFaction = faction ?? playerFaction;
        Pawn pawn = (Pawn)RuntimeHelpers.GetUninitializedObject(typeof(Pawn));
        ThingDef pawnDef = new ThingDef
        {
            defName = "HumanQA_" + (++nextId),
            size = IntVec2.One,
            thingClass = typeof(Pawn),
            race = new RaceProperties { intelligence = Intelligence.Humanlike }
        };
        RegisterDef(pawnDef);
        Pawn_HealthTracker health = (Pawn_HealthTracker)RuntimeHelpers.GetUninitializedObject(typeof(Pawn_HealthTracker));
        SetField(health, "pawn", pawn);
        SetField(health, "healthState", PawnHealthState.Mobile);
        PawnCapacitiesHandler capacities = (PawnCapacitiesHandler)RuntimeHelpers.GetUninitializedObject(typeof(PawnCapacitiesHandler));
        SetField(capacities, "pawn", pawn);
        SetField(health, "capacities", capacities);
        pawn.health = health;
        Pawn_MindState mind = (Pawn_MindState)RuntimeHelpers.GetUninitializedObject(typeof(Pawn_MindState));
        mind.mentalStateHandler = new MentalStateHandler(pawn);
        pawn.mindState = mind;
        InitSpawnedThing(pawn, pawnDef, map, new IntVec3(1, 0, 2), Rot4.North, actorFaction);
        map.mapPawns.SpawnedPawnsInFaction(actorFaction).Add(pawn);
        return pawn;
    }

    private static void InitSpawnedThing(Thing thing, ThingDef def, Map map, IntVec3 pos, Rot4 rot, Faction faction)
    {
        thing.thingIDNumber = ++nextId;
        thing.def = def;
        thing.stackCount = 1;
        SetField(thing, "positionInt", pos);
        SetField(thing, "rotationInt", rot);
        SetField(thing, "factionInt", faction);
        int mapIndex = Find.Maps.IndexOf(map);
        SetField(thing, "mapIndexOrState", (sbyte)mapIndex);
        map.thingGrid.Register(thing);
        map.listerThings.Add(thing);
    }

    private static void MarkDestroyed(Thing thing)
    {
        SetField(thing, "mapIndexOrState", (sbyte)-2);
    }

    private static object CreateDialog(Building console, Pawn actor)
    {
        ConstructorInfo ctor = DialogType.GetConstructor(
            BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public,
            null, new[] { typeof(Building), typeof(Pawn) }, null);
        Assert(ctor != null, "Dialog_ShopMerchant constructor not found");
        return ctor.Invoke(new object[] { console, actor });
    }

    private static GameComponent_LifeSupportRecycling GetComp()
    {
        return (GameComponent_LifeSupportRecycling)InvokeStatic(RecycleType, "GetComponent", true);
    }

    private static int PendingGeneral(GameComponent_LifeSupportRecycling comp) => (int)GetProp(comp, "PendingGeneralKeys");
    private static int PendingGravship(GameComponent_LifeSupportRecycling comp) => (int)GetProp(comp, "PendingGravshipKeys");
    private static int RegisteredCount(GameComponent_LifeSupportRecycling comp) => (int)GetProp(comp, "RegisteredMapCount");
    private static bool IsReg(GameComponent_LifeSupportRecycling comp, int id) => (bool)InvokeInstance(comp, "IsRegistered", id);
    private static void TryReg(GameComponent_LifeSupportRecycling comp, int id) => InvokeInstance(comp, "TryRegister", id);
    private static void AddGravshipPending(GameComponent_LifeSupportRecycling comp, int count) => InvokeInstance(comp, "AddPendingGravshipKeys", count);

    private static HashSet<IntVec3> RectCells(int minX, int minZ, int maxX, int maxZ)
    {
        HashSet<IntVec3> cells = new HashSet<IntVec3>();
        for (int x = minX; x <= maxX; x++)
        {
            for (int z = minZ; z <= maxZ; z++)
            {
                cells.Add(new IntVec3(x, 0, z));
            }
        }
        return cells;
    }

    private static ushort nextDefIndex = 1;

    private static void RegisterDef(ThingDef def)
    {
        def.index = nextDefIndex++;
        def.shortHash = def.index;
        DefDatabase<ThingDef>.Add(def);
    }

    private static Dictionary<string, string> ReadKeyedXml(string path)
    {
        XDocument doc = XDocument.Load(path);
        return doc.Root.Elements().ToDictionary(e => e.Name.LocalName, e => e.Value);
    }

    // --- Harmony harness prefixes ---

    private static readonly List<string> LogErrors = new List<string>();

    private static bool LogErrorPrefix(string text)
    {
        string msg = text ?? "";
        // Headless .NET test process has no Unity render thread or ContentFinder asset bundle
        if (msg.Contains("from a different thread", StringComparison.Ordinal)
            || msg.Contains("off the main thread", StringComparison.Ordinal)
            || msg.Contains("Could not load Texture2D", StringComparison.Ordinal))
        {
            return false;
        }
        LogErrors.Add(msg + "\n" + Environment.StackTrace);
        return false;
    }

    private static bool ReturnTruePrefix(ref bool __result)
    {
        __result = true;
        return false;
    }

    private static bool ReturnFalsePrefix(ref bool __result)
    {
        __result = false;
        return false;
    }

    private static bool TradeDropSpotPrefix(Map map, ref IntVec3 __result)
    {
        tradeDropSpotCalls++;
        __result = (map == null || BlockedDropMaps.Contains(map)) ? IntVec3.Invalid : new IntVec3(10, 0, 10);
        return false;
    }

    private static bool TryFindDropSpotNearPrefix(IntVec3 center, Map map, ref IntVec3 result, ref bool __result)
    {
        if (map == null || BlockedDropMaps.Contains(map))
        {
            result = IntVec3.Invalid;
            __result = false;
            return false;
        }
        result = center.IsValid && center.InBounds(map) ? center : new IntVec3(10, 0, 10);
        __result = true;
        return false;
    }

    private static bool TryGetRandomCellWithPrefix(Predicate<IntVec3> validator, Map map, int maxTries, ref IntVec3 result, ref bool __result)
    {
        if (map == null || BlockedDropMaps.Contains(map))
        {
            result = IntVec3.Invalid;
            __result = false;
            return false;
        }
        IntVec3 candidate = new IntVec3(10, 0, 10);
        if (validator == null || validator(candidate))
        {
            result = candidate;
            __result = true;
        }
        else
        {
            result = IntVec3.Invalid;
            __result = false;
        }
        return false;
    }

    private static bool IsGoodDropSpotPrefix(IntVec3 c, Map map, ref bool __result)
    {
        __result = map != null && !BlockedDropMaps.Contains(map) && c.IsValid && c.InBounds(map);
        return false;
    }

    private static bool MakeDropPodAtPrefix(IntVec3 c, Map map, ActiveTransporterInfo info, Faction faction)
    {
        DropRecord rec = new DropRecord { Map = map, Spot = c };
        for (int i = 0; i < info.innerContainer.Count; i++)
        {
            rec.StackCounts.Add(info.innerContainer[i].stackCount);
        }
        Drops.Add(rec);
        return false;
    }

    private static bool ReceiveLetterPrefix(TaggedString label, TaggedString text)
    {
        Letters.Add(label.RawText + "|" + text.RawText);
        return false;
    }

    private static bool MessagePrefix(string text)
    {
        MessagesLog.Add(text);
        return false;
    }

    private static bool MakeThingPrefix(ThingDef def, ThingDef stuff, ref Thing __result)
    {
        ThingWithComps thing = (ThingWithComps)RuntimeHelpers.GetUninitializedObject(typeof(ThingWithComps));
        thing.def = def;
        thing.stackCount = 1;
        SetField(thing, "mapIndexOrState", (sbyte)-1);
        __result = thing;
        return false;
    }

    // --- Reflection helpers ---

    private static object InvokeStatic(Type type, string name, params object[] args)
    {
        MethodInfo m = type.GetMethod(name, BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
        Assert(m != null, $"Method {type.Name}.{name} not found");
        return m.Invoke(null, args);
    }

    private static object InvokeStaticOut(Type type, string name, object[] args)
    {
        MethodInfo m = type.GetMethod(name, BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
        Assert(m != null, $"Method {type.Name}.{name} not found");
        return m.Invoke(null, args);
    }

    private static object InvokeInstance(object target, string name, params object[] args)
    {
        MethodInfo m = target.GetType().GetMethod(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        Assert(m != null, $"Method {target.GetType().Name}.{name} not found");
        return m.Invoke(target, args);
    }

    private static object GetProp(object target, string name)
    {
        PropertyInfo p = target.GetType().GetProperty(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        Assert(p != null, $"Property {target.GetType().Name}.{name} not found");
        return p.GetValue(target);
    }

    private static object GetField(object target, string name)
    {
        FieldInfo f = FindField(target.GetType(), name);
        Assert(f != null, $"Field {target.GetType().Name}.{name} not found");
        return f.GetValue(target);
    }

    private static void SetField(object target, string name, object value)
    {
        FieldInfo f = FindField(target.GetType(), name);
        Assert(f != null, $"Field {target.GetType().Name}.{name} not found");
        f.SetValue(target, value);
    }

    private static void TrySetField(object target, string name, object value)
    {
        FieldInfo f = FindField(target.GetType(), name);
        if (f != null)
        {
            f.SetValue(target, value);
        }
    }

    private static void SetPropOrField(object target, string propName, string fieldName, object value)
    {
        PropertyInfo p = target.GetType().GetProperty(propName, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        if (p != null && p.CanWrite)
        {
            p.SetValue(target, value);
            return;
        }
        SetField(target, fieldName, value);
    }

    private static FieldInfo FindField(Type type, string name)
    {
        while (type != null)
        {
            FieldInfo f = type.GetField(name, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            if (f != null)
            {
                return f;
            }
            type = type.BaseType;
        }
        return null;
    }

    private static void Assert(bool cond, string message)
    {
        if (!cond)
        {
            throw new Exception("Assertion failed: " + message);
        }
    }

    private static void Pass(string message)
    {
        Console.WriteLine("PASS: " + message);
    }
}

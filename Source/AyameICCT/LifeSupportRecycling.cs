using System;
using System.Collections.Generic;
using HarmonyLib;
using RimWorld;
using RimWorld.Planet;
using Verse;

namespace AyameICCT
{
    internal enum RecycleRegisterFailure
    {
        None,
        Unavailable,
        AlreadyRegistered,
        NoEligibleUnits
    }

    public sealed class GameComponent_LifeSupportRecycling : GameComponent
    {
        private HashSet<int> registeredMapIds = new HashSet<int>();
        private int pendingGravshipKeys;
        private int pendingGeneralKeys;

        public GameComponent_LifeSupportRecycling(Game game)
        {
        }

        internal int PendingGravshipKeys => pendingGravshipKeys;

        internal int PendingGeneralKeys => pendingGeneralKeys;

        internal int RegisteredMapCount => registeredMapIds?.Count ?? 0;

        internal bool IsRegistered(int mapId)
        {
            return registeredMapIds != null && registeredMapIds.Contains(mapId);
        }

        internal bool TryRegister(int mapId)
        {
            registeredMapIds ??= new HashSet<int>();
            return registeredMapIds.Add(mapId);
        }

        internal bool TryConsumeRegistration(int mapId)
        {
            return registeredMapIds != null && registeredMapIds.Remove(mapId);
        }

        internal void AddPendingGravshipKeys(int count)
        {
            if (count > 0)
            {
                pendingGravshipKeys = checked(pendingGravshipKeys + count);
            }
        }

        internal void AddPendingGeneralKeys(int count)
        {
            if (count > 0)
            {
                pendingGeneralKeys = checked(pendingGeneralKeys + count);
            }
        }

        internal void PromoteGravshipKeysToGeneral()
        {
            if (pendingGravshipKeys > 0)
            {
                pendingGeneralKeys = checked(pendingGeneralKeys + pendingGravshipKeys);
                pendingGravshipKeys = 0;
            }
        }

        internal void ClearGeneralKeys() => pendingGeneralKeys = 0;

        internal void PruneStaleRegistrations(List<Map> activeMaps)
        {
            if (registeredMapIds == null || registeredMapIds.Count == 0)
            {
                return;
            }
            if (activeMaps == null || activeMaps.Count == 0)
            {
                registeredMapIds.Clear();
                return;
            }
            HashSet<int> alive = new HashSet<int>();
            for (int i = 0; i < activeMaps.Count; i++)
            {
                Map m = activeMaps[i];
                if (m != null && !m.Disposed)
                {
                    alive.Add(m.uniqueID);
                }
            }
            registeredMapIds.RemoveWhere(id => !alive.Contains(id));
        }

        public override void ExposeData()
        {
            Scribe_Collections.Look(ref registeredMapIds, "registeredMapIds", LookMode.Value);
            Scribe_Values.Look(ref pendingGravshipKeys, "pendingGravshipKeys", 0);
            Scribe_Values.Look(ref pendingGeneralKeys, "pendingGeneralKeys", 0);
            if (registeredMapIds == null)
            {
                registeredMapIds = new HashSet<int>();
            }
            if (pendingGravshipKeys < 0)
            {
                pendingGravshipKeys = 0;
            }
            if (pendingGeneralKeys < 0)
            {
                pendingGeneralKeys = 0;
            }
        }

        public override void LoadedGame()
        {
            base.LoadedGame();
            LifeSupportRecycling.HandleLoadedGame(this);
        }
    }

    internal static class LifeSupportRecycling
    {
        internal const string LifeSupportDefName = "LifeSupportUnit";

        private static int? gravshipAbandoningMapId;
        private static Map launchMap;
        private static HashSet<int> protectedUnitIds;

        internal static ThingDef LifeSupportDef
        {
            get
            {
                if (!ModsConfig.OdysseyActive)
                {
                    return null;
                }
                return ThingDefOf.LifeSupportUnit ?? DefDatabase<ThingDef>.GetNamed(LifeSupportDefName, false);
            }
        }

        internal static bool FeatureAvailable => LifeSupportDef != null && ShopPurchase.KeyOfferAvailable;

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(GravshipUtility), nameof(GravshipUtility.AbandonMap), new[] { typeof(Map) }),
                prefix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(AbandonMapPrefix)),
                finalizer: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(AbandonMapFinalizer)));
            harmony.Patch(AccessTools.Method(typeof(Game), nameof(Game.DeinitAndRemoveMap), new[] { typeof(Map), typeof(bool) }),
                prefix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(DeinitAndRemoveMapPrefix)));
            harmony.Patch(AccessTools.Method(typeof(Scenario), nameof(Scenario.PostGravshipLanded), new[] { typeof(Map) }),
                postfix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(PostGravshipLandedPostfix)));
            harmony.Patch(AccessTools.Method(typeof(GravshipUtility), nameof(GravshipUtility.GenerateGravship), new[] { typeof(Building_GravEngine) }),
                prefix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(GenerateGravshipPrefix)),
                finalizer: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(GenerateGravshipFinalizer)));
            harmony.Patch(AccessTools.Method(typeof(WorldComponent_GravshipController), "TakeoffEnded"),
                finalizer: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(ClearLaunchSnapshot)));
            harmony.Patch(AccessTools.Method(typeof(ShipJob_Unload), nameof(ShipJob_Unload.UnloadThingFromShuttle)),
                postfix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(ShuttleUnloadPostfix)));
            harmony.Patch(AccessTools.Method(typeof(ActiveTransporter), "PodOpen"),
                prefix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(PodOpenPrefix)),
                postfix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(PodOpenPostfix)));
            harmony.Patch(AccessTools.Method(typeof(CaravanEnterMapUtility), nameof(CaravanEnterMapUtility.Enter),
                    new[]
                    {
                        typeof(Caravan),
                        typeof(Map),
                        typeof(Func<Pawn, IntVec3>),
                        typeof(CaravanDropInventoryMode),
                        typeof(bool)
                    }),
                postfix: new HarmonyMethod(typeof(LifeSupportRecycling), nameof(CaravanEnteredMapPostfix)));
        }

        internal static GameComponent_LifeSupportRecycling GetComponent(bool createIfMissing = true)
        {
            Game game = Current.Game;
            if (game == null)
            {
                return null;
            }
            GameComponent_LifeSupportRecycling comp = game.GetComponent<GameComponent_LifeSupportRecycling>();
            if (comp == null && createIfMissing && game.components != null)
            {
                comp = new GameComponent_LifeSupportRecycling(game);
                game.components.Add(comp);
            }
            return comp;
        }

        internal static bool IsMapRegistered(Map map)
        {
            if (map == null)
            {
                return false;
            }
            GameComponent_LifeSupportRecycling comp = GetComponent(createIfMissing: false);
            return comp != null && comp.IsRegistered(map.uniqueID);
        }

        internal static bool HasEligibleUnits(Map map)
        {
            return CountEligibleUnits(map) > 0;
        }

        internal static int CountEligibleUnits(Map map)
        {
            if (!FeatureAvailable || map == null || map.Disposed || map.listerThings == null) return 0;
            var ships = CollectPlayerGravshipSubstructures(map);
            int count = 0;
            foreach (Thing unit in SpawnedUnits(map))
            {
                if (map == launchMap && gravshipAbandoningMapId == map.uniqueID
                    && protectedUnitIds != null && protectedUnitIds.Contains(unit.thingIDNumber))
                {
                    continue;
                }
                if (!IsOnAnyPlayerGravship(unit, ships)) count++;
            }
            return count;
        }

        private static IEnumerable<Thing> SpawnedUnits(Map map)
        {
            ThingDef def = LifeSupportDef;
            foreach (Thing unit in map.listerThings.ThingsOfDef(def))
            {
                if (unit.Spawned && !unit.Destroyed && unit.Map == map) yield return unit;
            }
            foreach (Thing thing in map.listerThings.ThingsInGroup(ThingRequestGroup.MinifiedThing))
            {
                if (thing is MinifiedThing box && box.Spawned && !box.Destroyed && box.Map == map
                    && box.InnerThing is Thing inner && !inner.Destroyed && inner.def == def)
                {
                    yield return box;
                }
            }
        }

        // GenerateGravship removes the engine before AbandonMap. Protect even over-capacity cells.
        private static void GenerateGravshipPrefix(Building_GravEngine engine)
        {
            ClearLaunchSnapshot();
            Map map = engine?.Map;
            if (!IsMapRegistered(map) || engine.Faction != Faction.OfPlayer || !FeatureAvailable) return;
            HashSet<IntVec3> connected = engine.AllConnectedSubstructureNoRegen;
            if (connected == null || connected.Count == 0) return;
            var cells = new List<HashSet<IntVec3>> { connected };
            var ids = new HashSet<int>();
            foreach (Thing unit in SpawnedUnits(map))
            {
                if (IsOnAnyPlayerGravship(unit, cells)) ids.Add(unit.thingIDNumber);
            }
            launchMap = map;
            protectedUnitIds = ids;
        }

        private static void GenerateGravshipFinalizer(Exception __exception, Gravship __result)
        {
            if (__exception != null || __result == null) ClearLaunchSnapshot();
        }

        private static void ClearLaunchSnapshot()
        {
            launchMap = null;
            protectedUnitIds = null;
        }

        internal static List<HashSet<IntVec3>> CollectPlayerGravshipSubstructures(Map map)
        {
            List<HashSet<IntVec3>> result = null;
            if (!ModsConfig.OdysseyActive || map == null || map.Disposed || map.listerThings == null)
            {
                return result;
            }
            ThingDef gravEngineDef = ThingDefOf.GravEngine;
            if (gravEngineDef == null)
            {
                return result;
            }
            List<Thing> engines = map.listerThings.ThingsOfDef(gravEngineDef);
            if (engines == null || engines.Count == 0)
            {
                return result;
            }
            Faction playerFaction = Faction.OfPlayer;
            for (int i = 0; i < engines.Count; i++)
            {
                Building_GravEngine engine = engines[i] as Building_GravEngine;
                if (engine == null || engine.Destroyed || !engine.Spawned || engine.Map != map)
                {
                    continue;
                }
                if (playerFaction != null && engine.Faction != playerFaction)
                {
                    continue;
                }
                HashSet<IntVec3> connected = engine.AllConnectedSubstructureNoRegen;
                if (connected != null && connected.Count > 0)
                {
                    result ??= new List<HashSet<IntVec3>>(1);
                    result.Add(connected);
                }
            }
            return result;
        }

        internal static bool IsOnAnyPlayerGravship(Thing thing, List<HashSet<IntVec3>> substructures)
        {
            if (thing == null || !thing.Spawned || substructures == null || substructures.Count == 0)
            {
                return false;
            }

            // Follow the supporting wall even for exterior attachments. Protect connected
            // deck beyond the engine's launch limit as well as the cells that actually move.
            if (thing.def?.building != null && thing.def.building.isAttachment)
            {
                Thing wall = GenConstruct.GetWallAttachedTo(thing);
                if (wall != null)
                {
                    IntVec3 wallPos = wall.Position;
                    for (int i = 0; i < substructures.Count; i++)
                    {
                        if (substructures[i].Contains(wallPos))
                        {
                            return true;
                        }
                    }
                    return false;
                }
            }

            CellRect rect = thing.OccupiedRect();
            for (int i = 0; i < substructures.Count; i++)
            {
                if (AllCellsIn(rect, substructures[i]))
                {
                    return true;
                }
            }
            return false;
        }

        private static bool AllCellsIn(CellRect rect, HashSet<IntVec3> cells)
        {
            foreach (IntVec3 cell in rect)
            {
                if (!cells.Contains(cell))
                {
                    return false;
                }
            }
            return true;
        }

        internal static bool TryRegisterMap(Map map, out RecycleRegisterFailure failure)
        {
            failure = RecycleRegisterFailure.None;
            if (!FeatureAvailable || map == null || map.Disposed)
            {
                failure = RecycleRegisterFailure.Unavailable;
                return false;
            }
            GameComponent_LifeSupportRecycling comp = GetComponent(createIfMissing: true);
            if (comp == null)
            {
                failure = RecycleRegisterFailure.Unavailable;
                return false;
            }
            if (comp.IsRegistered(map.uniqueID))
            {
                failure = RecycleRegisterFailure.AlreadyRegistered;
                return false;
            }
            if (!HasEligibleUnits(map))
            {
                failure = RecycleRegisterFailure.NoEligibleUnits;
                return false;
            }
            comp.TryRegister(map.uniqueID);
            return true;
        }

        internal static bool IsGravshipInTransit()
        {
            if (!ModsConfig.OdysseyActive)
            {
                return false;
            }
            if (Current.Game?.Gravship != null)
            {
                return true;
            }
            if (WorldComponent_GravshipController.CutsceneInProgress)
            {
                return true;
            }
            WorldComponent_GravshipController controller = Find.GravshipController;
            return controller != null && (controller.IsGravshipTravelling || controller.LandingAreaConfirmationInProgress);
        }

        internal static void OnMapAboutToBeRemoved(Map map)
        {
            if (map == null)
            {
                return;
            }
            GameComponent_LifeSupportRecycling comp = GetComponent(createIfMissing: false);
            if (comp == null || !comp.TryConsumeRegistration(map.uniqueID))
            {
                return;
            }

            int remaining = CountEligibleUnits(map);
            if (remaining <= 0)
            {
                NotifyMessage("AyameICCT_RecycleSettledNone".Translate(), MessageTypeDefOf.NeutralEvent);
                return;
            }

            bool isGravshipLaunch = gravshipAbandoningMapId == map.uniqueID;
            if (isGravshipLaunch)
            {
                comp.AddPendingGravshipKeys(remaining);
                NotifyMessage("AyameICCT_RecycleSettledPendingGravship".Translate(remaining), MessageTypeDefOf.PositiveEvent);
                return;
            }

            if (TryDeliverToHome(map, remaining)) return;

            comp.AddPendingGeneralKeys(remaining);
            NotifyMessage("AyameICCT_RecycleSettledPendingGeneral".Translate(remaining), MessageTypeDefOf.PositiveEvent);
        }

        internal static void OnGravshipLanded(Map map)
        {
            // A failed drop after landing must remain payable on any later arrival.
            GetComponent(false)?.PromoteGravshipKeysToGeneral();
            TryDeliverPendingToMap(map);
        }

        internal static void TryDeliverPendingForTerminal(Map map) => TryDeliverPendingToMap(map);

        internal static void HandleLoadedGame(GameComponent_LifeSupportRecycling comp)
        {
            if (comp == null)
            {
                return;
            }
            ClearLaunchSnapshot();
            gravshipAbandoningMapId = null;
            comp.PruneStaleRegistrations(Find.Maps);
            if (IsGravshipInTransit())
            {
                return;
            }
            comp.PromoteGravshipKeysToGeneral();
            if (comp.PendingGeneralKeys <= 0)
            {
                return;
            }
            if (TryDeliverToHome(null, comp.PendingGeneralKeys)) comp.ClearGeneralKeys();
        }

        private static void TryDeliverPendingToMap(Map map)
        {
            var comp = GetComponent(false);
            if (comp == null) return;
            if (!IsGravshipInTransit()) comp.PromoteGravshipKeysToGeneral();
            if (comp.PendingGeneralKeys <= 0 || map == null || map.Disposed
                || Current.ProgramState != ProgramState.Playing || !Find.Maps.Contains(map)
                || (!map.IsPlayerHome && map.mapPawns.FreeColonistsSpawnedCount == 0)) return;
            if (TryDropKeysAt(map, comp.PendingGeneralKeys, out _)) comp.ClearGeneralKeys();
        }

        private static bool TryDeliverToHome(Map exclude, int count)
        {
            Map current = Current.Game.CurrentMap;
            if (current != null && current != exclude && !current.Disposed && current.IsPlayerHome
                && TryDropKeysAt(current, count, out _)) return true;
            // Prefer occupied colonies. Select the spot only once per candidate.
            for (int pass = 0; pass < 2; pass++)
            {
                foreach (Map map in Find.Maps)
                {
                    if (map != current && map != exclude && !map.Disposed && map.IsPlayerHome
                        && (map.mapPawns.FreeColonistsSpawnedCount > 0) == (pass == 0)
                        && TryDropKeysAt(map, count, out _)) return true;
                }
            }
            return false;
        }

        internal static bool TryFindSafeDeliverySpot(Map map, out IntVec3 spot)
        {
            spot = IntVec3.Invalid;
            if (Current.ProgramState != ProgramState.Playing || map == null || map.Disposed
                || map.IsPocketMap || map.generatorDef?.isUnderground == true) return false;

            var buildings = map.listerBuildings.allBuildingsColonist;
            for (int pass = 0; pass < 3; pass++)
            {
                foreach (Building building in buildings)
                {
                    int priority = building.def.IsOrbitalTradeBeacon ? (map.roofGrid.Roofed(building.Position) ? 1 : 0)
                        : building.def.IsCommsConsole ? 1 : building is Building_GravEngine ? 2 : -1;
                    if (priority == pass && TryNear(building.Position, out spot)) return true;
                }
            }
            foreach (Pawn pawn in map.mapPawns.FreeColonistsSpawned)
            {
                if (pawn.Spawned && TryNear(pawn.Position, out spot)) return true;
            }
            spot = IntVec3.Invalid;
            bool isSpace = Find.WorldGrid != null && map.Tile.Valid && map.Tile.LayerDef?.isSpace == true;
            return !isSpace && CellFinderLoose.TryGetRandomCellWith(
                c => DropCellFinder.IsGoodDropSpot(c, map, allowFogged: false, canRoofPunch: false), map, 1000, out spot);

            bool TryNear(IntVec3 center, out IntVec3 result) => DropCellFinder.TryFindDropSpotNear(
                center, map, out result, allowFogged: false, canRoofPunch: false, mustBeReachableFromCenter: true);
        }

        internal static bool TryDropKeysAt(Map map, int count, out IntVec3 spot)
        {
            spot = IntVec3.Invalid;
            if (count <= 0 || map == null || map.Disposed)
            {
                return false;
            }
            ThingDef keyDef = ShopPurchase.KeyDef;
            if (!ShopPurchase.KeyOfferAvailable || keyDef == null)
            {
                return false;
            }
            if (!TryFindSafeDeliverySpot(map, out spot))
            {
                return false;
            }

            ActiveTransporterInfo info = new ActiveTransporterInfo
            {
                openDelay = ShopPurchase.PodOpenDelay,
                leaveSlag = false
            };
            if (!ShopPurchase.TryPrepareGoods(info, keyDef, count))
            {
                info.innerContainer.ClearAndDestroyContents();
                return false;
            }

            DropPodUtility.MakeDropPodAt(spot, map, info, faction: null);
            NotifyDelivery(map, spot, count);
            return true;
        }

        private static void NotifyDelivery(Map map, IntVec3 spot, int count)
        {
            TaggedString label = "AyameICCT_RecycleDeliveredLetterLabel".Translate();
            TaggedString text = "AyameICCT_RecycleDeliveredLetterText".Translate(count);
            LookTargets target = new LookTargets(spot, map);
            if (Find.LetterStack != null)
            {
                Find.LetterStack.ReceiveLetter(label, text, LetterDefOf.PositiveEvent, target);
            }
            else
            {
                NotifyMessage(text, MessageTypeDefOf.PositiveEvent, target);
            }
        }

        private static void NotifyMessage(TaggedString text, MessageTypeDef type, LookTargets target = null)
        {
            if (Current.ProgramState == ProgramState.Playing)
            {
                Messages.Message(text, target ?? LookTargets.Invalid, type, historical: false);
            }
        }

        private static void AbandonMapPrefix(Map map)
        {
            gravshipAbandoningMapId = map?.uniqueID;
        }

        private static Exception AbandonMapFinalizer(Exception __exception)
        {
            gravshipAbandoningMapId = null;
            ClearLaunchSnapshot();
            return __exception;
        }

        private static void DeinitAndRemoveMapPrefix(Map map)
        {
            OnMapAboutToBeRemoved(map);
        }

        private static void PostGravshipLandedPostfix(Map map)
        {
            OnGravshipLanded(map);
        }

        private static void CaravanEnteredMapPostfix(Caravan caravan, Map map)
        {
            if (caravan != null && caravan.IsPlayerControlled) TryDeliverPendingToMap(map);
        }

        private static void ShuttleUnloadPostfix(Thing thingToDrop)
        {
            if (thingToDrop is Pawn pawn && pawn.Spawned && pawn.IsColonist) TryDeliverPendingToMap(pawn.Map);
        }

        private static void PodOpenPrefix(ActiveTransporter __instance, out List<Pawn> __state)
        {
            __state = null;
            var comp = GetComponent(false);
            if (comp == null || (comp.PendingGeneralKeys <= 0 && comp.PendingGravshipKeys <= 0)) return;
            var contents = __instance.Contents?.innerContainer;
            if (contents == null) return;
            for (int i = 0; i < contents.Count; i++)
            {
                if (contents[i] is Pawn pawn && pawn.IsColonist) (__state ??= new List<Pawn>()).Add(pawn);
            }
        }

        private static void PodOpenPostfix(List<Pawn> __state)
        {
            if (__state == null) return;
            foreach (Pawn pawn in __state)
            {
                if (!pawn.Spawned || !pawn.IsColonist) continue;
                TryDeliverPendingToMap(pawn.Map);
                return;
            }
        }
    }
}

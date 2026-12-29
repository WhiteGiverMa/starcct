using System;
using System.Collections.Generic;
using System.Linq;
using RimWorld;
using RimWorld.Planet;
using Verse;

namespace AyameICCT;

public sealed class TacticalOrder : IExposable
{
    public Pawn owner;
    public int group;
    public Map map;
    public IntVec3 anchor = IntVec3.Invalid;
    public Pawn pivot;

    public void ExposeData()
    {
        Scribe_References.Look(ref owner, "owner");
        Scribe_Values.Look(ref group, "group");
        Scribe_References.Look(ref map, "map");
        Scribe_Values.Look(ref anchor, "anchor", IntVec3.Invalid);
        Scribe_References.Look(ref pivot, "pivot");
    }
}

public sealed class WorldComponent_TacticalMesh : WorldComponent
{
    private Pawn controller;
    private bool externalController;

    public WorldComponent_TacticalMesh(World world) : base(world) { }

    internal Pawn Controller => controller;
    internal void SetController(Pawn pawn) => controller = pawn;

    public override void ExposeData()
    {
        GameComponent_TacticalMesh mesh = GameComponent_TacticalMesh.Mesh;
        if (Scribe.mode == LoadSaveMode.Saving)
        {
            controller = mesh?.RawController;
            externalController = controller != null && (controller.Spawned || controller.IsWorldPawn());
        }
        Scribe_Values.Look(ref externalController, "externalController");
        if (externalController) Scribe_References.Look(ref controller, "controller");
        else Scribe_Deep.Look(ref controller, "controller");
        if (Scribe.mode != LoadSaveMode.Saving && controller != null)
            mesh?.AdoptController(controller);
    }
}

public sealed class GameComponent_TacticalMesh : GameComponent
{
    internal static GameComponent_TacticalMesh Mesh => Current.Game?.GetComponent<GameComponent_TacticalMesh>();
    private Pawn dummyPawn;
    private bool externalController;
    private bool legacyHasController;
    private readonly List<ThingComp> deferredLegacyComps = new();
    private List<TacticalOrder> orders = new();
    private readonly List<Thing> stations = new();
    private readonly List<CompTacticalBandNode> bandNodes = new();
    private readonly HashSet<Pawn> overflow = new();
    private readonly Dictionary<(MechanitorControlGroup, Map), IntVec3> rallyCells = new();
    private int bandNodeBandwidth;
    private int rigs;
    private bool dirty;
    internal Pawn RawController => dummyPawn;
    internal void AdoptController(Pawn pawn) => dummyPawn = pawn;
    internal void Invalidate() => dirty = true;
    internal int Bandwidth => stations.Count * 12 + bandNodeBandwidth + rigs * 4;
    internal int Groups => Math.Clamp(stations.Count * 2, 2, 10);
    internal static bool IsController(Pawn pawn) => pawn != null && Mesh?.dummyPawn == pawn;
    internal static bool IsOffline(Pawn pawn) => Mesh?.overflow.Contains(pawn) == true && IsController(pawn.GetOverseer());
    internal static bool HasRig(Pawn pawn) => pawn?.apparel?.WornApparel.Any(a => a.def.defName == "AyameICCT_Apparel_TacticalCommsRig") == true;
    internal static bool Relay(Pawn pawn) => pawn.Faction == Faction.OfPlayer && !pawn.Dead &&
        HasRig(pawn) && !MechanitorUtility.IsMechanitor(pawn) && !IsController(pawn);

    public GameComponent_TacticalMesh(Game game) { }

    public override void ExposeData()
    {
        // Persist controller in WorldComponent_TacticalMesh (loaded after World & FactionManager) so Pawn
        // comps like ImprovedWorkbenches.CompPawnOriginalMap see a resolved Faction during LoadingVars.
        // For pre-migration saves that still have <controller> under GameComponent, read and migrate it
        // while deferring CompPawnOriginalMap past ResolvingCrossRefs to suppress the mismatched /OriginMap error.
        if (Scribe.mode == LoadSaveMode.LoadingVars)
            legacyHasController = Scribe.loader.curXmlParent?["controller"] != null;

        if (Scribe.mode != LoadSaveMode.Saving && legacyHasController)
        {
            Scribe_Values.Look(ref externalController, "externalController");
            if (externalController) Scribe_References.Look(ref dummyPawn, "controller");
            else Scribe_Deep.Look(ref dummyPawn, "controller");

            if (Scribe.mode == LoadSaveMode.LoadingVars && !externalController && dummyPawn?.AllComps is { } comps)
            {
                for (int i = comps.Count - 1; i >= 0; i--)
                {
                    if (comps[i].GetType().FullName == "ImprovedWorkbenches.CompPawnOriginalMap")
                    {
                        deferredLegacyComps.Add(comps[i]);
                        comps.RemoveAt(i);
                    }
                }
            }
        }

        Scribe_Collections.Look(ref orders, "orders", LookMode.Deep);
        orders ??= new();
    }

    public override void FinalizeInit()
    {
        if (deferredLegacyComps.Count > 0)
        {
            dummyPawn?.AllComps?.AddRange(deferredLegacyComps);
            deferredLegacyComps.Clear();
        }
        legacyHasController = false;
        if (!ModsConfig.BiotechActive) return;
        var worldMesh = Find.World?.GetComponent<WorldComponent_TacticalMesh>();
        if (dummyPawn == null && worldMesh?.Controller != null)
            dummyPawn = worldMesh.Controller;
        if (dummyPawn != null)
        {
            if (dummyPawn.Spawned) dummyPawn.DeSpawn();
            if (dummyPawn.IsWorldPawn()) Find.WorldPawns.RemovePawn(dummyPawn);
            dummyPawn.Name = new NameSingle("ICCT_MeshName".Translate());
            worldMesh?.SetController(dummyPawn);
        }
        orders.RemoveAll(o => o.owner == null || o.owner.Dead);
        Refresh();
    }

    internal Pawn Controller
    {
        get
        {
            if (dummyPawn == null && Find.World?.GetComponent<WorldComponent_TacticalMesh>() is { Controller: { } saved })
                dummyPawn = saved;
            if (dummyPawn == null)
            {
                dummyPawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist,
                    Faction.OfPlayer, forceGenerateNewPawn: true, canGeneratePawnRelations: false,
                    allowPregnant: false, allowAddictions: false, forceNoGear: true, fixedBiologicalAge: 25));
                dummyPawn.Name = new NameSingle("ICCT_MeshName".Translate());
                dummyPawn.relations.hidePawnRelations = true;
                dummyPawn.health.AddHediff(HediffDefOf.MechlinkImplant, dummyPawn.health.hediffSet.GetBrain());
                dummyPawn.mechanitor ??= new Pawn_MechanitorTracker(dummyPawn);
                SyncGroups(dummyPawn.mechanitor);
                Find.World?.GetComponent<WorldComponent_TacticalMesh>()?.SetController(dummyPawn);
            }
            return dummyPawn;
        }
    }

    internal TacticalOrder Order(MechanitorControlGroup group, bool create = false)
    {
        TacticalOrder order = orders.Find(o => o.owner == group.Tracker.Pawn && o.group == group.Index);
        if (order == null && create)
        {
            order = new TacticalOrder { owner = group.Tracker.Pawn, group = group.Index };
            orders.Add(order);
        }
        return order;
    }

    internal IntVec3 Anchor(Pawn mech, MechanitorControlGroup group, bool escort)
    {
        TacticalOrder order = Order(group);
        if (escort && order?.pivot is { Spawned: true, Dead: false } pivot &&
            pivot.Map == mech.Map && pivot.Faction == Faction.OfPlayer) return pivot.Position;
        if (!escort && order?.map == mech.Map && order.anchor.InBounds(mech.Map)) return order.anchor;
        Thing nearest = stations.Where(t => t.Spawned && t.Map == mech.Map && t.TryGetComp<CompPowerTrader>().PowerOn)
            .MinBy(t => t.Position.DistanceToSquared(mech.Position));
        Pawn owner = group.Tracker.Pawn;
        var key = (group, mech.Map);
        if (nearest != null) return rallyCells[key] = nearest.InteractionCell;
        CompTacticalBandNode nearestNode = bandNodes
            .Where(n => n.Active && n.parent.Spawned && n.parent.Map == mech.Map)
            .MinBy(n => n.parent.Position.DistanceToSquared(mech.Position));
        if (nearestNode != null) return rallyCells[key] = nearestNode.parent.Position;
        if (owner.Spawned && owner.Map == mech.Map) return rallyCells[key] = owner.Position;
        // A group with no station or local overseer must not move its own leash forward each decision.
        if (!rallyCells.TryGetValue(key, out var cell)) rallyCells[key] = cell = mech.Position;
        return cell;
    }

    private void PruneOrders()
    {
        orders.RemoveAll(o => o.owner == null || o.owner.Dead || o.owner.Destroyed);
        foreach (var order in orders)
        {
            if (order.map != null && !Find.Maps.Contains(order.map)) order.map = null;
            if (order.pivot is { Dead: true } or { Destroyed: true }) order.pivot = null;
        }
        foreach (var key in rallyCells.Keys.Where(k => !Find.Maps.Contains(k.Item2) ||
            k.Item1.Tracker.Pawn.Dead || k.Item1.Index == 0).ToList()) rallyCells.Remove(key);
    }

    public override void GameComponentTick()
    {
        if (!ModsConfig.BiotechActive) return;
        bool pulse = Find.TickManager.TicksGame % 60 == 0;
        if (!pulse && !dirty) return;
        Refresh();
        if (Find.TickManager.TicksGame % 600 != 0) return;
        PruneOrders();
        if (dummyPawn == null) return;
        foreach (Pawn mech in dummyPawn.mechanitor.ControlledPawns)
        {
            if (!mech.Spawned || mech.Dead) continue;
            if (MechRepairUtility.CanRepair(mech)
                && stations.Any(t => t.Map == mech.Map && t.Position.InHorDistOf(mech.Position, 6f)))
                MechRepairUtility.RepairTick(mech);
        }
    }

    internal void Refresh()
    {
        dirty = false;
        stations.Clear();
        bandNodes.Clear();
        bandNodeBandwidth = 0;
        ThingDef bench = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_TacticalCommandBench");
        ThingDef floorNode = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_TacticalBandNode");
        ThingDef wallNode = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_WallTacticalBandNode");
        bool hasNode = false;
        foreach (Map map in Find.Maps)
        {
            if (bench != null)
            {
                foreach (Thing t in map.listerThings.ThingsOfDef(bench))
                {
                    if (t.Faction != Faction.OfPlayer) continue;
                    hasNode = true;
                    if (t.TryGetComp<CompPowerTrader>()?.PowerOn == true) stations.Add(t);
                }
            }
            CollectBandNodes(map, floorNode, ref hasNode);
            CollectBandNodes(map, wallNode, ref hasNode);
        }
        rigs = PawnsFinder.AllMapsCaravansAndTravellingTransporters_Alive_OfPlayerFaction
            .Count(p => (p.Spawned || p.IsCaravanMember()) && Relay(p));
        if (dummyPawn == null && !hasNode && rigs == 0) return;
        Pawn_MechanitorTracker tracker = Controller.mechanitor;
        SyncGroups(tracker);
        UpdateControl(tracker);
    }

    private void CollectBandNodes(Map map, ThingDef def, ref bool hasNode)
    {
        if (def == null) return;
        foreach (Thing t in map.listerThings.ThingsOfDef(def))
        {
            if (t.Faction != Faction.OfPlayer) continue;
            hasNode = true;
            if (t.TryGetComp<CompTacticalBandNode>() is { Active: true } node)
            {
                bandNodes.Add(node);
                bandNodeBandwidth += node.Bandwidth;
            }
        }
    }

    // A populated group retains its index across a power cut. Trim only empty trailing groups once playing.
    internal void SyncGroups(Pawn_MechanitorTracker tracker)
    {
        List<MechanitorControlGroup> groups = tracker.controlGroups;
        while (groups.Count < Groups) groups.Add(new MechanitorControlGroup(tracker));
        if (Scribe.mode != LoadSaveMode.Inactive) return;
        while (groups.Count > Groups && groups[^1].AssignedMechs.Count == 0) groups.RemoveAt(groups.Count - 1);
    }

    internal void UpdateControl(Pawn_MechanitorTracker tracker)
    {
        // Keep all subjects in ControlledPawns so vanilla work, recharge and feral checks see the same relation.
        List<Pawn> controlled = tracker.ControlledPawns;
        controlled.Clear();
        controlled.AddRange(tracker.OverseenPawns);
        controlled.Sort((a, b) => a.thingIDNumber.CompareTo(b.thingIDNumber));
        float used = 0;
        overflow.Clear();
        foreach (Pawn p in controlled)
        {
            used += p.GetStatValue(StatDefOf.BandwidthCost);
            if (used <= Bandwidth) continue;
            overflow.Add(p);
            if (p.Drafted) p.drafter.Drafted = false;
        }
    }

    internal void Transfer(Pawn mech, Pawn to)
    {
        Pawn old = mech.GetOverseer();
        if (old == to || mech.Dead || mech.Faction != Faction.OfPlayer || !CanAccept(mech, to)) return;
        old?.relations.TryRemoveDirectRelation(PawnRelationDefOf.Overseer, mech);
        old?.mechanitor?.Notify_BandwidthChanged();
        // PawnRelationWorker_Overseer assigns the first control group on creation.
        to.relations.AddDirectRelation(PawnRelationDefOf.Overseer, mech);
        to.mechanitor.Notify_BandwidthChanged();
        mech.Notify_DisabledWorkTypesChanged();
        mech.workSettings?.EnableAndInitializeIfNotAlreadyInitialized();
        if (mech.Spawned && !mech.Drafted && !mech.Downed) mech.jobs.CheckForJobOverride();
    }

    internal static bool CanAccept(Pawn mech, Pawn to) => IsController(to) ||
        (!to.Dead && MechanitorUtility.IsMechanitor(to) && to.mechanitor.UsedBandwidth +
            mech.GetStatValue(StatDefOf.BandwidthCost) <= to.mechanitor.TotalBandwidth);

    internal string Summary
    {
        get
        {
            if (dirty && Scribe.mode == LoadSaveMode.Inactive) Refresh();
            return "ICCT_MeshStatus".Translate(dummyPawn?.mechanitor?.UsedBandwidthFromSubjects ?? 0,
                Bandwidth, stations.Count + bandNodes.Count + rigs, Groups);
        }
    }
    internal IEnumerable<Gizmo> Controls()
    {
        if (dirty && Scribe.mode == LoadSaveMode.Inactive) Refresh();
        if (dummyPawn == null) yield break;
        foreach (var group in dummyPawn.mechanitor.controlGroups)
            if (group.Index <= Groups || group.AssignedMechs.Count > 0)
                yield return new MeshGroupGizmo(group);
        foreach (var command in TacticalCommands.Orders(dummyPawn.mechanitor)) yield return command;
    }
}

internal sealed class MeshGroupGizmo(MechanitorControlGroup group) : MechanitorControlGroupGizmo(group)
{
    public override bool Visible => true;
}

public sealed class CompMeshRelay : ThingComp
{
    public override void Notify_Equipped(Pawn pawn) => GameComponent_TacticalMesh.Mesh?.Invalidate();
    public override void Notify_Unequipped(Pawn pawn) => GameComponent_TacticalMesh.Mesh?.Invalidate();
}

public sealed class CompTacticalCommandNode : ThingComp
{
    public override void PostSpawnSetup(bool respawningAfterLoad) => GameComponent_TacticalMesh.Mesh?.Invalidate();

    public override void ReceiveCompSignal(string signal)
    {
        if (signal is CompPowerTrader.PowerTurnedOnSignal or CompPowerTrader.PowerTurnedOffSignal)
            GameComponent_TacticalMesh.Mesh?.Invalidate();
    }

    public override void PostDeSpawn(Map map, DestroyMode mode = DestroyMode.Vanish) =>
        GameComponent_TacticalMesh.Mesh?.Invalidate();

    public override string CompInspectStringExtra() => parent.Faction == Faction.OfPlayer ?
        GameComponent_TacticalMesh.Mesh.Summary : null;
    public override IEnumerable<Gizmo> CompGetGizmosExtra() => parent.Faction == Faction.OfPlayer ?
        GameComponent_TacticalMesh.Mesh.Controls() : Enumerable.Empty<Gizmo>();
}

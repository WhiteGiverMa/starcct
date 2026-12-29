using System;
using System.Collections.Generic;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.Sound;

namespace AyameICCT;

[HarmonyPatch]
internal static class NewEnergyCharging
{
    private static ThingDef dogDef;
    private static ThingDef soldierDef;
    private static ThingDef pikemanDef;
    private static ThingDef captainDef;
    private static ThingDef chargerDef;
    private static JobDef chargeJobDef;

    internal static ThingDef ChargerDef => chargerDef ??= DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_NewEnergyCharger");
    internal static JobDef ChargeJobDef => chargeJobDef ??= DefDatabase<JobDef>.GetNamedSilentFail("AyameICCT_NewEnergyCharge");

    internal static void ResetCache()
    {
        dogDef = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_Mech_RoboDog");
        soldierDef = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_Mech_HumanoidSoldier");
        pikemanDef = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_Mech_IndustrialPikeman");
        captainDef = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_Mech_Captain");
        chargerDef = DefDatabase<ThingDef>.GetNamedSilentFail("AyameICCT_NewEnergyCharger");
        chargeJobDef = DefDatabase<JobDef>.GetNamedSilentFail("AyameICCT_NewEnergyCharge");
    }

    internal static bool Compatible(Def race)
    {
        if (race == null) return false;
        if (dogDef == null) ResetCache();
        if (dogDef != null)
            return ReferenceEquals(race, dogDef) || ReferenceEquals(race, soldierDef)
                || ReferenceEquals(race, pikemanDef) || ReferenceEquals(race, captainDef);
        return race.defName is "AyameICCT_Mech_RoboDog" or "AyameICCT_Mech_HumanoidSoldier"
            or "AyameICCT_Mech_IndustrialPikeman" or "AyameICCT_Mech_Captain";
    }

    // Vanilla currentCharger can only reference a single-occupant Building_MechCharger.
    [HarmonyPostfix, HarmonyPatch(typeof(RestUtility), nameof(RestUtility.IsCharging))]
    private static void Charging(Pawn p, ref bool __result)
    {
        if (__result) return;
        if (p?.jobs?.curDriver is JobDriver_NewEnergyCharge { Connected: true }) __result = true;
    }

    [HarmonyPostfix, HarmonyPatch(typeof(Need_MechEnergy), "get_FallPerDay")]
    private static void Consumption(Pawn ___pawn, ref float __result)
    {
        if (__result <= 0f) return;
        if (___pawn?.jobs?.curDriver is JobDriver_NewEnergyCharge { Connected: true }) __result = 0f;
    }
}

public sealed class StatPart_NewEnergyWaste : StatPart
{
    public override void TransformValue(StatRequest req, ref float val)
    {
        if (val != 0f && NewEnergyCharging.Compatible(req.Def)) val = 0f;
    }

    public override string ExplanationPart(StatRequest req) => NewEnergyCharging.Compatible(req.Def)
        ? "ICCT_NewEnergyWaste".Translate().Resolve() : null;
}

public sealed class Building_NewEnergyCharger : Building
{
    private const float MinWireExtension = 0.32f;
    private static Material sharedWiresMat;

    private CompPowerTrader powerComp;
    private CompFlickable flickComp;
    private CompBreakdownable breakdownComp;
    private CompForbiddable forbidComp;

    // Active charging drivers register directly so idle chargers do zero grid scans in DrawAt / Tick.
    private readonly List<JobDriver_NewEnergyCharge> activeDrivers = new(8);

    internal bool Online => Spawned && Faction == Faction.OfPlayer
        && powerComp is { PowerOn: true, PowerNet: not null }
        && (flickComp == null || flickComp.SwitchIsOn)
        && (breakdownComp == null || !breakdownComp.BrokenDown);

    public override void SpawnSetup(Map map, bool respawningAfterLoad)
    {
        base.SpawnSetup(map, respawningAfterLoad);
        powerComp = GetComp<CompPowerTrader>();
        flickComp = GetComp<CompFlickable>();
        breakdownComp = GetComp<CompBreakdownable>();
        forbidComp = GetComp<CompForbiddable>();
        if (respawningAfterLoad) RebuildConnectionsFromAdjacentCells();
    }

    public override void DeSpawn(DestroyMode mode = DestroyMode.Vanish)
    {
        activeDrivers.Clear();
        base.DeSpawn(mode);
    }

    internal void Register(JobDriver_NewEnergyCharge driver)
    {
        if (driver != null && !activeDrivers.Contains(driver))
            activeDrivers.Add(driver);
    }

    internal void Unregister(JobDriver_NewEnergyCharge driver)
    {
        if (driver != null)
            activeDrivers.Remove(driver);
    }

    private void RebuildConnectionsFromAdjacentCells()
    {
        activeDrivers.Clear();
        if (!Spawned || Map == null) return;
        IntVec3 pos = Position;
        Map map = Map;
        IntVec3[] adj = GenAdj.AdjacentCells;
        for (int i = 0; i < adj.Length; i++)
        {
            IntVec3 cell = pos + adj[i];
            if (!cell.InBounds(map)) continue;
            List<Thing> things = cell.GetThingList(map);
            for (int j = 0; j < things.Count; j++)
            {
                if (things[j] is Pawn mech
                    && mech.jobs?.curDriver is JobDriver_NewEnergyCharge { Connected: true } driver
                    && driver.IsConnectedTo(this, cell)
                    && !activeDrivers.Contains(driver))
                {
                    activeDrivers.Add(driver);
                }
            }
        }
    }

    internal bool Available(Pawn pawn) => Online && pawn.Map == Map
        && (forbidComp == null || !forbidComp.Forbidden)
        && !this.IsForbidden(pawn);

    internal bool ValidCellFast(IntVec3 cell)
    {
        Map map = Map;
        return (uint)(cell.x - Position.x + 1) <= 2u && (uint)(cell.z - Position.z + 1) <= 2u
            && cell != Position && cell.InBounds(map) && cell.Standable(map);
    }

    internal bool ValidCell(IntVec3 cell, Pawn pawn) => ValidCellFast(cell)
        && !cell.IsForbidden(pawn) && !cell.ContainsStaticFire(Map);

    internal IntVec3 FindSlot(Pawn pawn, int bestDistance = int.MaxValue, bool forced = false)
    {
        if (!Available(pawn)) return IntVec3.Invalid;

        // Lower-bound pruning: if even the closest possible adjacent cell cannot beat bestDistance, skip all 8 path checks.
        int dx = Math.Max(0, Math.Abs(pawn.Position.x - Position.x) - 1);
        int dz = Math.Max(0, Math.Abs(pawn.Position.z - Position.z) - 1);
        if (dx * dx + dz * dz >= bestDistance) return IntVec3.Invalid;

        Map map = Map;
        Danger danger = forced ? Danger.Deadly : Danger.Some;
        IntVec3 pos = Position;
        IntVec3 pawnPos = pawn.Position;

        // Stack-allocated sort of at most 8 candidate cells by squared distance so CanReserveAndReach runs once in the common case.
        Span<IntVec3> candidates = stackalloc IntVec3[8];
        Span<int> dists = stackalloc int[8];
        int count = 0;

        IntVec3[] adj = GenAdj.AdjacentCells;
        for (int i = 0; i < adj.Length; i++)
        {
            IntVec3 cell = pos + adj[i];
            int dist = pawnPos.DistanceToSquared(cell);
            if (dist >= bestDistance || !cell.InBounds(map) || !cell.Standable(map)) continue;
            if (cell.GetFirstPawn(map) is Pawn occupant && occupant != pawn) continue;
            if (cell.IsForbidden(pawn) || cell.ContainsStaticFire(map)) continue;

            int insert = count;
            while (insert > 0 && dists[insert - 1] > dist)
            {
                dists[insert] = dists[insert - 1];
                candidates[insert] = candidates[insert - 1];
                insert--;
            }
            dists[insert] = dist;
            candidates[insert] = cell;
            count++;
        }

        for (int i = 0; i < count; i++)
        {
            if (pawn.CanReserveAndReach(candidates[i], PathEndMode.OnCell, danger, ignoreOtherReservations: forced))
                return candidates[i];
        }
        return IntVec3.Invalid;
    }

    internal Job ChargeJob(IntVec3 cell) => JobMaker.MakeJob(NewEnergyCharging.ChargeJobDef, this, cell);

    private int PruneAndCountActive(bool draw)
    {
        if (activeDrivers.Count == 0 || !Online) return 0;
        Material mat = null;
        Vector3 hub = default;
        float wireY = 0f;
        if (draw)
        {
            mat = sharedWiresMat ??= MaterialPool.MatFrom("Other/BundledWires", ShaderDatabase.Transparent, Color.white);
            hub = DrawPos;
            wireY = AltitudeLayer.BuildingOnTop.AltitudeFor();
            hub.y = wireY;
        }

        int count = 0;
        for (int i = activeDrivers.Count - 1; i >= 0; i--)
        {
            JobDriver_NewEnergyCharge driver = activeDrivers[i];
            Pawn mech = driver?.pawn;
            if (driver == null || !driver.Connected || mech == null || !mech.Spawned || mech.Map != Map
                || mech.jobs?.curDriver != driver || !driver.IsConnectedTo(this, mech.Position))
            {
                activeDrivers.RemoveAt(i);
                continue;
            }
            count++;
            if (!draw) continue;

            Vector3 target = mech.DrawPos;
            target.y = wireY;
            float t = EaseInOutQuart(driver.WireProgress);
            Vector3 tip = Vector3.Lerp(hub, target, Mathf.Lerp(MinWireExtension, 1f, t));
            tip.y = wireY;
            GenDraw.DrawLineBetween(hub, tip, mat, 1f);
        }
        return count;
    }

    private static float EaseInOutQuart(float val) => val < 0.5f
        ? 8f * val * val * val * val
        : 1f - Mathf.Pow(-2f * val + 2f, 4f) * 0.5f;

    protected override void DrawAt(Vector3 drawLoc, bool flip = false)
    {
        base.DrawAt(drawLoc, flip);
        if (activeDrivers.Count > 0) PruneAndCountActive(draw: true);
    }

    public override string GetInspectString()
    {
        string info = base.GetInspectString();
        string status = Online ? "ICCT_ChargingCount".Translate(PruneAndCountActive(draw: false)) : "ICCT_ChargerOffline".Translate();
        return info.NullOrEmpty() ? status : info + "\n" + status;
    }
}

public sealed class JobGiver_NewEnergyCharge : JobGiver_GetEnergy_Charger
{
    protected override Job TryGiveJob(Pawn pawn)
    {
        if (!NewEnergyCharging.Compatible(pawn.def) || pawn.Drafted || pawn.Downed || pawn.InMentalState)
            return null;
        if (pawn.jobs.curDriver is JobDriver_NewEnergyCharge or JobDriver_MechCharge)
            return pawn.CurJob;

        MechanitorControlGroup group = pawn.GetMechControlGroup();
        MechWorkModeDef mode = group?.WorkMode;
        if (mode == MechWorkModeDefOf.SelfShutdown)
            return null;
        // Do not abandon active close-quarters combat unless explicitly set to Recharge mode.
        if (mode != MechWorkModeDefOf.Recharge && pawn.mindState?.anyCloseHostilesRecently == true)
            return null;
        if (!ShouldAutoRecharge(pawn))
            return null;

        ThingDef def = NewEnergyCharging.ChargerDef;
        List<Thing> chargers = def != null ? pawn.Map.listerThings.ThingsOfDef(def) : null;
        if (chargers == null || chargers.Count == 0)
            return base.TryGiveJob(pawn);

        Building_NewEnergyCharger best = null;
        IntVec3 slot = IntVec3.Invalid;
        int bestDist = int.MaxValue;
        for (int i = 0; i < chargers.Count; i++)
        {
            if (chargers[i] is not Building_NewEnergyCharger charger) continue;
            IntVec3 candidate = charger.FindSlot(pawn, bestDist);
            if (!candidate.IsValid) continue;
            best = charger;
            slot = candidate;
            bestDist = pawn.Position.DistanceToSquared(candidate);
        }
        return best != null ? best.ChargeJob(slot) : base.TryGiveJob(pawn);
    }
}

public sealed class JobDriver_NewEnergyCharge : JobDriver
{
    private const int TicksToExtendWire = 70;
    private const float ChargePerTick = Building_MechCharger.ChargePerDay / GenDate.TicksPerDay;

    private bool connected;
    private int wireTicks;

    internal bool Connected => connected;
    internal float WireProgress => wireTicks >= TicksToExtendWire ? 1f : (float)wireTicks / TicksToExtendWire;
    private Building_NewEnergyCharger Charger => job.targetA.Thing as Building_NewEnergyCharger;
    private IntVec3 Slot => job.targetB.Cell;

    internal bool IsConnectedTo(Building_NewEnergyCharger charger, IntVec3 cell) =>
        connected && job?.targetA.Thing == charger && job.targetB.Cell == cell;

    private bool ValidFast
    {
        get
        {
            Building_NewEnergyCharger charger = Charger;
            return charger != null && charger.Online && !pawn.Drafted && !pawn.Downed && !pawn.InMentalState
                && pawn.IsColonyMechPlayerControlled && pawn.needs?.energy != null;
        }
    }

    private bool ValidFull => ValidFast && NewEnergyCharging.Compatible(pawn.def)
        && Charger.Available(pawn) && Charger.ValidCell(Slot, pawn);

    public override void ExposeData()
    {
        base.ExposeData();
        Scribe_Values.Look(ref connected, "connected");
        Scribe_Values.Look(ref wireTicks, "wireTicks", TicksToExtendWire);
        if (Scribe.mode == LoadSaveMode.PostLoadInit && connected)
            Charger?.Register(this);
    }

    public override bool TryMakePreToilReservations(bool errorOnFailed) => ValidFull
        && (pawn.Map.reservationManager.ReservedBy(Slot, pawn, job)
            || pawn.Reserve(Slot, job, errorOnFailed: errorOnFailed));

    protected override IEnumerable<Toil> MakeNewToils()
    {
        this.FailOn(() => !ValidFast || (pawn.IsHashIntervalTick(30) && !ValidFull));

        Toil walk = Toils_Goto.GotoCell(TargetIndex.B, PathEndMode.OnCell);
        walk.FailOn(() =>
        {
            Pawn occupant = Slot.InBounds(pawn.Map) ? Slot.GetFirstPawn(pawn.Map) : null;
            return occupant != null && occupant != pawn && occupant.CurJobDef == job.def;
        });
        yield return walk;

        Toil charge = ToilMaker.MakeToil("NewEnergyCharge");
        charge.defaultCompleteMode = ToilCompleteMode.Never;
        charge.handlingFacing = true;
        charge.FailOn(() => pawn.Position != Slot);
        charge.initAction = () =>
        {
            connected = true;
            wireTicks = 0;
            Charger?.Register(this);
            pawn.rotationTracker.FaceTarget(Charger.Position);
            SoundDefOf.MechChargerStart.PlayOneShot(Charger);
        };
        charge.AddFinishAction(() =>
        {
            connected = false;
            Charger?.Unregister(this);
        });
        charge.PlaySustainerOrSound(SoundDefOf.MechChargerCharging);
        charge.tickAction = () =>
        {
            if (wireTicks < TicksToExtendWire) wireTicks++;
            if (pawn.Rotation != Rot4.FromAngleFlat(( pawn.Position - Charger.Position ).AngleFlat))
                pawn.rotationTracker.FaceTarget(Charger.Position);
            if (wireTicks >= TicksToExtendWire)
            {
                if (job.mote == null || job.mote.Destroyed)
                    job.mote = MoteMaker.MakeAttachedOverlay(pawn, ThingDefOf.Mote_MechCharging, Vector3.zero);
                job.mote?.Maintain();
            }
            Need_MechEnergy energy = pawn.needs.energy;
            energy.CurLevel = Mathf.Min(energy.MaxLevel, energy.CurLevel + ChargePerTick);
            float limit = job.playerForced ? energy.MaxLevel : JobGiver_GetEnergy.GetMaxRechargeLimit(pawn);
            if (energy.CurLevel >= limit - 0.01f) ReadyForNextToil();
        };
        yield return charge;
    }
}

public sealed class FloatMenuOptionProvider_NewEnergyCharge : FloatMenuOptionProvider
{
    protected override bool Drafted => true;
    protected override bool Undrafted => true;
    protected override bool Multiselect => false;
    protected override bool MechanoidCanDo => true;

    protected override FloatMenuOption GetSingleOptionFor(Thing clickedThing, FloatMenuContext context)
    {
        if (clickedThing is not Building_NewEnergyCharger charger) return null;
        Pawn pawn = context.FirstSelectedPawn;
        if (pawn == null || !NewEnergyCharging.Compatible(pawn.def)
            || !pawn.IsColonyMechPlayerControlled || pawn.Downed || pawn.InMentalState || pawn.needs?.energy == null)
            return null;
        string label = (pawn.Drafted ? "ICCT_UndraftCharge" : "ICCT_ChargeHere").Translate();
        if (pawn.needs.energy.CurLevel >= pawn.needs.energy.MaxLevel - 0.01f)
            return new FloatMenuOption(label + ": " + "ICCT_FullyCharged".Translate(), null);
        if (!charger.FindSlot(pawn, forced: true).IsValid)
            return new FloatMenuOption(label + ": " + "ICCT_NoChargingSlot".Translate(), null);
        return new FloatMenuOption(label, () =>
        {
            if (pawn.Drafted) pawn.drafter.Drafted = false;
            IntVec3 cell = charger.FindSlot(pawn, forced: true);
            if (cell.IsValid)
            {
                Job job = charger.ChargeJob(cell);
                job.playerForced = true;
                pawn.jobs.TryTakeOrderedJob(job, JobTag.SatisfyingNeeds);
            }
            else
            {
                Messages.Message("ICCT_NoChargingSlot".Translate(), charger, MessageTypeDefOf.RejectInput, false);
            }
        });
    }
}

using System.Collections.Generic;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace AyameICCT;

public sealed class CompProperties_UltralightCIWS : CompProperties
{
    public ThingDef proximityProjectile;

    public CompProperties_UltralightCIWS() => compClass = typeof(CompUltralightCIWS);

    public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
    {
        foreach (var entry in base.SpecialDisplayStats(req)) yield return entry;
        yield return SpecialMechanicsStats.CreateEntry("ICCT_CIWSAmmo".Translate(), "ICCT_CIWSAmmoDesc".Translate(), 4195);
        yield return SpecialMechanicsStats.CreateEntry(proximityProjectile.LabelCap, "ICCT_CIWSProxDesc".Translate(), 4190);
    }
}

public sealed class CompUltralightCIWS : ThingComp
{
    private bool proximity;
    private ThingDef Proximity => ((CompProperties_UltralightCIWS)props).proximityProjectile;
    internal ThingDef Projectile => proximity ? Proximity : parent.def.Verbs[0].defaultProjectile;

    public override void PostExposeData() => Scribe_Values.Look(ref proximity, "ciwsProximity");

    internal Command_Action AmmoCommand(Pawn pawn)
    {
        ThingDef next = proximity ? parent.def.Verbs[0].defaultProjectile : Proximity;
        return new Command_Action
        {
            defaultLabel = Projectile.LabelCap,
            defaultDesc = "AyameICCT_RedCannon_AmmoGizmoDesc".Translate(Projectile.label, next.label),
            icon = ContentFinder<Texture2D>.Get(proximity ? "UI/Icons/CIWS145_Ammo_Prox" : "UI/Icons/CIWS145_Ammo_AP"),
            groupKey = proximity ? 814352 : 814351,
            action = () =>
            {
                proximity = !proximity;
                if (pawn.stances?.curStance is Stance_Warmup warmup && warmup.verb?.EquipmentSource == parent)
                    pawn.stances.CancelBusyStanceSoft();
            }
        };
    }
}

public sealed class Verb_ShootCIWS : Verb_Shoot
{
    public override ThingDef Projectile => EquipmentSource?.GetComp<CompUltralightCIWS>()?.Projectile ?? base.Projectile;
}

public sealed class Projectile_CIWSProximity : Projectile_Explosive
{
    // Off-camera projectiles normally advance 15 ticks at once. At 90 tiles/100 ticks,
    // a single tick visits each successive cell and lets vanilla resolve intercepts first.
    public override int UpdateRateTicks => 1;

    protected override void TickInterval(int delta)
    {
        base.TickInterval(delta);
        if (!Spawned || landed || launcher == null || launcher.Destroyed) return;
        if (Position.AdjacentTo8WayOrInside(origin.ToIntVec3()) ||
            (launcher.Map == Map && Position.AdjacentTo8WayOrInside(launcher.Position))) return;

        foreach (var offset in GenAdj.AdjacentCellsAndInside)
        {
            IntVec3 cell = Position + offset;
            // Leave a direct hit in the destination cell to Projectile_Explosive.Impact.
            if (cell == DestinationCell || !cell.InBounds(Map)) continue;
            foreach (Thing thing in cell.GetThingList(Map))
            {
                if (thing is not IAttackTarget || thing is Pawn { Dead: true } || !thing.HostileTo(launcher)) continue;
                if (cell != Position && !GenSight.LineOfSight(Position, cell, Map)) continue;
                Explode();
                return;
            }
        }
    }
}

[HarmonyPatch]
internal static class CIWSMount
{
    internal const string Weapon = "AyameICCT_Gun_UltralightCIWS";

    private static bool Incompatible(Thing item, Pawn pawn) => item?.def.defName == Weapon
        ? pawn?.def.defName != "AyameICCT_Mech_IndustrialPikeman"
        : item?.def.equipmentType == EquipmentType.Primary && pawn?.equipment?.Primary?.def.defName == Weapon;

    [HarmonyPostfix, HarmonyPatch(typeof(EquipmentUtility), nameof(EquipmentUtility.CanEquip),
        new[] { typeof(Thing), typeof(Pawn), typeof(string), typeof(bool) },
        new[] { ArgumentType.Normal, ArgumentType.Normal, ArgumentType.Out, ArgumentType.Normal })]
    private static void CanEquip(Thing thing, Pawn pawn, ref string cantReason, ref bool __result)
    {
        if (!Incompatible(thing, pawn)) return;
        cantReason = "ICCT_CIWSMounted".Translate();
        __result = false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(JobDriver_Equip), nameof(JobDriver_Equip.TryMakePreToilReservations))]
    private static bool CanStartEquip(JobDriver_Equip __instance) => !Incompatible(__instance.job.targetA.Thing, __instance.pawn);

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.AddEquipment))]
    private static bool CanAdd(Pawn_EquipmentTracker __instance, ThingWithComps newEq) => !Incompatible(newEq, __instance.pawn);

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.TryDropEquipment))]
    private static bool CanDrop(ThingWithComps eq, ref ThingWithComps resultingEq)
    {
        if (eq?.def.defName != Weapon) return true;
        resultingEq = null;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.TryTransferEquipmentToContainer))]
    private static bool CanTransfer(ThingWithComps eq) => eq?.def.defName != Weapon;
}

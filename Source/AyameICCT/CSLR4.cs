using System;
using System.Collections.Generic;
using System.Reflection;
using System.Text;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.Sound;

namespace AyameICCT
{
    public enum CSLR4FireMode
    {
        Scout = 0,
        Precision = 1
    }

    public sealed class CompProperties_CSLR4 : CompProperties
    {
        public CompProperties_CSLR4()
        {
            compClass = typeof(CompCSLR4);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            if (req.HasThing)
            {
                yield break;
            }
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_CSLR4_FireModeSwitch".Translate(),
                "AyameICCT_CSLR4_FireModeSwitchDesc".Translate("AyameICCT_CSLR4_ScoutShot".Translate()), 4190);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_CSLR4_PrecisionOverflow".Translate(),
                "AyameICCT_PrecisionOverflowDesc".Translate(), 4180);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_InformationFireControl".Translate(),
                "AyameICCT_RedCannon_NetworkDesc".Translate(), 4170);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_PrecisionMachinery".Translate(),
                "AyameICCT_PrecisionMachineryDesc".Translate(), 4160);
        }
    }

    public sealed class CompCSLR4 : ThingComp
    {
        public const float ScoutWarmupSeconds = 0.7f;
        public const float PrecisionWarmupSeconds = 3.75f;
        public const float ScoutRange = 37f;
        public const float PrecisionRange = 52f;
        public const float MaximumOverflowBonus = 0.05f;

        private CSLR4FireMode mode;
        private Command_Action cachedModeGizmo;
        private CSLR4FireMode cachedModeGizmoMode;
        private Pawn cachedModeGizmoHolder;

        public CSLR4FireMode Mode => mode;

        public string ModeLabel => (mode == CSLR4FireMode.Precision
            ? "AyameICCT_CSLR4_PrecisionShot"
            : "AyameICCT_CSLR4_ScoutShot").Translate();

        public string ModeIconPath => mode == CSLR4FireMode.Precision
            ? "UI/Icons/CSLR4_Mode_Precision"
            : "UI/Icons/CSLR4_Mode_Scout";

        public float RangeMultiplier => mode == CSLR4FireMode.Precision ? PrecisionRange / ScoutRange : 1f;

        public float WarmupMultiplier => mode == CSLR4FireMode.Precision
            ? PrecisionWarmupSeconds / ScoutWarmupSeconds
            : 1f;

        public float DurabilityFactor
        {
            get
            {
                if (parent == null || parent.MaxHitPoints <= 0)
                {
                    return 1f;
                }
                float hpRatio = parent.HitPoints / (float)parent.MaxHitPoints;
                return hpRatio >= 0.80f ? 1f : 0.50f + 0.50f * (Mathf.Max(0f, hpRatio) / 0.80f);
            }
        }

        public override void PostExposeData()
        {
            Scribe_Values.Look(ref mode, "AyameICCT_cslr4Mode", CSLR4FireMode.Scout);
        }

        public override void PostPostApplyDamage(DamageInfo dinfo, float totalDamageDealt)
        {
            ClearStatCaches();
        }

        public float AccuracyOffset(StatDef stat)
        {
            if (mode != CSLR4FireMode.Precision)
            {
                return 0f;
            }
            if (stat == StatDefOf.AccuracyShort)
            {
                return 0.06f;
            }
            if (stat == StatDefOf.AccuracyMedium)
            {
                return 0.02f;
            }
            if (stat == StatDefOf.AccuracyLong)
            {
                return 0.13f;
            }
            return 0f;
        }

        public void ToggleMode(Pawn pawn)
        {
            mode = mode == CSLR4FireMode.Scout ? CSLR4FireMode.Precision : CSLR4FireMode.Scout;
            ClearStatCaches();
            if (pawn == null)
            {
                return;
            }
            if (pawn.stances?.curStance is Stance_Warmup warmup && warmup.verb?.EquipmentSource == parent)
            {
                pawn.stances.CancelBusyStanceSoft();
            }
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        internal Command_Action GetModeGizmo(Pawn pawn)
        {
            if (cachedModeGizmo != null && ReferenceEquals(cachedModeGizmoHolder, pawn)
                && cachedModeGizmoMode == mode)
            {
                return cachedModeGizmo;
            }
            cachedModeGizmo = new Command_Action
            {
                defaultLabel = ModeLabel,
                defaultDesc = (mode == CSLR4FireMode.Precision
                    ? "AyameICCT_CSLR4_PrecisionGizmoDesc"
                    : "AyameICCT_CSLR4_ScoutGizmoDesc").Translate(),
                icon = ContentFinder<Texture2D>.Get(ModeIconPath, false) ?? BaseContent.BadTex,
                groupKey = 814207 + (int)mode,
                action = () => ToggleMode(pawn)
            };
            cachedModeGizmoMode = mode;
            cachedModeGizmoHolder = pawn;
            return cachedModeGizmo;
        }

        public void ClearStatCaches()
        {
            if (parent == null)
            {
                return;
            }
            foreach (StatDef stat in CSLR4Integration.AffectedStats)
            {
                stat?.Worker.ClearCacheForThing(parent);
            }
        }

        public override IEnumerable<FloatMenuOption> CompFloatMenuOptions(Pawn selPawn)
        {
            if (selPawn == null || selPawn.Faction != Faction.OfPlayer
                || parent == null || !parent.Spawned || parent.HitPoints >= parent.MaxHitPoints)
            {
                yield break;
            }
            string label = "AyameICCT_CSLR4_Maintain".Translate(parent.LabelCap);
            string failure = MaintenanceFailure(selPawn);
            if (failure != null)
            {
                yield return new FloatMenuOption(label + ": " + failure.CapitalizeFirst(), null);
                yield break;
            }
            yield return new FloatMenuOption(label, () =>
            {
                string currentFailure = MaintenanceFailure(selPawn);
                if (currentFailure != null)
                {
                    Messages.Message(currentFailure.CapitalizeFirst(), parent,
                        MessageTypeDefOf.RejectInput, historical: false);
                    return;
                }
                JobDef jobDef = DefDatabase<JobDef>.GetNamed(CSLR4Integration.MaintenanceJobDefName);
                selPawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(jobDef, parent), JobTag.Misc);
            })
            {
                revalidateClickTarget = parent
            };
        }

        private string MaintenanceFailure(Pawn selPawn)
        {
            if (parent == null || !parent.Spawned || parent.HitPoints >= parent.MaxHitPoints)
            {
                return "AyameICCT_CSLR4_MaintenanceNotNeeded".Translate();
            }
            if (parent.IsForbidden(selPawn))
            {
                return "ForbiddenLower".Translate();
            }
            if (selPawn.health?.capacities == null
                || !selPawn.health.capacities.CapableOf(PawnCapacityDefOf.Manipulation))
            {
                return "IncapableOfCapacity".Translate(PawnCapacityDefOf.Manipulation.label);
            }
            if (!selPawn.CanReach(parent, PathEndMode.Touch, Danger.Some))
            {
                return "NoPath".Translate();
            }
            if (!selPawn.CanReserve(parent))
            {
                Pawn reserver = selPawn.Map?.reservationManager.FirstRespectedReserver(parent, selPawn);
                return reserver == null
                    ? "Reserved".Translate()
                    : "ReservedBy".Translate(reserver.LabelShort, reserver);
            }
            return null;
        }

        public static float UnclampedAccuracy(ThingWithComps equipment, float distance)
        {
            // RimWorld 1.7's non-immutable Thing overload drops applyPostProcess; use StatWorker directly.
            float touch = UnclampedStat(equipment, StatDefOf.AccuracyTouch);
            float shortRange = UnclampedStat(equipment, StatDefOf.AccuracyShort);
            float medium = UnclampedStat(equipment, StatDefOf.AccuracyMedium);
            float longRange = UnclampedStat(equipment, StatDefOf.AccuracyLong);
            if (distance <= 3f)
            {
                return touch;
            }
            if (distance <= 12f)
            {
                return Mathf.Lerp(touch, shortRange, (distance - 3f) / 9f);
            }
            if (distance <= 25f)
            {
                return Mathf.Lerp(shortRange, medium, (distance - 12f) / 13f);
            }
            return distance <= 40f
                ? Mathf.Lerp(medium, longRange, (distance - 25f) / 15f)
                : longRange;
        }

        private static float UnclampedStat(ThingWithComps equipment, StatDef stat)
        {
            return stat.Worker.GetValue(StatRequest.For(equipment), applyPostProcess: false);
        }

        public static float PrecisionOverflowBonus(ThingWithComps equipment, float distance)
        {
            if (equipment == null)
            {
                return 0f;
            }
            float overflow = Mathf.Max(0f, UnclampedAccuracy(equipment, distance) - 1f);
            return Mathf.Min(MaximumOverflowBonus, overflow * 0.25f);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
        {
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_CSLR4_FireModeSwitch".Translate(),
                "AyameICCT_CSLR4_FireModeSwitchDesc".Translate(ModeLabel), 4190);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_CSLR4_PrecisionOverflow".Translate(),
                "AyameICCT_PrecisionOverflowDesc".Translate(), 4180);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_InformationFireControl".Translate(),
                "AyameICCT_RedCannon_NetworkDesc".Translate(), 4170);
            string precisionDesc = "AyameICCT_PrecisionMachineryDesc".Translate()
                + "\n\n"
                + "AyameICCT_PrecisionMachineryCurrentFactor".Translate(DurabilityFactor.ToStringPercent());
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_PrecisionMachinery".Translate(), precisionDesc, 4160);
        }
    }

    public sealed class StatPart_CSLR4 : StatPart
    {
        public override void TransformValue(StatRequest req, ref float val)
        {
            CompCSLR4 comp = CompFor(req);
            if (comp != null)
            {
                if (IsAccuracy(parentStat))
                {
                    // Injected before StatPart_Quality: durability and mode affect the quality-multiplied base.
                    val += comp.AccuracyOffset(parentStat);
                    val *= comp.DurabilityFactor;
                }
                else if (parentStat == StatDefOf.RangedWeapon_RangeMultiplier)
                {
                    val *= comp.RangeMultiplier;
                }
                else if (parentStat == StatDefOf.RangedWeapon_WarmupMultiplier)
                {
                    val *= comp.WarmupMultiplier;
                }
                return;
            }
            CompPrecisionMachinery precisionComp = PrecisionCompFor(req);
            if (precisionComp != null && IsAccuracy(parentStat))
            {
                val *= precisionComp.DurabilityFactor;
            }
        }

        public override string ExplanationPart(StatRequest req)
        {
            CompCSLR4 comp = CompFor(req);
            if (comp != null)
            {
                if (IsAccuracy(parentStat))
                {
                    string modeLine = null;
                    float offset = comp.AccuracyOffset(parentStat);
                    if (offset != 0f)
                    {
                        modeLine = "AyameICCT_CSLR4_ModeAccuracyOffset".Translate(
                            comp.ModeLabel, offset.ToString("+0.##%;-0.##%;0.##%"));
                    }
                    string durabilityLine = null;
                    if (comp.DurabilityFactor < 0.9999f)
                    {
                        float hpRatio = parentStat == null || comp.parent.MaxHitPoints <= 0
                            ? 1f
                            : comp.parent.HitPoints / (float)comp.parent.MaxHitPoints;
                        durabilityLine = "AyameICCT_CSLR4_DurabilityAccuracyFactor".Translate(
                            comp.DurabilityFactor.ToStringPercent(), hpRatio.ToStringPercent());
                    }
                    if (modeLine != null && durabilityLine != null)
                    {
                        return modeLine + "\n" + durabilityLine;
                    }
                    return modeLine ?? durabilityLine;
                }
                if (parentStat == StatDefOf.RangedWeapon_RangeMultiplier && comp.RangeMultiplier != 1f)
                {
                    return "AyameICCT_CSLR4_ModeStatFactor".Translate(comp.ModeLabel,
                        comp.RangeMultiplier.ToStringPercent());
                }
                if (parentStat == StatDefOf.RangedWeapon_WarmupMultiplier && comp.WarmupMultiplier != 1f)
                {
                    return "AyameICCT_CSLR4_ModeStatFactor".Translate(comp.ModeLabel,
                        comp.WarmupMultiplier.ToStringPercent());
                }
                return null;
            }
            CompPrecisionMachinery precisionComp = PrecisionCompFor(req);
            if (precisionComp != null && IsAccuracy(parentStat) && precisionComp.DurabilityFactor < 0.9999f)
            {
                float hpRatio = precisionComp.parent.MaxHitPoints <= 0
                    ? 1f
                    : precisionComp.parent.HitPoints / (float)precisionComp.parent.MaxHitPoints;
                return "AyameICCT_CSLR4_DurabilityAccuracyFactor".Translate(
                    precisionComp.DurabilityFactor.ToStringPercent(), hpRatio.ToStringPercent());
            }
            return null;
        }

        private static CompCSLR4 CompFor(StatRequest req)
        {
            return req.HasThing && req.Thing is ThingWithComps thing ? thing.GetComp<CompCSLR4>() : null;
        }

        private static CompPrecisionMachinery PrecisionCompFor(StatRequest req)
        {
            return req.HasThing && req.Thing is ThingWithComps thing ? thing.GetComp<CompPrecisionMachinery>() : null;
        }

        private static bool IsAccuracy(StatDef stat)
        {
            return stat == StatDefOf.AccuracyTouch || stat == StatDefOf.AccuracyShort
                || stat == StatDefOf.AccuracyMedium || stat == StatDefOf.AccuracyLong;
        }
    }

    internal static class CSLR4Integration
    {
        internal const string MaintenanceJobDefName = "AyameICCT_MaintainCSLR4";

        private static readonly AccessTools.StructFieldRef<ShotReport, float> OffsetFromDarknessField =
            AccessTools.StructFieldRefAccess<ShotReport, float>("offsetFromDarkness");
        private static readonly AccessTools.StructFieldRef<ShotReport, float> DistanceField =
            AccessTools.StructFieldRefAccess<ShotReport, float>("distance");
        private static readonly AccessTools.StructFieldRef<ShotReport, float> EquipmentFactorField =
            AccessTools.StructFieldRefAccess<ShotReport, float>("factorFromEquipment");
        private static readonly AccessTools.StructFieldRef<ShotReport, TargetInfo> TargetField =
            AccessTools.StructFieldRefAccess<ShotReport, TargetInfo>("target");

        [ThreadStatic]
        private static ReportMetadata lastReport;
        [ThreadStatic]
        private static ReadoutMetadata activeReadout;

        internal static IEnumerable<StatDef> AffectedStats
        {
            get
            {
                yield return StatDefOf.AccuracyTouch;
                yield return StatDefOf.AccuracyShort;
                yield return StatDefOf.AccuracyMedium;
                yield return StatDefOf.AccuracyLong;
                yield return StatDefOf.RangedWeapon_RangeMultiplier;
                yield return StatDefOf.RangedWeapon_WarmupMultiplier;
            }
        }

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.GetGizmos)),
                postfix: new HarmonyMethod(typeof(CSLR4Integration), nameof(EquipmentGizmos)));
            harmony.Patch(AccessTools.Method(typeof(ShotReport), nameof(ShotReport.HitReportFor)),
                postfix: new HarmonyMethod(typeof(CSLR4Integration), nameof(AddFireControlOffsets)));
            MethodInfo readout = AccessTools.Method(typeof(ShotReport), nameof(ShotReport.GetTextReadout));
            harmony.Patch(readout,
                prefix: new HarmonyMethod(typeof(CSLR4Integration), nameof(SeparateReadoutDarkness)),
                postfix: new HarmonyMethod(typeof(CSLR4Integration), nameof(RestoreReadoutOverflow)));
        }

        internal static void ApplyStatParts()
        {
            foreach (StatDef stat in AffectedStats)
            {
                if (stat == null)
                {
                    continue;
                }
                stat.parts ??= new List<StatPart>();
                bool found = false;
                for (int i = 0; i < stat.parts.Count; i++)
                {
                    if (stat.parts[i] is StatPart_CSLR4)
                    {
                        found = true;
                        break;
                    }
                }
                if (!found)
                {
                    stat.parts.Insert(0, new StatPart_CSLR4 { parentStat = stat });
                }
                stat.immutable = stat.IsImmutable();
                stat.Worker.SetCacheability(stat.immutable);
            }
        }

        private static IEnumerable<Gizmo> EquipmentGizmos(IEnumerable<Gizmo> __result,
            Pawn_EquipmentTracker __instance)
        {
            foreach (Gizmo gizmo in __result)
            {
                yield return gizmo;
            }
            CompCSLR4 comp = __instance.Primary?.GetComp<CompCSLR4>();
            Pawn pawn = __instance.pawn;
            if (comp != null && pawn != null && pawn.Faction == Faction.OfPlayer)
            {
                yield return comp.GetModeGizmo(pawn);
            }
            foreach (Gizmo gizmo in RedGunIntegration.AppendGizmos(__instance))
            {
                yield return gizmo;
            }
            foreach (Gizmo gizmo in LingxingBRIntegration.AppendGizmos(__instance))
            {
                yield return gizmo;
            }
            foreach (Gizmo gizmo in WeaponVariantIntegration.AppendGizmos(__instance))
            {
                yield return gizmo;
            }
        }

        private static void AddFireControlOffsets(Thing caster, Verb verb, LocalTargetInfo target, ref ShotReport __result)
        {
            lastReport = null;
            ThingWithComps equipment = verb?.EquipmentSource;
            if (equipment == null)
            {
                return;
            }
            bool hasOverflow = CompPrecisionOverflow.HasPrecisionOverflow(equipment);
            bool hasNetwork = InformationFireControl.HasNetworkWeapon(equipment);
            if (!hasOverflow && !hasNetwork)
            {
                return;
            }

            float distance = DistanceField(ref __result);
            float precisionBonus = hasOverflow
                ? CompCSLR4.PrecisionOverflowBonus(equipment, distance)
                : 0f;
            int providerCount = 0;
            float networkBonus = hasNetwork
                ? InformationFireControl.GetBonus(caster as Pawn, target, out providerCount)
                : 0f;
            float totalBonus = precisionBonus + networkBonus;
            if (totalBonus <= 0f)
            {
                return;
            }

            float pureDarkness = OffsetFromDarknessField(ref __result);
            float combinedOffset = pureDarkness + totalBonus;
            OffsetFromDarknessField(ref __result) = combinedOffset;
            lastReport = new ReportMetadata(TargetField(ref __result), distance,
                EquipmentFactorField(ref __result), combinedOffset, pureDarkness,
                precisionBonus, networkBonus, providerCount);
        }

        private static void SeparateReadoutDarkness(ref ShotReport __instance)
        {
            activeReadout = null;
            ReportMetadata report = lastReport;
            if (report == null || !report.Matches(ref __instance))
            {
                return;
            }
            activeReadout = new ReadoutMetadata(report.CombinedOffset,
                report.PrecisionBonus, report.NetworkBonus, report.ProviderCount,
                __instance.TotalEstimatedHitChance);
            OffsetFromDarknessField(ref __instance) = report.PureDarkness;
        }

        private static void RestoreReadoutOverflow(ref ShotReport __instance, ref string __result)
        {
            ReadoutMetadata readout = activeReadout;
            activeReadout = null;
            if (readout == null)
            {
                return;
            }
            OffsetFromDarknessField(ref __instance) = readout.CombinedOffset;
            if (string.IsNullOrEmpty(__result))
            {
                return;
            }
            int firstBreak = __result.IndexOf("\r\n", StringComparison.Ordinal);
            if (firstBreak < 0)
            {
                firstBreak = __result.IndexOf('\n');
            }
            __result = readout.TotalEstimatedHitChance.ToStringPercent()
                + (firstBreak >= 0 ? __result.Substring(firstBreak) : string.Empty);
            string bonusLines = string.Empty;
            if (readout.PrecisionBonus > 0f)
            {
                bonusLines += "   " + "AyameICCT_CSLR4_PrecisionOverflow".Translate()
                    + ": " + readout.PrecisionBonus.ToString("+0.0%;-0.0%;0.0%")
                    + Environment.NewLine;
            }
            if (readout.NetworkBonus > 0f)
            {
                bonusLines += "   " + "AyameICCT_InformationFireControl".Translate()
                    + ": " + readout.NetworkBonus.ToString("+0.0%;-0.0%;0.0%")
                    + " (" + readout.ProviderCount + ")" + Environment.NewLine;
            }
            string weaponLine = "   " + "ShootReportWeapon".Translate();
            int weaponStart = __result.IndexOf(weaponLine, StringComparison.Ordinal);
            if (weaponStart < 0)
            {
                __result = __result.TrimEnd('\r', '\n') + Environment.NewLine
                    + bonusLines.TrimEnd('\r', '\n') + Environment.NewLine;
                return;
            }
            int weaponEnd = __result.IndexOf('\n', weaponStart);
            __result = weaponEnd < 0
                ? __result + Environment.NewLine + bonusLines.TrimEnd('\r', '\n')
                : __result.Insert(weaponEnd + 1, bonusLines);
        }

        private sealed class ReportMetadata
        {
            internal readonly TargetInfo Target;
            internal readonly float Distance;
            internal readonly float EquipmentFactor;
            internal readonly float CombinedOffset;
            internal readonly float PureDarkness;
            internal readonly float PrecisionBonus;
            internal readonly float NetworkBonus;
            internal readonly int ProviderCount;

            internal ReportMetadata(TargetInfo target, float distance, float equipmentFactor,
                float combinedOffset, float pureDarkness, float precisionBonus,
                float networkBonus, int providerCount)
            {
                Target = target;
                Distance = distance;
                EquipmentFactor = equipmentFactor;
                CombinedOffset = combinedOffset;
                PureDarkness = pureDarkness;
                PrecisionBonus = precisionBonus;
                NetworkBonus = networkBonus;
                ProviderCount = providerCount;
            }

            internal bool Matches(ref ShotReport report)
            {
                return Target.Equals(TargetField(ref report)) && Distance == DistanceField(ref report)
                    && EquipmentFactor == EquipmentFactorField(ref report)
                    && CombinedOffset == OffsetFromDarknessField(ref report)
                    && (PrecisionBonus > 0f || NetworkBonus > 0f);
            }
        }

        private sealed class ReadoutMetadata
        {
            internal readonly float CombinedOffset;
            internal readonly float PrecisionBonus;
            internal readonly float NetworkBonus;
            internal readonly int ProviderCount;
            internal readonly float TotalEstimatedHitChance;

            internal ReadoutMetadata(float combinedOffset, float precisionBonus,
                float networkBonus, int providerCount, float totalEstimatedHitChance)
            {
                CombinedOffset = combinedOffset;
                PrecisionBonus = precisionBonus;
                NetworkBonus = networkBonus;
                ProviderCount = providerCount;
                TotalEstimatedHitChance = totalEstimatedHitChance;
            }
        }
    }
}

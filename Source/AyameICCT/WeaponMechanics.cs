using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.Sound;

namespace AyameICCT
{
    public sealed class SecondaryDamageExtension : DefModExtension
    {
        public int secondaryDamageAmount = 1;
        public float secondaryStoppingPowerMultiplier = 1f;
        public DamageDef secondaryDamageDef;
        public float secondaryArmorPenetration;
    }

    public sealed class Projectile_SecondaryDamageBullet : Bullet
    {
        protected override void Impact(Thing hitThing, bool blockedByShield = false)
        {
            SecondaryDamageExtension ext = def?.GetModExtension<SecondaryDamageExtension>();
            if (ext == null || hitThing == null)
            {
                base.Impact(hitThing, blockedByShield);
                return;
            }

            Map map = Map;
            IntVec3 position = Position;

            GenClamor.DoClamor(this, 12f, ClamorDefOf.Impact);
            if (!blockedByShield && def.projectile.landedEffecter != null && map != null)
            {
                def.projectile.landedEffecter.Spawn(ExactPosition.ToIntVec3(), map).Cleanup();
            }
            Destroy();

            BattleLogEntry_RangedImpact logEntry = new BattleLogEntry_RangedImpact(
                launcher, hitThing, intendedTarget.Thing, equipmentDef, def, targetCoverDef);
            Find.BattleLog.Add(logEntry);
            NotifyImpactNearby(hitThing, map, position);

            bool instigatorGuilty = !(launcher is Pawn launcherPawn) || !launcherPawn.Drafted;
            DamageInfo dinfo = new DamageInfo(
                DamageDef, DamageAmount, ArmorPenetration, ExactRotation.eulerAngles.y,
                launcher, null, equipmentDef, DamageInfo.SourceCategory.ThingOrUnknown,
                intendedTarget.Thing, instigatorGuilty);
            dinfo.SetWeaponQuality(equipmentQuality);

            DamageWorker.DamageResult primaryResult = hitThing.TakeDamage(dinfo);
            primaryResult.AssociateWithLog(logEntry);

            Pawn hitPawn = hitThing as Pawn;
            bool penetratedBio = IsBiologicalPenetration(hitPawn, primaryResult);
            if (penetratedBio && ext.secondaryDamageAmount > 0)
            {
                if (!hitPawn.Dead && !hitPawn.Destroyed)
                {
                    BodyPartRecord hitPart = primaryResult.LastHitPart;
                    if (hitPart != null && hitPawn.health?.hediffSet != null
                        && hitPawn.health.hediffSet.PartIsMissing(hitPart))
                    {
                        hitPart = null;
                    }
                    DamageDef secondaryDef = ext.secondaryDamageDef
                        ?? DefDatabase<DamageDef>.GetNamedSilentFail("AyameICCT_CavityDamage")
                        ?? DamageDefOf.Bullet;
                    DamageInfo secondaryDinfo = new DamageInfo(
                        secondaryDef, ext.secondaryDamageAmount, ext.secondaryArmorPenetration,
                        ExactRotation.eulerAngles.y, launcher, hitPart, equipmentDef,
                        DamageInfo.SourceCategory.ThingOrUnknown, intendedTarget.Thing, instigatorGuilty);
                    secondaryDinfo.SetWeaponQuality(equipmentQuality);
                    hitPawn.TakeDamage(secondaryDinfo).AssociateWithLog(logEntry);
                }

                ApplyStagger(hitPawn, ext.secondaryStoppingPowerMultiplier);
            }
            else if (hitPawn != null)
            {
                hitPawn.stances?.stagger?.Notify_BulletImpact(this);
            }

            if (ExtraDamages != null)
            {
                foreach (ExtraDamage extraDamage in ExtraDamages)
                {
                    if (Rand.Chance(extraDamage.chance))
                    {
                        DamageInfo extraDinfo = new DamageInfo(
                            extraDamage.def, extraDamage.amount, extraDamage.AdjustedArmorPenetration(),
                            ExactRotation.eulerAngles.y, launcher, null, equipmentDef,
                            DamageInfo.SourceCategory.ThingOrUnknown, intendedTarget.Thing, instigatorGuilty);
                        hitThing.TakeDamage(extraDinfo).AssociateWithLog(logEntry);
                    }
                }
            }
        }

        public static bool IsBiologicalPenetration(Pawn hitPawn, DamageWorker.DamageResult primaryResult)
        {
            return hitPawn != null
                && hitPawn.RaceProps != null
                && hitPawn.RaceProps.IsFlesh
                && primaryResult != null
                && !primaryResult.deflected
                && !primaryResult.diminished
                && primaryResult.totalDamageDealt > 0f;
        }

        private void ApplyStagger(Pawn hitPawn, float stoppingPowerMultiplier)
        {
            StaggerHandler stagger = hitPawn?.stances?.stagger;
            if (stagger == null)
            {
                return;
            }
            if (stoppingPowerMultiplier <= 1f)
            {
                stagger.Notify_BulletImpact(this);
                return;
            }
            float effectiveStoppingPower = def.projectile.stoppingPower * stoppingPowerMultiplier;
            if (hitPawn.RaceProps.bulletStaggerIgnoreBodySize
                || hitPawn.BodySize <= effectiveStoppingPower + 0.001f)
            {
                int ticks = hitPawn.RaceProps.bulletStaggerDelayTicks ?? 95;
                float speedFactor = hitPawn.RaceProps.bulletStaggerSpeedFactor ?? 0.17f;
                stagger.StaggerFor(ticks, speedFactor);
            }
        }

        private void NotifyImpactNearby(Thing hitThing, Map map, IntVec3 position)
        {
            BulletImpactData impactData = new BulletImpactData
            {
                bullet = this,
                hitThing = hitThing,
                impactPosition = position
            };
            hitThing?.Notify_BulletImpactNearby(impactData);
            if (map == null)
            {
                return;
            }
            for (int i = 0; i < 9; i++)
            {
                IntVec3 cell = position + GenRadial.RadialPattern[i];
                if (!cell.InBounds(map))
                {
                    continue;
                }
                List<Thing> things = cell.GetThingList(map);
                for (int j = 0; j < things.Count; j++)
                {
                    if (things[j] != hitThing)
                    {
                        things[j].Notify_BulletImpactNearby(impactData);
                    }
                }
            }
        }
    }

    public static class SpecialMechanicsStats
    {
        public static StatCategoryDef Category =>
            DefDatabase<StatCategoryDef>.GetNamedSilentFail("FFF_Mechanics")
            ?? DefDatabase<StatCategoryDef>.GetNamedSilentFail("AyameICCT_SpecialMechanics")
            ?? StatCategoryDefOf.Weapon_Ranged;

        public static StatDrawEntry CreateEntry(string label, string reportText, int priority)
        {
            return new StatDrawEntry(Category, label, string.Empty, reportText, priority);
        }
    }

    public sealed class CompProperties_SecondaryDamageInfo : CompProperties
    {
        public int secondaryDamageAmount = 1;
        public bool doublesStoppingPower;
        public float boostedStoppingPower;

        public CompProperties_SecondaryDamageInfo()
        {
            compClass = typeof(CompSecondaryDamageInfo);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            string shortDesc = doublesStoppingPower
                ? "AyameICCT_SecondaryDamageShortDescDoubled".Translate(
                    secondaryDamageAmount, boostedStoppingPower.ToString("0.##"))
                : "AyameICCT_SecondaryDamageShortDesc".Translate(secondaryDamageAmount);
            string fullDesc = doublesStoppingPower
                ? "AyameICCT_SecondaryDamageDescDoubled".Translate(
                    secondaryDamageAmount, boostedStoppingPower.ToString("0.##"))
                : "AyameICCT_SecondaryDamageDesc".Translate(secondaryDamageAmount);

            // Place directly beneath Damage (5500) and above BuildingDamageFactor (5410) / StoppingPower (5402).
            yield return new StatDrawEntry(StatCategoryDefOf.Weapon_Ranged,
                "AyameICCT_SecondaryDamage".Translate(),
                secondaryDamageAmount.ToString(),
                shortDesc, 5495);

            // Also list in the standalone Special Mechanics category (blank right value, full rules in detail pane).
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_SecondaryDamage".Translate(), fullDesc, 4200);
        }
    }

    public sealed class CompSecondaryDamageInfo : ThingComp
    {
        public CompProperties_SecondaryDamageInfo Props => (CompProperties_SecondaryDamageInfo)props;
    }

    public sealed class CompProperties_PrecisionOverflow : CompProperties
    {
        public CompProperties_PrecisionOverflow()
        {
            compClass = typeof(CompPrecisionOverflow);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_CSLR4_PrecisionOverflow".Translate(),
                "AyameICCT_PrecisionOverflowDesc".Translate(), 4180);
        }
    }

    public sealed class CompPrecisionOverflow : ThingComp
    {
        public static bool HasPrecisionOverflow(ThingWithComps equipment)
        {
            return equipment != null
                && (equipment.GetComp<CompCSLR4>() != null
                    || equipment.GetComp<CompPrecisionOverflow>() != null);
        }
    }

    public sealed class CompProperties_InformationFireControl : CompProperties
    {
        public CompProperties_InformationFireControl()
        {
            compClass = typeof(CompInformationFireControl);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_InformationFireControl".Translate(),
                "AyameICCT_RedCannon_NetworkDesc".Translate(), 4170);
        }
    }

    public sealed class CompInformationFireControl : ThingComp
    {
    }

    public sealed class CompProperties_PrecisionMachinery : CompProperties
    {
        public CompProperties_PrecisionMachinery()
        {
            compClass = typeof(CompPrecisionMachinery);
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
                "AyameICCT_PrecisionMachinery".Translate(),
                "AyameICCT_PrecisionMachineryDesc".Translate(), 4160);
        }
    }

    public sealed class CompPrecisionMachinery : ThingComp
    {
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

        public override void PostPostApplyDamage(DamageInfo dinfo, float totalDamageDealt)
        {
            ClearStatCaches();
        }

        public void ClearStatCaches()
        {
            if (parent == null)
            {
                return;
            }
            StatDefOf.AccuracyTouch?.Worker.ClearCacheForThing(parent);
            StatDefOf.AccuracyShort?.Worker.ClearCacheForThing(parent);
            StatDefOf.AccuracyMedium?.Worker.ClearCacheForThing(parent);
            StatDefOf.AccuracyLong?.Worker.ClearCacheForThing(parent);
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

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
        {
            string desc = "AyameICCT_PrecisionMachineryDesc".Translate()
                + "\n\n"
                + "AyameICCT_PrecisionMachineryCurrentFactor".Translate(DurabilityFactor.ToStringPercent());
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_PrecisionMachinery".Translate(), desc, 4160);
        }
    }

    public sealed class WeaponStyleOption
    {
        public string key;
        public string labelKey;
    }

    public sealed class CompProperties_WeaponStyleVariants : CompProperties
    {
        public string styleDefPrefix;
        public List<WeaponStyleOption> paints;
        public List<WeaponStyleOption> optics;
        public int gizmoGroupKeyBase = 814400;

        public CompProperties_WeaponStyleVariants()
        {
            compClass = typeof(CompWeaponStyleVariants);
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
            bool hasPaints = paints != null && paints.Count > 1;
            bool hasOptics = optics != null && optics.Count > 1;
            string paintLabel = paints != null && paints.Count > 0 ? paints[0].labelKey.Translate().ToString() : string.Empty;
            string opticLabel = optics != null && optics.Count > 0 ? optics[0].labelKey.Translate().ToString() : string.Empty;
            if (hasPaints && hasOptics)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_BothMechanic".Translate(),
                    "AyameICCT_WeaponVariant_BothMechanicDesc".Translate(paintLabel, opticLabel), 4140);
            }
            else if (hasPaints)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_PaintMechanic".Translate(),
                    "AyameICCT_WeaponVariant_PaintMechanicDesc".Translate(paintLabel), 4140);
            }
            else if (hasOptics)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_OpticMechanic".Translate(),
                    "AyameICCT_WeaponVariant_OpticMechanicDesc".Translate(opticLabel), 4140);
            }
        }
    }

    public sealed class CompWeaponStyleVariants : ThingComp
    {
        private int paintIndex;
        private int opticIndex;
        private List<Gizmo> cachedGizmos;
        private int cachedPaintIndex = -1;
        private int cachedOpticIndex = -1;

        public CompProperties_WeaponStyleVariants Props => (CompProperties_WeaponStyleVariants)props;

        public bool HasPaints => Props.paints != null && Props.paints.Count > 1;
        public bool HasOptics => Props.optics != null && Props.optics.Count > 1;

        public int PaintIndex => paintIndex;
        public int OpticIndex => opticIndex;

        public string PaintLabel => Props.paints != null && Props.paints.Count > 0
            ? Props.paints[Mathf.Clamp(paintIndex, 0, Props.paints.Count - 1)].labelKey.Translate().ToString()
            : string.Empty;

        public string NextPaintLabel => Props.paints != null && Props.paints.Count > 0
            ? Props.paints[(paintIndex + 1) % Props.paints.Count].labelKey.Translate().ToString()
            : string.Empty;

        public string OpticLabel => Props.optics != null && Props.optics.Count > 0
            ? Props.optics[Mathf.Clamp(opticIndex, 0, Props.optics.Count - 1)].labelKey.Translate().ToString()
            : string.Empty;

        public string NextOpticLabel => Props.optics != null && Props.optics.Count > 0
            ? Props.optics[(opticIndex + 1) % Props.optics.Count].labelKey.Translate().ToString()
            : string.Empty;

        public string CurrentStyleDefName
        {
            get
            {
                string paintKey = Props.paints != null && Props.paints.Count > 0
                    ? Props.paints[Mathf.Clamp(paintIndex, 0, Props.paints.Count - 1)].key
                    : string.Empty;
                if (Props.optics != null && Props.optics.Count > 0)
                {
                    string opticKey = Props.optics[Mathf.Clamp(opticIndex, 0, Props.optics.Count - 1)].key;
                    return Props.styleDefPrefix + opticKey + "_" + paintKey;
                }
                return Props.styleDefPrefix + paintKey;
            }
        }

        public override void PostSpawnSetup(bool respawningAfterLoad)
        {
            ApplyStyle();
        }

        public override void PostExposeData()
        {
            Scribe_Values.Look(ref paintIndex, "AyameICCT_variantPaint", 0);
            Scribe_Values.Look(ref opticIndex, "AyameICCT_variantOptic", 0);
            if (Scribe.mode == LoadSaveMode.PostLoadInit)
            {
                if (Props.paints != null && Props.paints.Count > 0)
                {
                    paintIndex = ((paintIndex % Props.paints.Count) + Props.paints.Count) % Props.paints.Count;
                }
                if (Props.optics != null && Props.optics.Count > 0)
                {
                    opticIndex = ((opticIndex % Props.optics.Count) + Props.optics.Count) % Props.optics.Count;
                }
                ApplyStyle();
            }
        }

        public void CyclePaint()
        {
            if (!HasPaints)
            {
                return;
            }
            paintIndex = (paintIndex + 1) % Props.paints.Count;
            ApplyStyle();
            cachedGizmos = null;
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        public void CycleOptic()
        {
            if (!HasOptics)
            {
                return;
            }
            opticIndex = (opticIndex + 1) % Props.optics.Count;
            ApplyStyle();
            cachedGizmos = null;
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        public void ApplyStyle()
        {
            if (parent == null)
            {
                return;
            }
            ThingStyleDef style = DefDatabase<ThingStyleDef>.GetNamedSilentFail(CurrentStyleDefName);
            if (style != null)
            {
                parent.StyleDef = style;
                parent.Notify_ColorChanged();
            }
        }

        private Texture2D CurrentIconTexture()
        {
            ThingStyleDef style = DefDatabase<ThingStyleDef>.GetNamedSilentFail(CurrentStyleDefName);
            string texPath = style?.graphicData?.texPath ?? parent?.def?.graphicData?.texPath;
            if (!string.IsNullOrEmpty(texPath))
            {
                Texture2D tex = ContentFinder<Texture2D>.Get(texPath, false);
                if (tex != null)
                {
                    return tex;
                }
            }
            return parent?.def?.uiIcon ?? BaseContent.BadTex;
        }

        internal IEnumerable<Gizmo> GetVariantGizmos()
        {
            if (!HasPaints && !HasOptics)
            {
                return Array.Empty<Gizmo>();
            }
            if (cachedGizmos != null && cachedPaintIndex == paintIndex && cachedOpticIndex == opticIndex)
            {
                return cachedGizmos;
            }

            var gizmos = new List<Gizmo>(2);
            Texture2D icon = CurrentIconTexture();
            if (HasPaints)
            {
                gizmos.Add(new Command_Action
                {
                    defaultLabel = PaintLabel,
                    defaultDesc = "AyameICCT_WeaponVariant_PaintDesc".Translate(PaintLabel, NextPaintLabel),
                    icon = icon,
                    groupKey = Props.gizmoGroupKeyBase + paintIndex,
                    action = CyclePaint
                });
            }
            if (HasOptics)
            {
                gizmos.Add(new Command_Action
                {
                    defaultLabel = OpticLabel,
                    defaultDesc = "AyameICCT_WeaponVariant_OpticDesc".Translate(OpticLabel, NextOpticLabel),
                    icon = icon,
                    groupKey = Props.gizmoGroupKeyBase + 20 + opticIndex,
                    action = CycleOptic
                });
            }
            cachedGizmos = gizmos;
            cachedPaintIndex = paintIndex;
            cachedOpticIndex = opticIndex;
            return cachedGizmos;
        }

        public override IEnumerable<Gizmo> CompGetGizmosExtra()
        {
            if (parent == null || !parent.Spawned
                || (parent.ParentHolder != null && parent.ParentHolder is not Map)
                || (parent.Faction != null && parent.Faction != Faction.OfPlayer))
            {
                return Array.Empty<Gizmo>();
            }
            return GetVariantGizmos();
        }

        public override string CompInspectStringExtra()
        {
            if (HasPaints && HasOptics)
            {
                return "AyameICCT_WeaponVariant_InspectBoth".Translate(PaintLabel, OpticLabel);
            }
            if (HasPaints)
            {
                return "AyameICCT_WeaponVariant_InspectPaint".Translate(PaintLabel);
            }
            if (HasOptics)
            {
                return "AyameICCT_WeaponVariant_InspectOptic".Translate(OpticLabel);
            }
            return null;
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
        {
            if (HasPaints && HasOptics)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_BothMechanic".Translate(),
                    "AyameICCT_WeaponVariant_BothMechanicDesc".Translate(PaintLabel, OpticLabel), 4140);
            }
            else if (HasPaints)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_PaintMechanic".Translate(),
                    "AyameICCT_WeaponVariant_PaintMechanicDesc".Translate(PaintLabel), 4140);
            }
            else if (HasOptics)
            {
                yield return SpecialMechanicsStats.CreateEntry(
                    "AyameICCT_WeaponVariant_OpticMechanic".Translate(),
                    "AyameICCT_WeaponVariant_OpticMechanicDesc".Translate(OpticLabel), 4140);
            }
        }
    }

    internal static class WeaponVariantIntegration
    {
        internal static IEnumerable<Gizmo> AppendGizmos(Pawn_EquipmentTracker tracker)
        {
            Pawn pawn = tracker?.pawn;
            if (pawn == null || pawn.Faction != Faction.OfPlayer)
            {
                return Array.Empty<Gizmo>();
            }
            CompWeaponStyleVariants comp = tracker.Primary?.GetComp<CompWeaponStyleVariants>();
            return comp != null ? comp.GetVariantGizmos() : Array.Empty<Gizmo>();
        }
    }
}

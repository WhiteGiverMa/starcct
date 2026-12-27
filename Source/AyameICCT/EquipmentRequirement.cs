using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using Verse;
using Verse.AI;

namespace AyameICCT
{
    public sealed class CompProperties_EquipmentRequirement : CompProperties
    {
        public float minBodySize;
        public float minMoving;
        public float minManipulation;

        public CompProperties_EquipmentRequirement()
        {
            compClass = typeof(CompEquipmentRequirement);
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
            foreach (StatDrawEntry entry in BuildStatEntries())
            {
                yield return entry;
            }
        }

        internal IEnumerable<StatDrawEntry> BuildStatEntries()
        {
            string desc = "AyameICCT_EquipReq_Desc".Translate(
                minBodySize.ToString("0.##"),
                minMoving.ToStringPercent(),
                minManipulation.ToStringPercent());
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_EquipReq_Label".Translate(), desc, 4210);
            if (minBodySize > 0f)
            {
                yield return new StatDrawEntry(
                    StatCategoryDefOf.Weapon,
                    "AyameICCT_RedCannon_SupportedBodySize".Translate(),
                    minBodySize.ToString("0.##"),
                    desc,
                    1183);
            }
        }
    }

    public sealed class CompEquipmentRequirement : ThingComp
    {
        public CompProperties_EquipmentRequirement Props => (CompProperties_EquipmentRequirement)props;

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
        {
            foreach (StatDrawEntry entry in Props.BuildStatEntries())
            {
                yield return entry;
            }
        }
    }

    public static class EquipmentRequirementRules
    {
        public static bool HasRequirement(ThingDef weaponDef)
        {
            return weaponDef?.GetCompProperties<CompProperties_EquipmentRequirement>() != null;
        }

        public static bool CanEquip(Pawn pawn, ThingWithComps weapon)
        {
            return CanEquip(pawn, weapon?.def, out _);
        }

        public static bool CanEquip(Pawn pawn, ThingWithComps weapon, out string reason)
        {
            return CanEquip(pawn, weapon?.def, out reason);
        }

        public static bool CanEquip(Pawn pawn, ThingDef weaponDef)
        {
            return CanEquip(pawn, weaponDef, out _);
        }

        public static bool CanEquip(Pawn pawn, ThingDef weaponDef, out string reason)
        {
            reason = null;
            CompProperties_EquipmentRequirement req = weaponDef?.GetCompProperties<CompProperties_EquipmentRequirement>();
            if (req == null || pawn == null || pawn.Dead)
            {
                return true;
            }

            if (req.minBodySize > 0f && pawn.BodySize >= req.minBodySize - 0.0001f)
            {
                return true;
            }

            float moving = pawn.health?.capacities != null
                ? pawn.health.capacities.GetLevel(PawnCapacityDefOf.Moving)
                : 0f;
            if (req.minMoving > 0f && moving >= req.minMoving - 0.0001f)
            {
                return true;
            }

            float manipulation = pawn.health?.capacities != null
                ? pawn.health.capacities.GetLevel(PawnCapacityDefOf.Manipulation)
                : 0f;
            if (req.minManipulation > 0f && manipulation >= req.minManipulation - 0.0001f)
            {
                return true;
            }

            reason = "AyameICCT_EquipReq_Failure".Translate(
                req.minBodySize.ToString("0.##"),
                req.minMoving.ToStringPercent(),
                req.minManipulation.ToStringPercent(),
                pawn.BodySize.ToString("0.##"),
                moving.ToStringPercent(),
                manipulation.ToStringPercent());
            return false;
        }
    }

    internal static class EquipmentRequirementIntegration
    {
        private static Type fffWeaponUsableType;

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(
                AccessTools.Method(typeof(EquipmentUtility), nameof(EquipmentUtility.CanEquip),
                    new[] { typeof(Thing), typeof(Pawn), typeof(string).MakeByRefType(), typeof(bool) }),
                postfix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(AfterCanEquip)));
            harmony.Patch(
                AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.AddEquipment)),
                prefix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(BeforeAddEquipment)));
            harmony.Patch(
                AccessTools.Method(typeof(JobDriver_Equip), nameof(JobDriver_Equip.TryMakePreToilReservations)),
                prefix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(BeforeEquipReservations)));
            harmony.Patch(
                AccessTools.Method(typeof(FloatMenuOptionProvider_Equip), "GetSingleOptionFor",
                    new[] { typeof(Thing), typeof(FloatMenuContext) }),
                prefix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(BeforeVanillaEquipOption)));
            InstallOptionalFffPatches(harmony);
        }

        private static void InstallOptionalFffPatches(Harmony harmony)
        {
            fffWeaponUsableType = AccessTools.TypeByName("Fortified.IWeaponUsable");

            Type checkUtility = AccessTools.TypeByName("Fortified.CheckUtility");
            if (checkUtility != null)
            {
                MethodInfo isUsable = AccessTools.Method(checkUtility, "IsMechUseable",
                    new[] { typeof(Thing), typeof(ThingDef) });
                if (isUsable != null)
                {
                    harmony.Patch(isUsable,
                        prefix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(BeforeFffIsMechUseable)));
                }
            }

            Type fffProvider = AccessTools.TypeByName("Fortified.FloatMenuOptionProvider_WeaponUsable");
            if (fffProvider != null)
            {
                MethodInfo options = AccessTools.Method(fffProvider, "GetOptionsFor",
                    new[] { typeof(Thing), typeof(FloatMenuContext) });
                if (options != null)
                {
                    harmony.Patch(options,
                        prefix: new HarmonyMethod(typeof(EquipmentRequirementIntegration), nameof(BeforeFffProviderOptions)));
                }
            }
        }

        [HarmonyPriority(Priority.Last)]
        private static void AfterCanEquip(Thing __0, Pawn __1, ref string __2, ref bool __result)
        {
            if (__0 == null || __1 == null || !EquipmentRequirementRules.HasRequirement(__0.def))
            {
                return;
            }
            if (!EquipmentRequirementRules.CanEquip(__1, __0.def, out string reason))
            {
                __result = false;
                __2 = reason;
            }
        }

        private static bool BeforeAddEquipment(ThingWithComps newEq, Pawn_EquipmentTracker __instance)
        {
            if (newEq == null || __instance.pawn == null
                || !EquipmentRequirementRules.HasRequirement(newEq.def)
                || EquipmentRequirementRules.CanEquip(__instance.pawn, newEq.def))
            {
                return true;
            }
            if (__instance.pawn.Map != null)
            {
                if (newEq.Spawned)
                {
                    newEq.DeSpawn();
                }
                GenPlace.TryPlaceThing(newEq, __instance.pawn.Position, __instance.pawn.Map,
                    ThingPlaceMode.Near, placedAction: null, extraValidator: null, rot: null);
            }
            return false;
        }

        private static bool BeforeEquipReservations(JobDriver_Equip __instance, ref bool __result)
        {
            Thing target = __instance.job?.targetA.Thing;
            if (target != null && EquipmentRequirementRules.HasRequirement(target.def)
                && !EquipmentRequirementRules.CanEquip(__instance.pawn, target.def))
            {
                __result = false;
                return false;
            }
            return true;
        }

        private static bool BeforeFffIsMechUseable(Thing mech, ThingDef weaponDef, ref bool __result)
        {
            if (!EquipmentRequirementRules.HasRequirement(weaponDef))
            {
                return true;
            }
            __result = EquipmentRequirementRules.CanEquip(mech as Pawn, weaponDef);
            return false;
        }

        private static bool BeforeFffProviderOptions(ref IEnumerable<FloatMenuOption> __result,
            Thing clickedThing, FloatMenuContext context)
        {
            if (clickedThing == null || !EquipmentRequirementRules.HasRequirement(clickedThing.def)
                || context?.FirstSelectedPawn == null)
            {
                return true;
            }
            if (!IsFffWeaponUsable(context.FirstSelectedPawn))
            {
                return true;
            }
            __result = BuildFffEquipOption(clickedThing, context);
            return false;
        }

        private static bool BeforeVanillaEquipOption(ref FloatMenuOption __result,
            Thing clickedThing, FloatMenuContext context)
        {
            Pawn pawn = context?.FirstSelectedPawn;
            if (pawn == null || clickedThing == null)
            {
                return true;
            }
            if (EquipmentRequirementRules.HasRequirement(clickedThing.def) && IsFffWeaponUsable(pawn))
            {
                __result = null;
                return false;
            }
            return true;
        }

        private static bool IsFffWeaponUsable(Pawn pawn)
        {
            return fffWeaponUsableType != null && fffWeaponUsableType.IsInstanceOfType(pawn);
        }

        private static IEnumerable<FloatMenuOption> BuildFffEquipOption(Thing weapon, FloatMenuContext context)
        {
            Pawn pawn = context.FirstSelectedPawn;
            if (!EquipmentRequirementRules.CanEquip(pawn, weapon.def, out string reason))
            {
                yield return new FloatMenuOption("CannotEquip".Translate(weapon.LabelShort) + ": " + reason,
                    null, MenuOptionPriority.Default, null, weapon);
                yield break;
            }
            yield return new FloatMenuOption("Equip".Translate(weapon.LabelShort), () =>
            {
                weapon.SetForbidden(false);
                pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(JobDefOf.Equip, weapon), JobTag.Misc);
            }, MenuOptionPriority.High, null, weapon);
        }
    }
}

using System;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using Verse;

namespace AyameICCT
{
    /// <summary>
    /// Biotech-only Diabolus weapon swap. The native hellsphere cannon is a
    /// destroy-on-drop primary weapon; the Red Gun is an ordinary persistent item.
    /// </summary>
    internal static class DiabolusRedGunIntegration
    {
        private const string DiabolusRaceDefName = "Mech_Diabolus";
        private const string HellsphereCannonDefName = "Gun_HellsphereCannon";
        private const string RedGunDefName = "AyameICCT_RedCannon105mm";

        [ThreadStatic]
        private static bool suppressRegrowth;

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.TryDropEquipment)),
                postfix: new HarmonyMethod(typeof(DiabolusRedGunIntegration), nameof(AfterDropEquipment)));
            harmony.Patch(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.DestroyAllEquipment)),
                prefix: new HarmonyMethod(typeof(DiabolusRedGunIntegration), nameof(BeforeDestroyAllEquipment)));
            MethodInfo kill = AccessTools.Method(typeof(Pawn), nameof(Pawn.Kill),
                new[] { typeof(DamageInfo?), typeof(Hediff) });
            if (kill != null)
            {
                harmony.Patch(kill,
                    prefix: new HarmonyMethod(typeof(DiabolusRedGunIntegration), nameof(BeforeKill)));
            }
            MethodInfo destroy = AccessTools.Method(typeof(Pawn), "Destroy", new[] { typeof(DestroyMode) });
            if (destroy != null)
            {
                harmony.Patch(destroy,
                    prefix: new HarmonyMethod(typeof(DiabolusRedGunIntegration), nameof(BeforeDestroy)));
            }
        }

        internal static bool IsPlayerDiabolus(Pawn pawn)
        {
            return pawn != null && ModsConfig.BiotechActive && !pawn.Dead
                && pawn.def?.defName == DiabolusRaceDefName
                && pawn.Faction == Faction.OfPlayer;
        }

        private static void AfterDropEquipment(Pawn_EquipmentTracker __instance, ThingWithComps eq, bool __result)
        {
            if (!__result || suppressRegrowth || eq?.def?.defName != RedGunDefName
                || !IsPlayerDiabolus(__instance.pawn))
            {
                return;
            }
            RegrowHellsphereCannon(__instance.pawn);
        }

        private static bool BeforeDestroyAllEquipment(Pawn_EquipmentTracker __instance)
        {
            if (__instance.pawn != null && ModsConfig.BiotechActive
                && __instance.pawn.def?.defName == DiabolusRaceDefName
                && __instance.pawn.Faction == Faction.OfPlayer
                && __instance.Primary?.def?.defName == RedGunDefName)
            {
                DropWithoutRegrowth(__instance.pawn, __instance.Primary);
            }
            return true;
        }

        private static void BeforeKill(Pawn __instance)
        {
            if (IsPlayerDiabolus(__instance) && __instance.equipment?.Primary?.def?.defName == RedGunDefName)
            {
                DropWithoutRegrowth(__instance, __instance.equipment.Primary);
            }
        }

        private static void BeforeDestroy(Pawn __instance, DestroyMode mode)
        {
            if (mode == DestroyMode.Deconstruct && IsPlayerDiabolus(__instance)
                && __instance.equipment?.Primary?.def?.defName == RedGunDefName)
            {
                DropWithoutRegrowth(__instance, __instance.equipment.Primary);
            }
        }

        private static void DropWithoutRegrowth(Pawn pawn, ThingWithComps redGun)
        {
            if (pawn.Map == null || !pawn.Spawned)
            {
                return;
            }
            suppressRegrowth = true;
            try
            {
                pawn.equipment.TryDropEquipment(redGun, out _, pawn.Position, forbid: false);
            }
            finally
            {
                suppressRegrowth = false;
            }
        }

        private static void RegrowHellsphereCannon(Pawn pawn)
        {
            if (pawn.Dead || !pawn.Spawned || pawn.Map == null || pawn.equipment?.Primary != null)
            {
                return;
            }
            ThingDef cannonDef = DefDatabase<ThingDef>.GetNamedSilentFail(HellsphereCannonDefName);
            if (cannonDef == null)
            {
                return;
            }
            ThingWithComps cannon = (ThingWithComps)ThingMaker.MakeThing(cannonDef, null);
            cannon.HitPoints = cannon.MaxHitPoints;
            pawn.equipment.AddEquipment(cannon);
        }
    }
}

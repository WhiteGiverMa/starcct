using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using System.Text;
using HarmonyLib;
using RimWorld;
using Verse;
using Verse.Profile;

namespace AyameICCT
{
    /// <summary>Attach to the weapon ThingDef. Keep the integer verb interval as a vanilla fallback.</summary>
    public sealed class ExactFireRateExtension : DefModExtension
    {
        public float targetRPM;
        public bool absorbResidualIntoCooldown = true;
    }

    internal static class ExactFireRate
    {
        // No PatchAll attributes: when YACE owns the hooks, only the XML extension is needed.
        internal static void InstallUnlessYaceActive(Harmony harmony)
        {
            if (ModsConfig.IsActive("whitegiver.yace") || AccessTools.TypeByName("YACE.ExactFireRateExtension") != null)
            {
                return;
            }

            static HarmonyMethod Hook(string name) => new(typeof(ExactFireRate), name);
            harmony.Patch(AccessTools.Method(typeof(Verb), nameof(Verb.WarmupComplete)), prefix: Hook(nameof(BeginBurst)));
            harmony.Patch(AccessTools.Method(typeof(Verb_LaunchProjectile), "TryCastShot"), postfix: Hook(nameof(ShotFired)));
            harmony.Patch(AccessTools.Method(typeof(Verb), "TryCastNextBurstShot"), postfix: Hook(nameof(AfterBurstShot)));
            harmony.Patch(AccessTools.Method(typeof(Verb), nameof(Verb.VerbTick)), prefix: Hook(nameof(BeforeVerbTick)));
            harmony.Patch(AccessTools.Method(typeof(Verb), nameof(Verb.Reset)), postfix: Hook(nameof(Reset)));
            harmony.Patch(AccessTools.Method(typeof(Building_TurretGun), "BurstComplete"), postfix: Hook(nameof(TurretCooldown)));
            harmony.Patch(AccessTools.Method(typeof(ThingDef), nameof(ThingDef.SpecialDisplayStats)), postfix: Hook(nameof(DisplayStats)));
            harmony.Patch(AccessTools.Method(typeof(MemoryUtility), nameof(MemoryUtility.ClearAllMapsAndWorld)),
                postfix: Hook(nameof(ClearSessionCache)));
        }

        private static void BeginBurst(Verb __instance)
        {
            if (__instance is Verb_LaunchProjectile && __instance.verbProps is { IsMeleeAttack: false })
            {
                ExactFireRateState.Begin(__instance, ExactFireRateState.ShotsPerBurst(__instance), GenTicks.TicksGame);
            }
        }

        private static void ShotFired(Verb_LaunchProjectile __instance, bool __result)
        {
            if (__result && ExactFireRateState.TryGetActive(__instance, out var state))
            {
                state.ShotsLeft--;
            }
        }

        private static void BeforeVerbTick(Verb __instance, ref int ___ticksToNextBurstShot)
        {
            // Pawn.Tick can finish warmup and tick equipment in the same tick. Keep effecters ticking.
            if (__instance.state == VerbState.Bursting && __instance.LastShotTick == GenTicks.TicksGame &&
                ExactFireRateState.TryGetActive(__instance, out _))
            {
                ___ticksToNextBurstShot++;
            }
        }

        private static void AfterBurstShot(Verb __instance, bool __runOriginal, ref int ___ticksToNextBurstShot)
        {
            if (!ExactFireRateState.TryGetActive(__instance, out var state))
            {
                return;
            }

            var stance = __instance.CasterIsPawn && !__instance.NonInterruptingSelfCast
                ? __instance.CasterPawn.stances?.curStance as Stance_Cooldown : null;
            if (__instance.state == VerbState.Bursting)
            {
                if (__runOriginal)
                {
                    int step = state.NextGap();
                    ___ticksToNextBurstShot = step;
                    if (stance?.verb == __instance)
                    {
                        stance.ticksLeft = step + 1;
                    }
                }
                return;
            }

            // A failed cast or interruption must not carry a partial burst's error into the next one.
            if (state.ShotsLeft == 0 && stance?.verb == __instance)
            {
                stance.ticksLeft = state.FinishCooldown(stance.ticksLeft, __instance);
            }
            else
            {
                ExactFireRateState.Forget(__instance);
            }
        }

        private static void TurretCooldown(Building_TurretGun __instance, ref int ___burstCooldownTicksLeft)
        {
            // The turret callback runs inside TryCastNextBurstShot, before AfterBurstShot.
            if (__instance.gun != null && __instance.AttackVerb is { } verb &&
                ExactFireRateState.TryGetActive(verb, out var state) && state.ShotsLeft == 0)
            {
                ___burstCooldownTicksLeft = state.FinishCooldown(___burstCooldownTicksLeft, verb);
            }
        }

        private static void Reset(Verb __instance) => ExactFireRateState.Forget(__instance);
        private static void ClearSessionCache() => ExactFireRateState.ClearSessionCache();

        private static IEnumerable<StatDrawEntry> DisplayStats(IEnumerable<StatDrawEntry> __result, ThingDef __instance, StatRequest req)
        {
            foreach (var entry in __result)
            {
                // Replace the vanilla primary-verb row and its tooltip together.
                yield return entry is { stat: null, DisplayPriorityWithinCategory: 5395 } &&
                             entry.LabelCap == "BurstShotFireRate".Translate().Resolve().CapitalizeFirst()
                    ? FireRateEntry(entry, __instance, req)
                    : entry;
            }
        }

        private static StatDrawEntry FireRateEntry(StatDrawEntry original, ThingDef def, StatRequest req)
        {
            var props = def.Verbs.Find(v => v.isPrimary);
            if (props == null)
            {
                return original;
            }

            var unique = req.Thing?.TryGetComp<CompUniqueWeapon>();
            if (!ExactFireRateState.TryResolve(props, def.GetModExtension<ExactFireRateExtension>(), unique,
                    out double baseRpm, out double interval))
            {
                if (props.ticksBetweenBurstShots > 0)
                {
                    return original;
                }
                // Non-positive vanilla intervals already fire once per tick.
                interval = 1d;
                unique = null;
            }

            string finalValue = (ExactFireRateState.TicksPerMinute / interval).ToString("0.##") + " rpm";
            var report = new StringBuilder("Stat_Thing_Weapon_BurstShotFireRate_Desc".Translate());
            report.AppendLine().AppendLine();
            report.AppendLine("StatsReport_BaseValue".Translate() + ": " + baseRpm.ToString("0.##") + " rpm");
            if (unique != null)
            {
                bool header = false;
                foreach (WeaponTraitDef trait in unique.TraitsListForReading)
                {
                    float factor = trait.burstShotSpeedMultiplier;
                    if (factor == 1f || factor <= 0f || !float.IsFinite(factor))
                    {
                        continue;
                    }
                    if (!header)
                    {
                        report.AppendLine().AppendLine("StatsReport_WeaponTraits".Translate() + ":");
                        header = true;
                    }
                    report.AppendLine("    " + trait.LabelCap + ": " +
                        factor.ToStringByStyle(ToStringStyle.PercentOne, ToStringNumberSense.Factor));
                }
            }
            report.AppendLine().AppendLine("StatsReport_FinalValue".Translate() + ": " + finalValue);
            return new StatDrawEntry(original.category, original.LabelCap, finalValue, report.ToString(),
                original.DisplayPriorityWithinCategory);
        }
    }

    // Transient per-verb state. Never serialize it or mutate shared VerbProperties.
    internal sealed class ExactFireRateState
    {
        internal const int TicksPerMinute = 60 * 60;
        private const int IdleResetTicks = 5 * 60;
        private static readonly ConditionalWeakTable<Verb, ExactFireRateState> States = new();
        internal static readonly Func<Verb, int> ShotsPerBurst =
            AccessTools.PropertyGetter(typeof(Verb), "ShotsPerBurst").CreateDelegate<Func<Verb, int>>();

        internal int ShotsLeft; // Zero awaits the final cooldown; -1 retains only the rounding remainder.
        private double interval;
        private double accumulator;
        private double cooldownRemainder;
        private int lastCompletedTick = -1;
        private bool absorbResidual;

        internal static void ClearSessionCache() => States.Clear();
        internal static void Forget(Verb verb) => States.Remove(verb);
        internal static bool TryGetActive(Verb verb, out ExactFireRateState state) =>
            States.TryGetValue(verb, out state) && state.ShotsLeft >= 0;

        // Both the simulation and the InfoCard need the unrounded trait multipliers.
        internal static bool TryResolve(VerbProperties props, ExactFireRateExtension ext, CompUniqueWeapon unique,
            out double baseRpm, out double intervalTicks)
        {
            bool configured = ext != null && ext.targetRPM > 0f && float.IsFinite(ext.targetRPM);
            double ticks = configured ? TicksPerMinute / (double)ext.targetRPM : props.ticksBetweenBurstShots;
            baseRpm = TicksPerMinute / Math.Max(1d, ticks);
            intervalTicks = 0d;
            if (ticks <= 0d)
            {
                return false;
            }

            double speed = 1d;
            if (unique != null)
            {
                foreach (WeaponTraitDef trait in unique.TraitsListForReading)
                {
                    float factor = trait.burstShotSpeedMultiplier;
                    if (factor > 0f && float.IsFinite(factor))
                    {
                        speed *= factor;
                    }
                }
            }

            intervalTicks = Math.Max(1d, ticks / speed);
            return (configured || speed != 1d) && intervalTicks <= int.MaxValue - 1;
        }

        internal static ExactFireRateState Begin(Verb verb, int plannedShots, int now)
        {
            if (plannedShots <= 1 || verb.verbTracker == null || verb.EquipmentSource is not { } weapon)
            {
                return null;
            }

            var ext = weapon.def.GetModExtension<ExactFireRateExtension>();
            if (!TryResolve(verb.verbProps, ext, weapon.GetComp<CompUniqueWeapon>(), out _, out double ticks))
            {
                return null;
            }

            var state = States.GetOrCreateValue(verb);
            if (state.interval != ticks || state.lastCompletedTick < 0 ||
                now < state.lastCompletedTick || now - state.lastCompletedTick > IdleResetTicks)
            {
                state.cooldownRemainder = 0d;
            }

            state.ShotsLeft = plannedShots;
            state.lastCompletedTick = -1;
            state.interval = ticks;
            state.accumulator = 0.5d;
            state.absorbResidual = ext?.absorbResidualIntoCooldown ?? true;
            return state;
        }

        internal int NextGap()
        {
            accumulator += interval;
            int step = (int)Math.Floor(accumulator);
            accumulator -= step;
            return step;
        }

        internal int FinishCooldown(int currentTicks, Verb verb)
        {
            ShotsLeft = -1;
            if (!absorbResidual || currentTicks <= 0)
            {
                return currentTicks;
            }

            double baseTicks = currentTicks;
            if (verb.CasterIsPawn)
            {
                float seconds = verb.verbProps.AdjustedCooldown(verb, verb.CasterPawn);
                // Preserve another mod's explicit cooldown override, otherwise avoid rounding twice.
                if (seconds.SecondsToTicks() == currentTicks)
                {
                    baseTicks = seconds * 60f;
                }
            }

            // accumulator - 0.5 = ideal gap sum - scheduled gap sum. Only the cooldown carries across bursts.
            double raw = baseTicks + (accumulator - 0.5d) + cooldownRemainder;
            int ticks = (int)Math.Clamp(Math.Round(raw), 1d, int.MaxValue);
            cooldownRemainder = Math.Clamp(raw - ticks, -0.5d, 0.5d);
            lastCompletedTick = Find.TickManager.TicksGame;
            return ticks;
        }
    }
}

using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    /// <summary>
    /// Shared, allocation-free target-sharing rule used by both the Red Gun and CS/LR4.
    /// A provider counts only while its network weapon is the primary weapon and its
    /// current busy stance is still aimed at the same map cell/thing.
    /// </summary>
    public static class InformationFireControl
    {
        public const float BaselineProviderAccuracy = 0.89f;
        public const float SingleProviderCap = 0.05f;
        public const float TwoProviderCap = 0.08f;
        public const float ThreeProviderCap = 0.10f;

        public static bool HasNetworkWeapon(ThingWithComps equipment)
        {
            return equipment != null
                && (equipment.GetComp<CompRedGun>() != null
                    || equipment.GetComp<CompCSLR4>() != null
                    || equipment.GetComp<CompLingxingBR>() != null
                    || equipment.GetComp<CompInformationFireControl>() != null);
        }

        public static bool IsProviding(Pawn provider, Pawn shooter, LocalTargetInfo target)
        {
            if (provider == null || shooter == null || provider == shooter
                || provider.Dead || provider.Downed || !provider.Spawned
                || provider.Map == null || provider.Map != shooter.Map
                || provider.Faction == null || shooter.Faction == null
                || provider.Faction.HostileTo(shooter.Faction)
                || provider.equipment?.Primary == null
                || !HasNetworkWeapon(provider.equipment.Primary)
                || provider.stances?.curStance is not Stance_Busy busy
                || busy.verb == null || busy.verb.EquipmentSource != provider.equipment.Primary)
            {
                return false;
            }

            if (target.HasThing)
            {
                return busy.focusTarg.HasThing && busy.focusTarg.Thing == target.Thing;
            }

            return !busy.focusTarg.HasThing && busy.focusTarg.Cell == target.Cell;
        }

        public static float ProviderContribution(Pawn provider, LocalTargetInfo target)
        {
            if (provider?.equipment?.Primary == null)
            {
                return 0f;
            }
            float distance = provider.Position.DistanceTo(target.Cell);
            float accuracy = CompCSLR4.UnclampedAccuracy(provider.equipment.Primary, distance);
            return Mathf.Clamp01((accuracy - BaselineProviderAccuracy) / (1f - BaselineProviderAccuracy))
                * SingleProviderCap;
        }

        public static float GetBonus(Pawn shooter, LocalTargetInfo target)
        {
            return GetBonus(shooter, target, out _);
        }

        public static float GetBonus(Pawn shooter, LocalTargetInfo target, out int providerCount)
        {
            providerCount = 0;
            if (shooter == null || !shooter.Spawned || shooter.Map == null
                || shooter.equipment?.Primary == null || !HasNetworkWeapon(shooter.equipment.Primary))
            {
                return 0f;
            }

            IReadOnlyList<Pawn> pawns = shooter.Map.mapPawns.AllPawnsSpawned;
            float first = 0f;
            float second = 0f;
            float third = 0f;
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn provider = pawns[i];
                if (!IsProviding(provider, shooter, target))
                {
                    continue;
                }
                providerCount++;
                float contribution = ProviderContribution(provider, target);
                if (contribution > first)
                {
                    third = second;
                    second = first;
                    first = contribution;
                }
                else if (contribution > second)
                {
                    third = second;
                    second = contribution;
                }
                else if (contribution > third)
                {
                    third = contribution;
                }
            }

            if (providerCount == 0)
            {
                return 0f;
            }
            float cap = providerCount == 1
                ? SingleProviderCap
                : providerCount == 2 ? TwoProviderCap : ThreeProviderCap;
            return Mathf.Min(cap, first + second + third);
        }
    }
}

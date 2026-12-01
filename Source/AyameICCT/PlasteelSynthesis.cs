using System;
using System.Collections.Generic;
using RimWorld;
using RimWorld.Planet;
using Verse;

namespace AyameICCT
{
    internal static class PlasteelSynthesis
    {
        internal const string WasteRecipe = "AyameICCT_Process_Wastepack_Plasteel";

        internal static bool IsSynthesis(RecipeDef recipe)
        {
            return recipe?.defName == "AyameICCT_Make_Plasteel"
                || recipe?.defName == "AyameICCT_Make_Plasteel_Bulk"
                || recipe?.defName == WasteRecipe;
        }

        internal static IEnumerable<Thing> LegalStacks(IEnumerable<Thing> products)
        {
            foreach (Thing product in products)
            {
                if (product.stackCount <= 0)
                {
                    product.Destroy();
                    continue;
                }
                int limit = Math.Max(1, product.def.stackLimit);
                while (product.stackCount > limit)
                {
                    yield return product.SplitOff(limit);
                }
                yield return product;
            }
        }

        internal static void Completed(Bill_Production bill, Pawn worker)
        {
            if (bill.recipe?.defName != WasteRecipe || !ModsConfig.BiotechActive)
            {
                return;
            }

            // The bill giver remains on the map even when an automatic table uses an unspawned worker.
            Thing giver = bill.billStack?.billGiver as Thing;
            Map map = giver?.MapHeld;
            IntVec3 anchor = IntVec3.Invalid;
            if (map != null)
            {
                anchor = giver.def.hasInteractionCell && giver.InteractionCell.InBounds(map)
                    ? giver.InteractionCell : giver.PositionHeld;
            }
            if (map == null || !anchor.InBounds(map))
            {
                map = worker?.MapHeld;
                anchor = worker?.PositionHeld ?? IntVec3.Invalid;
            }

            if (map != null && anchor.InBounds(map))
            {
                DissolveOnMap(map, PollutionRoot(anchor, map));
            }
            else
            {
                PlanetTile tile = giver?.Tile ?? PlanetTile.Invalid;
                if (!tile.Valid)
                {
                    tile = worker?.Tile ?? PlanetTile.Invalid;
                }
                if (tile.Valid)
                {
                    Thing waste = ThingMaker.MakeThing(ThingDefOf.Wastepack);
                    waste.stackCount = 5;
                    try
                    {
                        waste.TryGetComp<CompDissolution>().Notify_AbandonedAtTile(tile);
                    }
                    finally
                    {
                        waste.Destroy();
                    }
                }
            }
        }

        private static IntVec3 PollutionRoot(IntVec3 anchor, Map map)
        {
            if (anchor.CanPollute(map) || anchor.IsPolluted(map))
            {
                return anchor;
            }
            IntVec3 nearest = anchor;
            int distance = int.MaxValue;
            foreach (IntVec3 cell in map.AllCells)
            {
                int candidateDistance = cell.DistanceToSquared(anchor);
                if (candidateDistance < distance && (cell.CanPollute(map) || cell.IsPolluted(map)))
                {
                    nearest = cell;
                    distance = candidateDistance;
                }
            }
            return nearest;
        }

        private static void DissolveOnMap(Map map, IntVec3 root)
        {
            int remaining = 5;
            while (remaining > 0)
            {
                Thing waste = ThingMaker.MakeThing(ThingDefOf.Wastepack);
                int amount = Math.Min(remaining, Math.Max(1, waste.def.stackLimit));
                waste.stackCount = amount;
                waste.Position = root;
                try
                {
                    // SpawnSetup registers this short-lived waste without GenSpawn's item-wiping pass.
                    // Native dissolution needs Spawned for goodwill and a real Map/Position for infestation.
                    waste.SpawnSetup(map, false);
                    waste.TryGetComp<CompDissolution>().TriggerDissolutionEvent(amount);
                }
                finally
                {
                    if (!waste.Destroyed)
                    {
                        waste.Destroy();
                    }
                }
                remaining -= amount;
            }
        }
    }
}

using System.Collections.Generic;
using RimWorld;
using Verse;

namespace AyameICCT
{
    public sealed class RecipeWorkerCounter_FirstProduct : RecipeWorkerCounter
    {
        public override bool CanCountProducts(Bill_Production bill)
        {
            return recipe.specialProducts == null && recipe.products != null && recipe.products.Count > 0;
        }

        public override int CountProducts(Bill_Production bill)
        {
            ThingDef primary = recipe.products[0].thingDef;
            ISlotGroup group = bill.GetIncludeSlotGroup();
            if (group != null)
            {
                return Count(group.HeldThings, bill, primary);
            }

            int total = Count(bill.Map.listerThings.ThingsOfDef(primary), bill, primary);
            foreach (IHaulSource source in bill.Map.haulDestinationManager.AllHaulSourcesListForReading)
            {
                total += Count(source.GetDirectlyHeldThings(), bill, primary);
            }
            foreach (Pawn pawn in bill.Map.mapPawns.SpawnedPawnsInFaction(Faction.OfPlayer))
            {
                Thing carried = pawn.carryTracker?.CarriedThing;
                if (carried != null && CountValidThing(carried, bill, primary))
                {
                    total += carried.stackCount;
                }
            }
            if (bill.includeEquipped)
            {
                foreach (Pawn pawn in bill.Map.mapPawns.FreeColonistsSpawned)
                {
                    total += Count(pawn.equipment.AllEquipmentListForReading, bill, primary);
                    total += Count(pawn.apparel.WornApparel, bill, primary);
                    total += Count(pawn.inventory.GetDirectlyHeldThings(), bill, primary);
                }
            }
            return total;
        }

        private int Count(IEnumerable<Thing> things, Bill_Production bill, ThingDef primary)
        {
            int total = 0;
            foreach (Thing thing in things)
            {
                Thing inner = thing.GetInnerIfMinified();
                if (CountValidThing(inner, bill, primary))
                {
                    total += inner.stackCount;
                }
            }
            return total;
        }
    }
}

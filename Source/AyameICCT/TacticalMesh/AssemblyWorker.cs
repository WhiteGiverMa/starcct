using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using RimWorld;
using Verse;

namespace AyameICCT;

public sealed class AssemblyPlan : DefModExtension
{
    public PawnKindDef kind;
    public bool armed = false;
}

[HarmonyPatch(typeof(Bill), nameof(Bill.IsFixedOrAllowedIngredient), typeof(Thing))]
public sealed class AssemblyWorker : RecipeWorker
{
    private static bool Eligible(Corpse corpse) => corpse.InnerPawn is { Dead: true, Discarded: false } mech &&
        mech.Faction == Faction.OfPlayer && mech.RaceProps.IsMechanoid && mech.OverseerSubject != null;

    [HarmonyPostfix]
    private static void Filter(Bill __instance, Thing thing, ref bool __result)
    {
        if (__result && thing is Corpse corpse && __instance.recipe.Worker is AssemblyWorker)
            __result = Eligible(corpse);
    }

    // Toils_Recipe calls ConsumeIngredient before Notify_IterationCompleted. Keep the corpse intact
    // until ResurrectionUtility has detached the original pawn and destroyed its container.
    public override void ConsumeIngredient(Thing ingredient, RecipeDef recipe, Map map) { }

    public override void Notify_IterationCompleted(Pawn billDoer, List<Thing> ingredients)
    {
        Map map = billDoer.Map;
        Thing bench = billDoer.CurJob.targetA.Thing;
        IntVec3 cell = GenAdj.CellsAdjacent8Way(bench).FirstOrDefault(c => c.InBounds(map) &&
            c.Standable(map) && c.GetFirstPawn(map) == null, billDoer.Position);
        AssemblyPlan plan = recipe.GetModExtension<AssemblyPlan>();
        Pawn mech;
        if (plan == null)
        {
            Corpse corpse = ingredients.OfType<Corpse>().FirstOrDefault();
            if (corpse == null || !Eligible(corpse) || !ResurrectionUtility.TryResurrect(mech = corpse.InnerPawn,
                new ResurrectionParams { dontSpawn = true, restoreMissingParts = true, noLord = true }))
            {
                Messages.Message("ICCT_RefitFailed".Translate(), bench, MessageTypeDefOf.RejectInput);
                return;
            }
            foreach (var injury in mech.health.hediffSet.hediffs.OfType<Hediff_Injury>().ToArray())
                mech.health.RemoveHediff(injury);
            ReprogrammingKeyUtility.EnsureName(mech);
        }
        else
        {
            mech = PawnGenerator.GeneratePawn(new PawnGenerationRequest(plan.kind, Faction.OfPlayer,
                forceGenerateNewPawn: true, fixedBiologicalAge: 0, canGeneratePawnRelations: false));
            if (plan.armed)
            {
                mech.apparel.Wear((Apparel)Make("AyameICCT_Apparel_TacticalFastHelmet"));
                mech.apparel.Wear((Apparel)Make("AyameICCT_Apparel_TacticalCommsRig"));
                mech.equipment.AddEquipment((ThingWithComps)Make("Gun_AssaultRifle"));
            }
        }
        foreach (Thing item in ingredients)
            if (item is not Corpse) base.ConsumeIngredient(item, recipe, map);
        GenSpawn.Spawn(mech, cell, map);
        mech.TryGetComp<CompCanBeDormant>()?.WakeUp();
        if (mech.needs.energy != null) mech.needs.energy.CurLevelPercentage = 1;
        var mesh = GameComponent_TacticalMesh.Mesh;
        mesh.Refresh();
        mesh.Transfer(mech, mesh.Controller);
        if (plan == null && mech.apparel != null)
            foreach (var item in mech.apparel.WornApparel) item.Notify_PawnResurrected(mech);
    }

    private static Thing Make(string name) => ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed(name));
}

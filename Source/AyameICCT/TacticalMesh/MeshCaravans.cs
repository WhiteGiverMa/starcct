using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using RimWorld.Planet;
using Verse;
using static AyameICCT.GameComponent_TacticalMesh;

namespace AyameICCT;

// Only travel decisions need the physical escort leader. Other systems must see the actual Overseer relation.
[HarmonyPatch]
internal static class MeshCaravans
{
    private static IEnumerable<MethodBase> TargetMethods()
    {
        yield return AccessTools.Method(typeof(Dialog_FormCaravan), "ShouldShowWarningForMechWithoutMechanitor");
        yield return AccessTools.Method(typeof(Dialog_FormCaravan), "Notify_TransferablesChanged");
        yield return AccessTools.Method(typeof(CaravanExitMapUtility), nameof(CaravanExitMapUtility.FindCaravanToJoinFor));
    }

    private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
    {
        var original = AccessTools.Method(typeof(MechanitorUtility), nameof(MechanitorUtility.GetOverseer));
        var leader = AccessTools.Method(typeof(MeshCaravans), nameof(TravelLeader));
        foreach (var instruction in instructions)
        {
            if (instruction.Calls(original)) instruction.operand = leader;
            yield return instruction;
        }
    }

    private static Pawn TravelLeader(Pawn mech)
    {
        Pawn owner = mech.GetOverseer();
        if (!IsController(owner)) return owner;
        var group = mech.GetMechControlGroup();
        if (group?.WorkMode != MechWorkModeDefOf.Escort) return null;
        Pawn pivot = Mesh.Order(group)?.pivot;
        return pivot != mech && pivot is { Dead: false, Destroyed: false } && pivot.Faction == Faction.OfPlayer ? pivot : null;
    }
}

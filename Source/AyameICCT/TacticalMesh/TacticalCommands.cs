using System;
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using RimWorld;
using RimWorld.Planet;
using Texture2D = UnityEngine.Texture2D;
using Verse;
using static AyameICCT.GameComponent_TacticalMesh;

namespace AyameICCT;

[HarmonyPatch]
internal static class TacticalCommands
{
    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "get_TotalBandwidth")]
    private static bool Capacity(Pawn_MechanitorTracker __instance, ref int __result)
    {
        if (!IsController(__instance.Pawn)) return true;
        __result = Mesh.Bandwidth;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "get_TotalAvailableControlGroups")]
    private static bool GroupsAvailable(Pawn_MechanitorTracker __instance, ref int __result)
    {
        if (!IsController(__instance.Pawn)) return true;
        __result = Mesh.Groups;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "Notify_ControlGroupAmountMayChanged")]
    private static bool Resize(Pawn_MechanitorTracker __instance)
    {
        if (!IsController(__instance.Pawn)) return true;
        Mesh.SyncGroups(__instance);
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "Notify_BandwidthChanged")]
    private static bool BandwidthChanged(Pawn_MechanitorTracker __instance)
    {
        if (!IsController(__instance.Pawn)) return true;
        Mesh.UpdateControl(__instance);
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "get_CanControlMechs")]
    private static bool Online(Pawn_MechanitorTracker __instance, ref AcceptanceReport __result)
    {
        if (!IsController(__instance.Pawn)) return true;
        __result = true;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(MechanitorUtility), "CanDraftMech")]
    private static bool Draft(Pawn mech, ref AcceptanceReport __result)
    {
        if (!IsOffline(mech)) return true;
        __result = "ICCT_OverCapacity".Translate();
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_DraftController), "set_Drafted")]
    private static bool SetDraft(Pawn_DraftController __instance, bool value) => !value || !IsOffline(__instance.pawn);

    [HarmonyPrefix, HarmonyPatch(typeof(MechanitorUtility), "InMechanitorCommandRange")]
    private static bool Range(Pawn mech, ref bool __result)
    {
        if (!IsController(mech.GetOverseer())) return true;
        __result = true;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "CanCommandTo")]
    private static bool Command(Pawn_MechanitorTracker __instance, ref bool __result)
    {
        if (!IsController(__instance.Pawn) && !HasRig(__instance.Pawn)) return true;
        __result = true;
        return false;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_MechanitorTracker), "DrawCommandRadius")]
    private static bool Radius(Pawn_MechanitorTracker __instance) =>
        !IsController(__instance.Pawn) && !HasRig(__instance.Pawn);

    [HarmonyPrefix, HarmonyPatch(typeof(TransferableUIUtility), "DrawOverseerIcon")]
    private static bool ShowOverseer(Pawn overseer) => !IsController(overseer);

    [HarmonyPostfix, HarmonyPatch(typeof(Pawn), "GetInspectString")]
    private static void Inspect(Pawn __instance, ref string __result)
    {
        if (Relay(__instance)) __result += "\n" + Mesh.Summary;
        if (IsOffline(__instance)) __result += "\n" + "ICCT_OverCapacity".Translate();
    }

    [HarmonyPostfix, HarmonyPatch(typeof(Pawn), "GetGizmos")]
    private static IEnumerable<Gizmo> Commands(IEnumerable<Gizmo> __result, Pawn __instance)
    {
        foreach (Gizmo gizmo in __result) yield return gizmo;
        Pawn p = __instance;
        if (p.Dead || !p.Spawned || p.Faction != Faction.OfPlayer) yield break;
        if (Relay(p))
            foreach (var gizmo in Mesh.Controls()) yield return gizmo;
        if (MechanitorUtility.IsMechanitor(p))
            foreach (var gizmo in Orders(p.mechanitor)) yield return gizmo;
        if (!p.IsColonyMech || p.OverseerSubject == null) yield break;
        yield return Button("Transfer", "TransferOverseer", () => TransferMenu(p));
        if (p.GetMechControlGroup() is { } group)
        {
            if (group.WorkMode.defName == "AyameICCT_Overwatch")
                yield return Button("Anchor", "SetAnchor", () => Target(group, false));
            if (group.WorkMode == MechWorkModeDefOf.Escort && IsController(group.Tracker.Pawn))
                yield return Button("Escort", "SetAnchor", () => Target(group, true));
        }
        if (SoldierApparel.IsSoldier(p) && (p.equipment.Primary != null || p.apparel.WornApparelCount > 0))
            yield return Button("Drop", "TransferOverseer", () => SoldierApparel.Drop(p));
    }

    internal static Command_Action Button(string key, string icon, Action action) => new()
    {
        defaultLabel = ("ICCT_" + key).Translate(),
        defaultDesc = ("ICCT_" + key + "Desc").Translate(),
        icon = ContentFinder<Texture2D>.Get("UI/Icons/WorkMode/" + icon),
        action = action
    };

    internal static IEnumerable<Gizmo> Orders(Pawn_MechanitorTracker tracker)
    {
        yield return Button("Anchor", "SetAnchor", () => SelectGroup(tracker, false));
        if (IsController(tracker.Pawn))
            yield return Button("Escort", "SetAnchor", () => SelectGroup(tracker, true));
    }

    private static void SelectGroup(Pawn_MechanitorTracker tracker, bool escort)
    {
        var options = tracker.controlGroups
            .Where(g => !IsController(tracker.Pawn) || g.Index <= Mesh.Groups || g.AssignedMechs.Count > 0)
            .Select(g => new FloatMenuOption(g.LabelIndexWithWorkMode,
            () => Target(g, escort))).ToList();
        if (options.Count > 0) Find.WindowStack.Add(new FloatMenu(options));
    }

    private static void Target(MechanitorControlGroup group, bool escort)
    {
        Map map = Find.CurrentMap;
        var parameters = new TargetingParameters
        {
            canTargetLocations = !escort, canTargetBuildings = false, canTargetPawns = escort,
            validator = t => escort ? t.Thing is Pawn { Spawned: true, Dead: false } p && p.Faction == Faction.OfPlayer
                : t.Cell.InBounds(map) && t.Cell.Standable(map)
        };
        Find.Targeter.BeginTargeting(parameters, target =>
        {
            if (Find.CurrentMap != map) return;
            TacticalOrder order = Mesh.Order(group, true);
            if (escort) order.pivot = target.Pawn;
            else { order.map = map; order.anchor = target.Cell; }
            group.SetWorkMode(escort ? MechWorkModeDefOf.Escort :
                DefDatabase<MechWorkModeDef>.GetNamed("AyameICCT_Overwatch"));
            foreach (Pawn member in group.MechsForReading.ToArray())
                if (member.Spawned && !member.Drafted) member.jobs.CheckForJobOverride();
        });
    }

    [HarmonyPostfix, HarmonyPatch(typeof(WorkModeDrawer_Escort), "GetTargetForLine")]
    private static void EscortLine(MechanitorControlGroup group, ref GlobalTargetInfo __result)
    {
        if (!IsController(group.Tracker.Pawn)) return;
        __result = Mesh.Order(group)?.pivot is { Spawned: true } pivot ? pivot : GlobalTargetInfo.Invalid;
    }

    private static void TransferMenu(Pawn mech)
    {
        if (!IsController(mech.GetOverseer()))
        {
            Mesh.Transfer(mech, Mesh.Controller);
            return;
        }
        var options = new List<FloatMenuOption>();
        foreach (Pawn p in PawnsFinder.AllMapsCaravansAndTravellingTransporters_Alive_OfPlayerFaction)
        {
            if (IsController(p) || !MechanitorUtility.IsMechanitor(p)) continue;
            bool fits = CanAccept(mech, p);
            options.Add(new FloatMenuOption(p.LabelShortCap + (fits ? "" : " (" + "InsufficientBandwidth".Translate() + ")"),
                fits ? () => Mesh.Transfer(mech, p) : null));
        }
        if (options.Count == 0) options.Add(new FloatMenuOption("ICCT_NoMechanitor".Translate(), null));
        Find.WindowStack.Add(new FloatMenu(options));
    }
}

using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    public sealed class CompProperties_LingxingBR : CompProperties
    {
        public CompProperties_LingxingBR()
        {
            compClass = typeof(CompLingxingBR);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_LingxingBR_SemiAutoMechanic".Translate(),
                "AyameICCT_LingxingBR_SemiAutoDesc".Translate(), 4150);
        }
    }

    public sealed class CompLingxingBR : ThingComp
    {
        public const string SemiAutoIconPath = "UI/Icons/LingxingBR_Mode_Semi";

        private Command_Action cachedModeGizmo;

        internal Command_Action GetModeGizmo()
        {
            if (cachedModeGizmo != null)
            {
                return cachedModeGizmo;
            }
            Command_Action gizmo = new Command_Action
            {
                defaultLabel = "AyameICCT_LingxingBR_SemiAuto".Translate(),
                defaultDesc = "AyameICCT_LingxingBR_SemiAutoDesc".Translate(),
                icon = ContentFinder<Texture2D>.Get(SemiAutoIconPath, false) ?? BaseContent.BadTex,
                groupKey = 814215,
                action = () => { }
            };
            gizmo.Disable("AyameICCT_LingxingBR_FullAutoLocked".Translate());
            cachedModeGizmo = gizmo;
            return cachedModeGizmo;
        }
    }

    internal static class LingxingBRIntegration
    {
        internal static IEnumerable<Gizmo> AppendGizmos(Pawn_EquipmentTracker equipment)
        {
            CompLingxingBR comp = equipment?.Primary?.GetComp<CompLingxingBR>();
            Pawn pawn = equipment?.pawn;
            if (comp != null && pawn != null && pawn.Faction == Faction.OfPlayer)
            {
                yield return comp.GetModeGizmo();
            }
        }
    }
}

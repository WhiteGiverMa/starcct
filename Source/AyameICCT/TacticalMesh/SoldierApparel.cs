using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT;

// Tool users have apparel and equipment trackers. Register only this frame for the human apparel nodes.
public sealed class SoldierApparel : DynamicPawnRenderNodeSetup_Apparel
{
    public override bool HumanlikeOnly => false;
    internal static bool IsSoldier(Pawn p) => p.def.defName == "AyameICCT_Mech_HumanoidSoldier";

    public override IEnumerable<(PawnRenderNode node, PawnRenderNode parent)> GetDynamicNodes(Pawn pawn, PawnRenderTree tree)
    {
        if (!IsSoldier(pawn)) yield break;
        foreach (var node in base.GetDynamicNodes(pawn, tree)) yield return node;
    }

    internal static void Drop(Pawn p)
    {
        var menu = new List<FloatMenuOption>();
        if (p.equipment.Primary is { } gun)
            menu.Add(new FloatMenuOption(gun.LabelCap, () => p.equipment.TryDropEquipment(gun, out _, p.Position, false)));
        foreach (Apparel item in p.apparel.WornApparel)
            menu.Add(new FloatMenuOption(item.LabelCap, () => p.apparel.TryDrop(item, out _, p.Position, false)));
        Find.WindowStack.Add(new FloatMenu(menu));
    }
}

public sealed class SoldierWear : FloatMenuOptionProvider_Wear
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        SoldierApparel.IsSoldier(context.FirstSelectedPawn) && base.AppliesInt(context);
}

public sealed class SoldierEquip : FloatMenuOptionProvider_Equip
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        SoldierApparel.IsSoldier(context.FirstSelectedPawn) && base.AppliesInt(context);
}

public sealed class CompSoldierFrame : ThingComp
{
    public override void PostPostMake() => Fit();
    public override void PostSpawnSetup(bool respawningAfterLoad) => Fit();
    public override void PostExposeData()
    {
        if (Scribe.mode == LoadSaveMode.PostLoadInit) Fit();
    }

    private void Fit()
    {
        Pawn pawn = (Pawn)parent;
        pawn.story ??= new Pawn_StoryTracker(pawn);
        pawn.story.bodyType = BodyTypeDefOf.Male;
        pawn.story.headType = DefDatabase<HeadTypeDef>.GetNamed("Male_AverageNormal");
        pawn.story.hairDef = HairDefOf.Bald;
    }
}

public sealed class SoldierHead : PawnRenderNode_Head
{
    public SoldierHead(Pawn pawn, PawnRenderNodeProperties props, PawnRenderTree tree) : base(pawn, props, tree) { }
    public override Graphic GraphicFor(Pawn pawn) => GraphicDatabase.Get<Graphic_Multi>(
        "Things/Pawn/Mech/HumanoidSoldier/Head", ShaderDatabase.Cutout, Vector2.one, Color.white);
}

public sealed class CompPikemanLivery : ThingComp
{
    internal static readonly string[] Paints = { "BlackIron", "GreenCamo", "DesertCamo", "RedWhiteMecha" };
    private string paint = "BlackIron";
    internal string Path => "Things/Pawn/Mech/IndustrialPikeman/" + paint;

    public override void PostExposeData() => Scribe_Values.Look(ref paint, "paint", "BlackIron");

    public override IEnumerable<Gizmo> CompGetGizmosExtra()
    {
        if (parent.Faction != Faction.OfPlayer) yield break;
        yield return TacticalCommands.Button("Paint", "Overwatch", () =>
        {
            var menu = new List<FloatMenuOption>();
            foreach (string choice in Paints)
                menu.Add(new FloatMenuOption(("ICCT_" + choice).Translate(), () =>
                {
                    paint = choice;
                    ((Pawn)parent).Drawer.renderer.SetAllGraphicsDirty();
                }));
            Find.WindowStack.Add(new FloatMenu(menu));
        });
    }
}

public sealed class PikemanHull : PawnRenderNode_AnimalPart_Body
{
    public PikemanHull(Pawn pawn, PawnRenderNodeProperties props, PawnRenderTree tree) : base(pawn, props, tree) { }
    public override Graphic GraphicFor(Pawn pawn) => GraphicDatabase.Get<Graphic_Multi>(
        pawn.GetComp<CompPikemanLivery>().Path, ShaderDatabase.Cutout,
        pawn.ageTracker.CurKindLifeStage.bodyGraphicData.drawSize, Color.white);
}

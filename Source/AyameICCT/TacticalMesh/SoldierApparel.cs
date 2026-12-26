using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT;

// Tool users have apparel and equipment trackers. Build apparel nodes with RenderNodePawnType.Any
// because vanilla DynamicPawnRenderNodeSetup_Apparel leaves pawnType at HumanlikeOnly and filters non-Humanlike mechs out.
public sealed class SoldierApparel : DynamicPawnRenderNodeSetup_Apparel
{
    public override bool HumanlikeOnly => false;
    internal static bool IsSoldier(Pawn p) => p?.def.defName == "AyameICCT_Mech_HumanoidSoldier";

    public override IEnumerable<(PawnRenderNode node, PawnRenderNode parent)> GetDynamicNodes(Pawn pawn, PawnRenderTree tree)
    {
        if (!IsSoldier(pawn) || pawn.apparel == null || pawn.apparel.WornApparelCount == 0)
            yield break;

        CompSoldierFrame.EnsureStory(pawn);
        var layerOffsets = new Dictionary<PawnRenderNode, int>();
        tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.ApparelHead, out PawnRenderNode headApparelNode);
        tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.ApparelBody, out PawnRenderNode bodyApparelNode);

        foreach (Apparel ap in pawn.apparel.WornApparel)
        {
            if (ap.def.IsWeapon)
                continue;

            if (ap.def.apparel.HasDefinedGraphicProperties)
            {
                foreach (PawnRenderNodeProperties prop in ap.def.apparel.RenderNodeProperties)
                {
                    if (prop == null || prop.pawnType == PawnRenderNodeProperties.RenderNodePawnType.NonHumanlikeOnly)
                        continue;
                    if (prop.parentTagDef != null && !tree.TryGetNodeByTag(prop.parentTagDef, out _))
                        continue;
                    var customNode = (PawnRenderNode)Activator.CreateInstance(prop.nodeClass, pawn, prop, tree);
                    customNode.apparel = ap;
                    yield return (customNode, null);
                }
            }

            if (!ApparelGraphicRecordGetter.TryGetGraphicApparel(ap, pawn.story.bodyType, pawn.Drawer.renderer.StatueColor.HasValue, out _))
                continue;

            DrawData drawData = ap.def.apparel.drawData;
            ApparelLayerDef lastLayer = ap.def.apparel.LastLayer;
            bool isHead = lastLayer == ApparelLayerDefOf.Overhead || lastLayer == ApparelLayerDefOf.EyeCover;
            PawnRenderNode targetParent = null;
            if (ap.def.apparel.parentTagDef != null && tree.TryGetNodeByTag(ap.def.apparel.parentTagDef, out PawnRenderNode tagNode))
            {
                targetParent = tagNode;
                if (headApparelNode != null && targetParent == headApparelNode)
                    isHead = true;
                else if (bodyApparelNode != null && targetParent == bodyApparelNode)
                    isHead = false;
            }

            PawnRenderNodeProperties props = null;
            if (headApparelNode != null && isHead)
            {
                targetParent ??= headApparelNode;
                int offset = layerOffsets.GetValueOrDefault(targetParent, 0);
                props = new PawnRenderNodeProperties
                {
                    debugLabel = ap.def.defName,
                    workerClass = typeof(PawnRenderNodeWorker_Apparel_Head),
                    baseLayer = targetParent.Props.baseLayer + offset,
                    drawData = drawData,
                    parentTagDef = ap.def.apparel.parentTagDef ?? PawnRenderNodeTagDefOf.ApparelHead,
                    pawnType = PawnRenderNodeProperties.RenderNodePawnType.Any
                };
            }
            else if (bodyApparelNode != null)
            {
                targetParent ??= bodyApparelNode;
                int offset = layerOffsets.GetValueOrDefault(targetParent, 0);
                props = new PawnRenderNodeProperties
                {
                    debugLabel = ap.def.defName,
                    workerClass = typeof(PawnRenderNodeWorker_Apparel_Body),
                    baseLayer = targetParent.Props.baseLayer + offset,
                    drawData = drawData,
                    parentTagDef = ap.def.apparel.parentTagDef ?? PawnRenderNodeTagDefOf.ApparelBody,
                    pawnType = PawnRenderNodeProperties.RenderNodePawnType.Any
                };
                if (drawData == null && !ap.def.apparel.shellRenderedBehindHead)
                {
                    if (lastLayer == ApparelLayerDefOf.Shell)
                        props.drawData = DrawData.NewWithData(new DrawData.RotationalData(Rot4.North, 88f));
                    else if (ap.RenderAsPack())
                        props.drawData = DrawData.NewWithData(new DrawData.RotationalData(Rot4.North, 93f), new DrawData.RotationalData(Rot4.South, -3f));
                }
            }

            if (props != null)
            {
                yield return (new PawnRenderNode_Apparel(pawn, props, tree, ap, isHead), targetParent);
                if (targetParent != null && !layerOffsets.TryAdd(targetParent, 1))
                    layerOffsets[targetParent]++;
            }
        }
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
    public override void PostPostMake() => EnsureStory((Pawn)parent);
    public override void PostSpawnSetup(bool respawningAfterLoad) => EnsureStory((Pawn)parent);
    public override void PostExposeData()
    {
        if (Scribe.mode == LoadSaveMode.PostLoadInit) EnsureStory((Pawn)parent);
    }

    internal static void EnsureStory(Pawn pawn)
    {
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

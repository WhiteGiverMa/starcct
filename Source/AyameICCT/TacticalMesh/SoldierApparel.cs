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

    private Graphic turret;

    public override void PostExposeData() => Scribe_Values.Look(ref paint, "paint", "BlackIron");

    public override void PostSpawnSetup(bool respawningAfterLoad)
    {
        // A refurbished hull or an older save can lack its integral gun.
        var pawn = (Pawn)parent;
        if (!pawn.Dead && pawn.equipment is { Primary: null } equipment)
            equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed(CIWSMount.Weapon)));
    }

    internal Graphic TurretGraphic(ThingWithComps gun)
    {
        if (turret != null) return turret;
        string path = "Things/Item/Equipment/WeaponRanged/UltralightCIWS145_" + paint;
        turret = ContentFinder<Texture2D>.Get(path, false) != null
            ? GraphicDatabase.Get<Graphic_Single>(path, ShaderDatabase.Cutout, gun.def.graphicData.drawSize, Color.white)
            : gun.Graphic;
        return turret;
    }

    public override IEnumerable<Gizmo> CompGetGizmosExtra()
    {
        if (parent.Faction != Faction.OfPlayer) yield break;
        var pawn = (Pawn)parent;
        if (pawn.equipment?.Primary?.GetComp<CompUltralightCIWS>() is { } gun)
            yield return gun.AmmoCommand(pawn);
        yield return TacticalCommands.Button("Paint", "Overwatch", () =>
        {
            var menu = new List<FloatMenuOption>();
            foreach (string choice in Paints)
                menu.Add(new FloatMenuOption(("ICCT_" + choice).Translate(), () =>
                {
                    paint = choice;
                    turret = null;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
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

public sealed class PikemanHullWorker : PawnRenderNodeWorker_AnimalBody
{
    // Hull art is 512 px at 2.25 cells. West mirrors only the hull's east socket.
    internal static Vector3 Socket(Rot4 facing) => facing.AsInt switch
    {
        0 => new Vector3(0f, 0f, 0.3252f),
        1 => new Vector3(-0.0527f, 0f, 0.3955f),
        2 => new Vector3(0f, 0f, 0.3164f),
        _ => new Vector3(0.0527f, 0f, 0.3955f)
    };

    // PostDraw runs on the draw thread after the hull, outside ParallelPreDraw.
    public override void PostDraw(PawnRenderNode node, PawnDrawParms parms, Mesh mesh, Matrix4x4 matrix)
    {
        base.PostDraw(node, parms, mesh, matrix);
        Pawn pawn = parms.pawn;
        var gun = pawn.equipment?.Primary;
        if (gun?.def.defName != CIWSMount.Weapon) return;

        Vector3 socket = Socket(parms.facing);
        Vector3 center = matrix.Position() + socket + Vector3.up * 0.03f;
        float angle = pawn.Rotation.AsAngle;
        if (pawn.stances?.curStance is Stance_Busy busy && busy.focusTarg.IsValid)
        {
            Vector3 target = busy.focusTarg.HasThing ? busy.focusTarg.Thing.DrawPos : busy.focusTarg.Cell.ToVector3Shifted();
            angle = (target - (pawn.DrawPos + socket)).AngleFlat();
        }
        EquipmentUtility.Recoil(gun.def, EquipmentUtility.GetRecoilVerb(pawn.equipment.PrimaryEq.AllVerbs),
            out Vector3 recoil, out _, angle);
        var graphic = pawn.GetComp<CompPikemanLivery>().TurretGraphic(gun);
        var size = gun.def.graphicData.drawSize;
        // The turret points east in the texture, with the pivot at its exact center.
        var transform = Matrix4x4.TRS(center + recoil, Quaternion.AngleAxis(angle - 90f, Vector3.up),
            new Vector3(size.x, 1f, size.y));
        GenDraw.DrawMeshNowOrLater(MeshPool.plane10, transform, graphic.MatSingleFor(gun), parms.DrawNow);
    }
}

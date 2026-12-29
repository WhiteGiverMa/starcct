using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using HarmonyLib;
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

    internal static bool IsControlledSoldier(Pawn p) =>
        IsSoldier(p) && p.IsColonyMechPlayerControlled && !p.InMentalState && !GameComponent_TacticalMesh.IsOffline(p);

    public static bool CanControlApparelVerb(Pawn p) =>
        p != null && (p.IsColonistPlayerControlled || IsControlledSoldier(p));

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
}

public sealed class SoldierWear : FloatMenuOptionProvider_Wear
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        SoldierApparel.IsControlledSoldier(context.FirstSelectedPawn) && base.AppliesInt(context);
}

public sealed class SoldierEquip : FloatMenuOptionProvider_Equip
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        SoldierApparel.IsControlledSoldier(context.FirstSelectedPawn) && base.AppliesInt(context);
}

public sealed class SoldierReload : FloatMenuOptionProvider_Reload
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        SoldierApparel.IsControlledSoldier(context.FirstSelectedPawn) && base.AppliesInt(context);
}

[HarmonyPatch]
internal static class SoldierPatches
{
    private static readonly Func<ITab_Pawn_Character, Pawn> CharacterTabPawn =
        AccessTools.MethodDelegate<Func<ITab_Pawn_Character, Pawn>>(
            AccessTools.PropertyGetter(typeof(ITab_Pawn_Character), "PawnToShowInfoAbout"));

    private static readonly Func<ITab_Pawn_Gear, bool> GearTabCanControl =
        AccessTools.MethodDelegate<Func<ITab_Pawn_Gear, bool>>(
            AccessTools.PropertyGetter(typeof(ITab_Pawn_Gear), "CanControl"));

    private static readonly Func<ITab_Pawn_Gear, Pawn> GearTabPawn =
        AccessTools.MethodDelegate<Func<ITab_Pawn_Gear, Pawn>>(
            AccessTools.PropertyGetter(typeof(ITab_Pawn_Gear), "SelPawnForGear"));

    private static readonly MethodInfo ColonistControlled =
        AccessTools.PropertyGetter(typeof(Pawn), nameof(Pawn.IsColonistPlayerControlled));

    private static readonly MethodInfo SoldierControlled =
        AccessTools.Method(typeof(SoldierApparel), nameof(SoldierApparel.CanControlApparelVerb));

    private static Type manPortableSamReloadType;

    internal static void InstallOptional(Harmony harmony)
    {
        MethodInfo sandyCanControl = AccessTools.Method(
            "Sandy_Detailed_RPG_Inventory.Sandy_Detailed_RPG_GearTab:get_CanControlColonist");
        if (sandyCanControl != null)
            harmony.Patch(sandyCanControl, postfix: new HarmonyMethod(typeof(SoldierPatches), nameof(SandyGearTabControl)));

        Type samType = AccessTools.TypeByName("Fortified.CompManPortableSAM");
        if (samType != null)
        {
            var transpiler = new HarmonyMethod(typeof(SoldierPatches), nameof(AllowSoldierApparelVerb));
            MethodInfo ready = AccessTools.PropertyGetter(samType, "ReadyForTerminalDefense");
            if (ready != null)
                harmony.Patch(ready, transpiler: transpiler);
            MethodInfo gizmos = AccessTools.Method(samType, "CompGetWornGizmosExtra");
            MethodInfo moveNext = gizmos != null ? AccessTools.EnumeratorMoveNext(gizmos) : null;
            if (moveNext != null)
                harmony.Patch(moveNext, transpiler: transpiler);
        }

        manPortableSamReloadType = AccessTools.TypeByName("Fortified.FloatMenuOptionProvider_ManPortableSAMReload");
        if (manPortableSamReloadType != null)
        {
            harmony.Patch(AccessTools.Method(typeof(FloatMenuOptionProvider), nameof(FloatMenuOptionProvider.SelectedPawnValid)),
                postfix: new HarmonyMethod(typeof(SoldierPatches), nameof(AllowManPortableSamReload)));
        }
    }

    // Cosmoneer initializes Pawn_StoryTracker solely for apparel rendering while leaving skills null.
    [HarmonyPrefix, HarmonyPatch(typeof(StatWorker), nameof(StatWorker.IsDisabledFor))]
    private static bool StatDisabled(Thing thing, ref bool __result)
    {
        if (thing is Pawn { skills: null } p && SoldierApparel.IsSoldier(p))
        {
            __result = false;
            return false;
        }
        return true;
    }

    [HarmonyPostfix, HarmonyPatch(typeof(ITab_Pawn_Character), nameof(ITab_Pawn_Character.IsVisible), MethodType.Getter)]
    private static void HideCharacterTab(ITab_Pawn_Character __instance, ref bool __result)
    {
        if (__result && SoldierApparel.IsSoldier(CharacterTabPawn(__instance)))
            __result = false;
    }

    [HarmonyTranspiler, HarmonyPatch(typeof(CompApparelVerbOwner), "CreateVerbTargetCommand")]
    private static IEnumerable<CodeInstruction> AllowSoldierApparelVerb(IEnumerable<CodeInstruction> instructions)
    {
        foreach (CodeInstruction ci in instructions)
        {
            if (ci.Calls(ColonistControlled))
            {
                yield return new CodeInstruction(OpCodes.Call, SoldierControlled)
                {
                    labels = ci.labels,
                    blocks = ci.blocks
                };
            }
            else
            {
                yield return ci;
            }
        }
    }

    [HarmonyPostfix, HarmonyPatch(typeof(Ability), nameof(Ability.GizmoDisabled))]
    private static void AbilityOffline(Ability __instance, ref string reason, ref bool __result)
    {
        if (!__result && GameComponent_TacticalMesh.IsOffline(__instance.pawn))
        {
            reason = "CannotOrderNonControlled".Translate();
            __result = true;
        }
    }

    [HarmonyPostfix, HarmonyPatch(typeof(ITab_Pawn_Gear), "get_CanControlColonist")]
    private static void GearTabControl(ITab_Pawn_Gear __instance, ref bool __result)
    {
        if (!__result && GearTabCanControl(__instance) && SoldierApparel.IsControlledSoldier(GearTabPawn(__instance)))
            __result = true;
    }

    [HarmonyPrefix, HarmonyPatch(typeof(ITab_Pawn_Gear), "InterfaceDrop")]
    private static bool BlockDropCIWS(Thing t) => t?.def.defName != CIWSMount.Weapon;

    private static void SandyGearTabControl(ref bool __result)
    {
        if (!__result && Find.Selector.SingleSelectedThing is Pawn pawn && !pawn.Downed &&
            pawn.CarriedBy == null && SoldierApparel.IsControlledSoldier(pawn))
            __result = true;
    }

    private static void AllowManPortableSamReload(FloatMenuOptionProvider __instance, Pawn pawn, ref bool __result)
    {
        if (!__result && __instance.GetType() == manPortableSamReloadType &&
            SoldierApparel.IsControlledSoldier(pawn) && !pawn.IsMutant &&
            pawn.health.capacities.CapableOf(PawnCapacityDefOf.Manipulation))
            __result = true;
    }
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
        pawn.abilities ??= new Pawn_AbilityTracker(pawn);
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
    internal string PaintName => paint;
    internal string Path => "Things/Pawn/Mech/IndustrialPikeman/" + paint;
    internal string MovingPath => Path + "_Moving";

    private Graphic turret;
    private Graphic coax;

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

    internal Graphic CoaxialGraphic(ThingWithComps gun)
    {
        if (coax != null) return coax;
        string path = "Things/Item/Equipment/WeaponRanged/CoaxialMG_" + paint;
        Vector2 size = gun?.def.graphicData?.drawSize ?? new Vector2(1.15f, 1.15f);
        coax = ContentFinder<Texture2D>.Get(path, false) != null
            ? GraphicDatabase.Get<Graphic_Single>(path, ShaderDatabase.Cutout, size, Color.white)
            : gun?.Graphic;
        return coax;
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
                    coax = null;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                }));
            Find.WindowStack.Add(new FloatMenu(menu));
        });
    }
}

public sealed class PikemanHull : PawnRenderNode_AnimalPart_Body
{
    public PikemanHull(Pawn pawn, PawnRenderNodeProperties props, PawnRenderTree tree) : base(pawn, props, tree) { }

    private static Graphic Load(Pawn pawn, string path) => GraphicDatabase.Get<Graphic_Multi>(
        path, ShaderDatabase.Cutout, pawn.ageTracker.CurKindLifeStage.bodyGraphicData.drawSize, Color.white);

    public override Graphic GraphicFor(Pawn pawn) => Load(pawn, pawn.GetComp<CompPikemanLivery>().Path);

    protected override IEnumerable<Graphic> GraphicsFor(Pawn pawn)
    {
        var livery = pawn.GetComp<CompPikemanLivery>();
        yield return Load(pawn, livery.Path);
        yield return Load(pawn, livery.MovingPath);
    }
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

    protected override Graphic GetGraphic(PawnRenderNode node, PawnDrawParms parms) =>
        !parms.Portrait && parms.pawn is { Spawned: true, Downed: false, Dead: false } p &&
        p.pather?.Moving == true && node.Graphics.Count > 1
            ? node.Graphics[1]
            : node.PrimaryGraphic;

    // PostDraw runs on the draw thread after the hull, outside ParallelPreDraw.
    public override void PostDraw(PawnRenderNode node, PawnDrawParms parms, Mesh mesh, Matrix4x4 matrix)
    {
        base.PostDraw(node, parms, mesh, matrix);
        Pawn pawn = parms.pawn;
        var gun = pawn.equipment?.Primary;
        if (gun?.def.defName != CIWSMount.Weapon) return;

        Vector3 socket = Socket(parms.facing);
        Vector3 turretBase = matrix.Position() + socket;
        float angle = pawn.Rotation.AsAngle;
        if (pawn.stances?.curStance is Stance_Busy busy && busy.focusTarg.IsValid)
        {
            Vector3 target = busy.focusTarg.HasThing ? busy.focusTarg.Thing.DrawPos : busy.focusTarg.Cell.ToVector3Shifted();
            angle = (target - (pawn.DrawPos + socket)).AngleFlat();
        }

        CompPikemanLivery livery = pawn.GetComp<CompPikemanLivery>();
        DrawCoaxial(pawn, parms, livery, turretBase, angle);

        Vector3 center = turretBase + Vector3.up * 0.03f;
        EquipmentUtility.Recoil(gun.def, EquipmentUtility.GetRecoilVerb(pawn.equipment.PrimaryEq.AllVerbs),
            out Vector3 recoil, out _, angle);
        var graphic = livery.TurretGraphic(gun);
        var size = gun.def.graphicData.drawSize;
        // The turret points east in the texture, with the pivot at its exact center.
        var transform = Matrix4x4.TRS(center + recoil, Quaternion.AngleAxis(angle - 90f, Vector3.up),
            new Vector3(size.x, 1f, size.y));
        GenDraw.DrawMeshNowOrLater(MeshPool.plane10, transform, graphic.MatSingleFor(gun), parms.DrawNow);
    }

    private static void DrawCoaxial(Pawn pawn, PawnDrawParms parms, CompPikemanLivery livery, Vector3 turretBase, float turretAngle)
    {
        SecondaryWeaponSlotState slot = pawn.GetComp<CompMultiWeapon>()?.GetSlot("coaxial");
        ThingWithComps coaxGun = slot?.weapon;
        Graphic graphic = livery?.CoaxialGraphic(coaxGun);
        if (graphic == null) return;

        float coaxAngle = turretAngle;
        if (!parms.Portrait && slot != null && (slot.isBursting || slot.warmupTicksLeft > 0) && slot.hasAimAngle)
            coaxAngle = slot.currentAngle;

        Quaternion rot = Quaternion.AngleAxis(coaxAngle - 90f, Vector3.up);
        // Local offset under the CIWS roof turret: +X forward, +Z left (matching V2 sprite layout).
        Vector3 localOffset = rot * new Vector3(0.2482f, 0f, 0.1922f);
        Vector3 recoil = Vector3.zero;
        if (coaxGun != null && slot?.ActiveVerb is Verb_LaunchProjectile coaxVerb)
            EquipmentUtility.Recoil(coaxGun.def, coaxVerb, out recoil, out _, coaxAngle);

        Vector2 size = coaxGun?.def.graphicData?.drawSize ?? new Vector2(1.15f, 1.15f);
        Vector3 pos = turretBase + localOffset + Vector3.up * 0.02f + recoil;
        var transform = Matrix4x4.TRS(pos, rot, new Vector3(size.x, 1f, size.y));
        Material mat = coaxGun != null ? graphic.MatSingleFor(coaxGun) : graphic.MatSingle;
        GenDraw.DrawMeshNowOrLater(MeshPool.plane10, transform, mat, parms.DrawNow);
    }
}

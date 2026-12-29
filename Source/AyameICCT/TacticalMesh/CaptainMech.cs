using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT;

public sealed class CompProperties_VOG40Ammo : CompProperties
{
    public ThingDef empProjectile;

    public CompProperties_VOG40Ammo() => compClass = typeof(CompVOG40Ammo);

    public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
    {
        foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            yield return entry;
        yield return SpecialMechanicsStats.CreateEntry("ICCT_VOG40Ammo".Translate(), "ICCT_VOG40AmmoDesc".Translate(), 4195);
        if (empProjectile != null)
            yield return SpecialMechanicsStats.CreateEntry(empProjectile.LabelCap, "ICCT_VOG40EMPDesc".Translate(), 4190);
    }
}

public sealed class CompVOG40Ammo : ThingComp, IMultiWeaponSlotGizmoProvider
{
    private bool useEmp;

    private ThingDef EmpProjectile => ((CompProperties_VOG40Ammo)props).empProjectile;
    private ThingDef FragProjectile => parent.def.Verbs[0].defaultProjectile;
    internal ThingDef Projectile => useEmp ? EmpProjectile : FragProjectile;

    public override void PostExposeData() => Scribe_Values.Look(ref useEmp, "vog40UseEmp");

    public IEnumerable<Gizmo> GetSlotGizmos(Pawn owner, SecondaryWeaponSlotState slot)
    {
        ThingDef current = Projectile;
        ThingDef next = useEmp ? FragProjectile : EmpProjectile;
        yield return new Command_Action
        {
            defaultLabel = current.LabelCap,
            defaultDesc = "AyameICCT_RedCannon_AmmoGizmoDesc".Translate(current.label, next.label),
            icon = ContentFinder<Texture2D>.Get(useEmp ? "UI/Icons/VOG40_Ammo_EMP" : "UI/Icons/VOG40_Ammo_Frag"),
            groupKey = useEmp ? 814362 : 814361,
            action = () =>
            {
                useEmp = !useEmp;
                slot?.ResetRuntimeAim();
            }
        };
    }
}

public sealed class Verb_ShootVOG40 : Verb_Shoot
{
    public override ThingDef Projectile => EquipmentSource?.GetComp<CompVOG40Ammo>()?.Projectile ?? base.Projectile;
}

internal static class CaptainMech
{
    internal const string DefName = "AyameICCT_Mech_Captain";
    internal const string VogSlotId = "vog40";

    internal static bool IsCaptain(Pawn p) => p?.def.defName == DefName;

    internal static bool IsControlledCaptain(Pawn p) =>
        IsCaptain(p) && p.IsColonyMechPlayerControlled && !p.InMentalState && !GameComponent_TacticalMesh.IsOffline(p);
}

internal static class CaptainWeaponFilter
{
    private const float MaxLightMass = 3.6f;

    private static readonly HashSet<string> DefaultBypassWeapons = new(StringComparer.Ordinal)
    {
        "AyameICCT_VectorPDW",
        "AyameICCT_BolivarSMG",
        "Gun_MachinePistol",
        "Gun_HeavySMG",
        "Gun_Autopistol",
        "Gun_Revolver",
        "Gun_PumpShotgun",
        "Gun_ChainShotgun"
    };

    private static readonly HashSet<string> DefaultAllowedTags = new(StringComparer.Ordinal)
    {
        "SimpleGun",
        "ShortShots",
        "CE_SMG",
        "CE_Sidearm",
        "DMS_MechWeaponLight",
        "IndustrialGun",
        "A_PDW"
    };

    private static readonly HashSet<string> BlockedWeaponDefs = new(StringComparer.Ordinal)
    {
        "AyameICCT_LingxingBR",
        "AyameICCT_CSLR4_SniperRifle",
        "AyameICCT_CSLR49_SniperRifle",
        "AyameICCT_RedCannon105mm",
        "AyameICCT_Gun_UltralightCIWS",
        "AyameICCT_Gun_CoaxialLMG",
        "AyameICCT_Gun_VOG40"
    };

    private static readonly HashSet<string> BlockedTags = new(StringComparer.Ordinal)
    {
        "SniperRifle",
        "GunHeavy",
        "GunSingleUse",
        "TurretGun",
        "CE_MachineGun",
        "CE_AI_Launcher",
        "CE_Launcher",
        "DMS_MechWeaponHeavy",
        "DMS_MechWeaponUltraHeavy"
    };

    private static bool cacheReady;
    private static readonly HashSet<string> AllowedTags = new(StringComparer.Ordinal);
    private static readonly HashSet<string> BypassWeapons = new(StringComparer.Ordinal);
    private static readonly Dictionary<ThingDef, bool> ResultCache = new();
    private static List<ThingDef> cachedUsableList;
    private static Type heavyExtType;
    private static FieldInfo heavyEquippableDefField;
    private static FieldInfo eqDefIsMountedField;
    private static FieldInfo eqDefBodySizeField;

    internal static void ResetCache()
    {
        cacheReady = false;
        AllowedTags.Clear();
        BypassWeapons.Clear();
        ResultCache.Clear();
        cachedUsableList = null;
    }

    private static void EnsureCache()
    {
        if (cacheReady)
            return;

        AllowedTags.Clear();
        foreach (string tag in DefaultAllowedTags)
            AllowedTags.Add(tag);

        BypassWeapons.Clear();
        foreach (string defName in DefaultBypassWeapons)
            BypassWeapons.Add(defName);

        heavyExtType = AccessTools.TypeByName("Fortified.HeavyEquippableExtension");
        if (heavyExtType != null)
        {
            heavyEquippableDefField = AccessTools.Field(heavyExtType, "EquippableDef");
            Type eqDefType = heavyEquippableDefField?.FieldType;
            if (eqDefType != null)
            {
                eqDefIsMountedField = AccessTools.Field(eqDefType, "IsMountedWeapon");
                eqDefBodySizeField = AccessTools.Field(eqDefType, "EquippableBaseBodySize");
            }
        }

        AbsorbDmsSoldatRules();
        cacheReady = true;
    }

    private static void AbsorbDmsSoldatRules()
    {
        ThingDef soldat = DefDatabase<ThingDef>.GetNamedSilentFail("DMS_Mech_Soldat");
        if (soldat?.modExtensions == null)
            return;

        Type mechWeaponExtType = AccessTools.TypeByName("Fortified.MechWeaponExtension");
        if (mechWeaponExtType == null)
            return;

        DefModExtension ext = soldat.modExtensions.Find(e => mechWeaponExtType.IsInstanceOfType(e));
        if (ext == null)
            return;

        if (AccessTools.Field(mechWeaponExtType, "UsableWeaponTags")?.GetValue(ext) is IEnumerable<string> tags)
        {
            foreach (string tag in tags)
            {
                if (!string.IsNullOrEmpty(tag) && !BlockedTags.Contains(tag))
                    AllowedTags.Add(tag);
            }
        }

        object rawBypasses = AccessTools.Field(mechWeaponExtType, "BypassUsableWeapons")?.GetValue(ext);
        if (rawBypasses is IEnumerable<string> bypassNames)
        {
            foreach (string defName in bypassNames)
            {
                if (string.IsNullOrEmpty(defName)) continue;
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                if (def != null && !IsHardBlocked(def))
                    BypassWeapons.Add(def.defName);
            }
        }
        else if (rawBypasses is IEnumerable<ThingDef> bypassDefs)
        {
            foreach (ThingDef def in bypassDefs)
            {
                if (def != null && !IsHardBlocked(def))
                    BypassWeapons.Add(def.defName);
            }
        }
    }

    public static bool CanEquip(ThingDef def)
    {
        if (def == null)
            return false;
        EnsureCache();
        if (ResultCache.TryGetValue(def, out bool cached))
            return cached;

        bool allowed = Evaluate(def);
        ResultCache[def] = allowed;
        return allowed;
    }

    private static bool Evaluate(ThingDef def)
    {
        if (!def.IsRangedWeapon || def.equipmentType != EquipmentType.Primary)
            return false;

        if (IsHardBlocked(def))
            return false;

        if (BypassWeapons.Contains(def.defName))
            return true;

        if (HasBlockedTagOrClass(def))
            return false;

        if (def.weaponTags != null)
        {
            for (int i = 0; i < def.weaponTags.Count; i++)
            {
                if (AllowedTags.Contains(def.weaponTags[i]))
                    return true;
            }
        }

        if (def.weaponClasses != null)
        {
            for (int i = 0; i < def.weaponClasses.Count; i++)
            {
                if (def.weaponClasses[i]?.defName == "RangedLight")
                    return true;
            }
        }

        return def.BaseMass <= MaxLightMass;
    }

    private static bool IsHardBlocked(ThingDef def)
    {
        if (def.destroyOnDrop || def.tradeability == Tradeability.None)
            return true;

        if (BlockedWeaponDefs.Contains(def.defName) || def.defName.StartsWith("AyameICCT_MW", StringComparison.Ordinal))
            return true;

        if (def.Verbs != null)
        {
            for (int i = 0; i < def.Verbs.Count; i++)
            {
                ThingDef proj = def.Verbs[i]?.defaultProjectile;
                if (proj?.projectile != null && proj.projectile.explosionRadius > 0f)
                    return true;
            }
        }

        if (heavyExtType != null && def.modExtensions != null)
        {
            DefModExtension heavy = def.modExtensions.Find(e => heavyExtType.IsInstanceOfType(e));
            if (heavy != null)
            {
                object eqDefObj = heavyEquippableDefField?.GetValue(heavy);
                if (eqDefObj != null)
                {
                    if (eqDefIsMountedField?.GetValue(eqDefObj) is true)
                        return true;
                    if (eqDefObj is Def eqDef && eqDef.defName == "MountedWeapon")
                        return true;
                    if (eqDefBodySizeField?.GetValue(eqDefObj) is float reqBody && reqBody >= 1.35f)
                        return true;
                }
            }
        }

        return false;
    }

    private static bool HasBlockedTagOrClass(ThingDef def)
    {
        if (def.weaponTags != null)
        {
            for (int i = 0; i < def.weaponTags.Count; i++)
            {
                string tag = def.weaponTags[i];
                if (string.IsNullOrEmpty(tag)) continue;
                if (BlockedTags.Contains(tag) || tag.StartsWith("MechanoidGun", StringComparison.Ordinal))
                    return true;
            }
        }

        if (def.weaponClasses != null)
        {
            for (int i = 0; i < def.weaponClasses.Count; i++)
            {
                string cls = def.weaponClasses[i]?.defName;
                if (cls is "RangedHeavy" or "LongShots")
                    return true;
            }
        }

        return false;
    }

    internal static List<ThingDef> AllUsableWeapons()
    {
        EnsureCache();
        if (cachedUsableList != null)
            return cachedUsableList;

        var list = new List<ThingDef>();
        List<ThingDef> all = DefDatabase<ThingDef>.AllDefsListForReading;
        for (int i = 0; i < all.Count; i++)
        {
            ThingDef def = all[i];
            if (CanEquip(def))
                list.Add(def);
        }
        list.Sort((a, b) => string.Compare(a.label, b.label, StringComparison.OrdinalIgnoreCase));
        cachedUsableList = list;
        return list;
    }
}

public sealed class CaptainEquip : FloatMenuOptionProvider_Equip
{
    protected override bool MechanoidCanDo => true;
    protected override bool AppliesInt(FloatMenuContext context) =>
        CaptainMech.IsControlledCaptain(context.FirstSelectedPawn) && base.AppliesInt(context);
}

[HarmonyPatch]
internal static class CaptainPatches
{
    private static readonly Func<ITab_Pawn_Gear, bool> GearTabCanControl =
        AccessTools.MethodDelegate<Func<ITab_Pawn_Gear, bool>>(
            AccessTools.PropertyGetter(typeof(ITab_Pawn_Gear), "CanControl"));

    private static readonly Func<ITab_Pawn_Gear, Pawn> GearTabPawn =
        AccessTools.MethodDelegate<Func<ITab_Pawn_Gear, Pawn>>(
            AccessTools.PropertyGetter(typeof(ITab_Pawn_Gear), "SelPawnForGear"));

    internal static void InstallOptional(Harmony harmony)
    {
        MethodInfo sandyCanControl = AccessTools.Method(
            "Sandy_Detailed_RPG_Inventory.Sandy_Detailed_RPG_GearTab:get_CanControlColonist");
        if (sandyCanControl != null)
            harmony.Patch(sandyCanControl, postfix: new HarmonyMethod(typeof(CaptainPatches), nameof(SandyGearTabControl)));
    }

    [HarmonyPostfix, HarmonyPatch(typeof(EquipmentUtility), nameof(EquipmentUtility.CanEquip),
        new[] { typeof(Thing), typeof(Pawn), typeof(string), typeof(bool) },
        new[] { ArgumentType.Normal, ArgumentType.Normal, ArgumentType.Out, ArgumentType.Normal })]
    private static void CanEquip(Thing thing, Pawn pawn, ref string cantReason, ref bool __result)
    {
        if (!__result || thing == null || !CaptainMech.IsCaptain(pawn))
            return;
        if (!CaptainWeaponFilter.CanEquip(thing.def))
        {
            cantReason = "ICCT_CaptainWeaponRestricted".Translate();
            __result = false;
        }
    }

    [HarmonyPrefix, HarmonyPatch(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.AddEquipment))]
    private static bool CanAdd(Pawn_EquipmentTracker __instance, ThingWithComps newEq)
    {
        if (!CaptainMech.IsCaptain(__instance?.pawn) || newEq == null)
            return true;
        return CaptainWeaponFilter.CanEquip(newEq.def);
    }

    [HarmonyPostfix, HarmonyPatch(typeof(ITab_Pawn_Gear), "get_CanControlColonist")]
    private static void GearTabControl(ITab_Pawn_Gear __instance, ref bool __result)
    {
        if (!__result && GearTabCanControl(__instance) && CaptainMech.IsControlledCaptain(GearTabPawn(__instance)))
            __result = true;
    }

    private static void SandyGearTabControl(ref bool __result)
    {
        if (!__result && Find.Selector.SingleSelectedThing is Pawn pawn && !pawn.Downed &&
            pawn.CarriedBy == null && CaptainMech.IsControlledCaptain(pawn))
            __result = true;
    }
}

public sealed class CompCaptainLivery : ThingComp
{
    internal static readonly string[] Paints = { "BlackIron", "GreenCamo", "RedWhiteMecha" };
    private string paint = "BlackIron";
    private Graphic vogBarrel;

    internal string PaintName => paint;
    internal string Path => "Things/Pawn/Mech/Captain/" + paint;

    public override void PostExposeData() => Scribe_Values.Look(ref paint, "captainPaint", "BlackIron");

    internal Graphic VogGraphic(ThingWithComps gun)
    {
        if (vogBarrel != null)
            return vogBarrel;
        string path = "Things/Item/Equipment/WeaponRanged/CaptainVOG40_" + paint;
        Vector2 size = gun?.def.graphicData?.drawSize ?? new Vector2(1.25f, 1.25f);
        vogBarrel = ContentFinder<Texture2D>.Get(path, false) != null
            ? GraphicDatabase.Get<Graphic_Single>(path, ShaderDatabase.Cutout, size, Color.white)
            : gun?.Graphic;
        return vogBarrel;
    }

    public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
    {
        List<ThingDef> usable = CaptainWeaponFilter.AllUsableWeapons();
        if (usable.Count == 0)
            yield break;

        var links = new List<Dialog_InfoCard.Hyperlink>(usable.Count);
        for (int i = 0; i < usable.Count; i++)
            links.Add(new Dialog_InfoCard.Hyperlink(usable[i]));

        yield return new StatDrawEntry(
            StatCategoryDefOf.PawnCombat,
            "ICCT_CaptainUsableWeapons".Translate(),
            "ICCT_CaptainUsableWeaponsValue".Translate(usable.Count),
            "ICCT_CaptainUsableWeaponsDesc".Translate(),
            4180,
            hyperlinks: links);
    }

    public override IEnumerable<Gizmo> CompGetGizmosExtra()
    {
        if (parent.Faction != Faction.OfPlayer)
            yield break;

        var pawn = (Pawn)parent;
        yield return TacticalCommands.Button("Paint", "Overwatch", () =>
        {
            var menu = new List<FloatMenuOption>();
            foreach (string choice in Paints)
            {
                string selected = choice;
                menu.Add(new FloatMenuOption(("ICCT_" + selected).Translate(), () =>
                {
                    paint = selected;
                    vogBarrel = null;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                }));
            }
            Find.WindowStack.Add(new FloatMenu(menu));
        });
    }
}

public sealed class CaptainHull : PawnRenderNode_AnimalPart_Body
{
    public CaptainHull(Pawn pawn, PawnRenderNodeProperties props, PawnRenderTree tree) : base(pawn, props, tree) { }

    public override Graphic GraphicFor(Pawn pawn) => GraphicDatabase.Get<Graphic_Multi>(
        pawn.GetComp<CompCaptainLivery>().Path,
        ShaderDatabase.Cutout,
        pawn.ageTracker.CurKindLifeStage.bodyGraphicData.drawSize,
        Color.white);
}

public sealed class CaptainHullWorker : PawnRenderNodeWorker_AnimalBody
{
    private const float FrontLayerY = 0.025f;
    private const float BackLayerY = -0.02f;

    // Hull art is 512 px at 1.85 cells (0.0036133 cells/px).
    internal static Vector3 LeftSocket(Rot4 facing) => facing.AsInt switch
    {
        0 => new Vector3(-0.397f, BackLayerY, 0.043f),  // North
        1 => new Vector3(0.130f, BackLayerY, 0.159f),   // East
        2 => new Vector3(0.397f, FrontLayerY, 0.108f),  // South
        _ => new Vector3(0.014f, FrontLayerY, 0.087f)   // West
    };

    internal static Vector3 RightSocket(Rot4 facing) => facing.AsInt switch
    {
        0 => new Vector3(0.397f, BackLayerY, 0.029f),   // North
        1 => new Vector3(-0.029f, FrontLayerY, 0.072f), // East
        2 => new Vector3(-0.397f, FrontLayerY, 0.094f), // South
        _ => new Vector3(-0.145f, BackLayerY, 0.159f)   // West
    };

    private static float LeftIdleAngle(Rot4 facing) => facing.AsInt switch
    {
        0 => 346f,
        1 => 90f,
        2 => 156f,
        _ => 270f
    };

    private static float RightIdleAngle(Rot4 facing) => facing.AsInt switch
    {
        0 => 37f,
        1 => 90f,
        2 => 143f,
        _ => 270f
    };

    public override void PostDraw(PawnRenderNode node, PawnDrawParms parms, Mesh mesh, Matrix4x4 matrix)
    {
        base.PostDraw(node, parms, mesh, matrix);
        Pawn pawn = parms.pawn;
        if (pawn == null || pawn.Dead)
            return;

        Vector3 hullPos = matrix.Position();
        DrawLeftVog(pawn, parms, hullPos);
        DrawRightPrimary(pawn, parms, hullPos);
    }

    private static void DrawLeftVog(Pawn pawn, PawnDrawParms parms, Vector3 hullPos)
    {
        CompCaptainLivery livery = pawn.GetComp<CompCaptainLivery>();
        CompMultiWeapon multi = pawn.GetComp<CompMultiWeapon>();
        SecondaryWeaponSlotState slot = multi?.GetSlot(CaptainMech.VogSlotId);
        ThingWithComps vog = slot?.weapon;
        Graphic graphic = livery?.VogGraphic(vog);
        if (graphic == null)
            return;

        Vector3 socket = LeftSocket(parms.facing);
        Vector3 center = hullPos + socket;
        float angle = LeftIdleAngle(parms.facing);
        if (!parms.Portrait && slot != null && (slot.isBursting || slot.warmupTicksLeft > 0 || slot.currentTarget.IsValid))
        {
            if (slot.currentTarget.IsValid)
            {
                Vector3 target = slot.currentTarget.HasThing
                    ? slot.currentTarget.Thing.DrawPos
                    : slot.currentTarget.Cell.ToVector3Shifted();
                angle = (target - (pawn.DrawPos + new Vector3(socket.x, 0f, socket.z))).AngleFlat();
            }
            else if (slot.hasAimAngle)
            {
                angle = slot.currentAngle;
            }
        }

        Vector3 recoil = Vector3.zero;
        if (vog != null && slot?.ActiveVerb is Verb_LaunchProjectile vogVerb)
            EquipmentUtility.Recoil(vog.def, vogVerb, out recoil, out _, angle);

        Vector2 size = vog?.def.graphicData?.drawSize ?? new Vector2(1.25f, 1.25f);
        bool flip = angle > 180f && angle < 360f;
        Mesh drawMesh = flip ? MeshPool.plane10Flip : MeshPool.plane10;
        float rotDeg = flip ? angle - 270f : angle - 90f;
        var transform = Matrix4x4.TRS(center + recoil, Quaternion.AngleAxis(rotDeg, Vector3.up), new Vector3(size.x, 1f, size.y));
        Material mat = vog != null ? graphic.MatSingleFor(vog) : graphic.MatSingle;
        GenDraw.DrawMeshNowOrLater(drawMesh, transform, mat, parms.DrawNow);
    }

    private static void DrawRightPrimary(Pawn pawn, PawnDrawParms parms, Vector3 hullPos)
    {
        ThingWithComps gun = pawn.equipment?.Primary;
        if (gun == null)
            return;

        Vector3 socket = RightSocket(parms.facing);
        Vector3 drawPos = hullPos + socket;
        float angle = RightIdleAngle(parms.facing);
        if (!parms.Portrait && pawn.stances?.curStance is Stance_Busy busy && busy.focusTarg.IsValid)
        {
            Vector3 target = busy.focusTarg.HasThing
                ? busy.focusTarg.Thing.DrawPos
                : busy.focusTarg.Cell.ToVector3Shifted();
            angle = (target - (pawn.DrawPos + new Vector3(socket.x, 0f, socket.z))).AngleFlat();
        }

        PawnRenderUtility.DrawEquipmentAiming(gun, drawPos, angle);
    }
}

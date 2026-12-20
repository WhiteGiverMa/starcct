using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.Sound;

namespace AyameICCT
{
    public enum RedGunAmmo
    {
        HEAT = 0,
        HE = 1
    }

    public enum RedGunPaint
    {
        BlackIron = 0,
        GreenCamo = 1,
        ParadeCamo = 2
    }

    public sealed class CompProperties_RedGun : CompProperties
    {
        public CompProperties_RedGun()
        {
            compClass = typeof(CompRedGun);
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
        {
            foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            {
                yield return entry;
            }
            if (req.HasThing)
            {
                yield break;
            }
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_HeavyEquipment".Translate(),
                "AyameICCT_RedCannon_EquipmentDesc".Translate(), 4210);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_AmmoSwitch".Translate(),
                "AyameICCT_RedCannon_AmmoSwitchDesc".Translate("AyameICCT_RedCannon_HEATAmmo".Translate()), 4195);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_InformationFireControl".Translate(),
                "AyameICCT_RedCannon_NetworkDesc".Translate(), 4170);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_HighPressure".Translate(),
                "AyameICCT_RedCannon_HighPressureDesc".Translate(0f.ToStringPercent()), 4165);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_CosmeticSwitch".Translate(),
                "AyameICCT_RedCannon_CosmeticSwitchDesc".Translate(
                    "AyameICCT_RedCannon_BlackIron".Translate(),
                    "AyameICCT_RedCannon_RedStarEmblem".Translate()), 4140);
            yield return new StatDrawEntry(StatCategoryDefOf.Weapon,
                "AyameICCT_RedCannon_SupportedBodySize".Translate(), "2.75",
                "AyameICCT_RedCannon_EquipmentDesc".Translate(), 1183);
        }
    }

    public sealed class CompRedGun : ThingComp
    {
        public const float HighPressureThreshold = 0.80f;
        public const float MinimumMisfireChance = 0.02f;
        public const float MaximumMisfireChance = 0.50f;
        public const string HEATProjectileDefName = "AyameICCT_RedCannon_HEAT";
        public const string HEProjectileDefName = "AyameICCT_RedCannon_HE";

        private RedGunAmmo ammo;
        private RedGunPaint paint;
        private RedGunEmblemMode emblem;
        private IEnumerable<Gizmo> cachedGroundGizmos;
        private RedGunPaint cachedGizmoPaint;
        private RedGunEmblemMode cachedGizmoEmblem;
        private string cachedGizmoIconDef;
        private Color32 cachedGizmoColor;
        private IEnumerable<Gizmo> cachedEquippedGizmos;
        private RedGunAmmo cachedEquippedAmmo;
        private Pawn cachedEquippedHolder;
        private bool cachedEquippedDiabolus;

        public RedGunAmmo Ammo => ammo;
        public RedGunPaint Paint => paint;
        public RedGunEmblemMode Emblem => emblem;

        public Graphic CurrentGraphic
        {
            get
            {
                if (emblem == RedGunEmblemMode.PlayerIdeo && HasPlayerIdeo)
                {
                    Graphic composed = RedGunEmblemRenderer.GetGraphic(paint, Faction.OfPlayer.ideos.PrimaryIdeo);
                    if (composed != null)
                    {
                        return composed;
                    }
                }
                else if (emblem == RedGunEmblemMode.RedStar)
                {
                    Graphic redStar = RedGunEmblemRenderer.GetRedStarGraphic(paint);
                    if (redStar != null)
                    {
                        return redStar;
                    }
                }
                return parent is Thing_RedGun redGun ? redGun.BaseGraphic : parent.DefaultGraphic;
            }
        }

        public string AmmoLabel => (ammo == RedGunAmmo.HE
            ? "AyameICCT_RedCannon_HEAmmo"
            : "AyameICCT_RedCannon_HEATAmmo").Translate();

        public string NextAmmoLabel => (ammo == RedGunAmmo.HE
            ? "AyameICCT_RedCannon_HEATAmmo"
            : "AyameICCT_RedCannon_HEAmmo").Translate();

        public string PaintLabel => (paint == RedGunPaint.GreenCamo
            ? "AyameICCT_RedCannon_GreenCamo"
            : paint == RedGunPaint.ParadeCamo
                ? "AyameICCT_RedCannon_ParadeCamo"
                : "AyameICCT_RedCannon_BlackIron").Translate();

        public string NextPaintLabel => (paint == RedGunPaint.BlackIron
            ? "AyameICCT_RedCannon_GreenCamo"
            : paint == RedGunPaint.GreenCamo
                ? "AyameICCT_RedCannon_ParadeCamo"
                : "AyameICCT_RedCannon_BlackIron").Translate();

        private static bool HasPlayerIdeo => ModsConfig.IdeologyActive
            && Faction.OfPlayer?.ideos?.PrimaryIdeo != null;

        public string EmblemLabel => GetEmblemLabel(emblem);

        public string NextEmblemLabel => GetEmblemLabel(GetNextEmblemMode(HasPlayerIdeo));

        private static string GetEmblemLabel(RedGunEmblemMode mode)
        {
            return (mode == RedGunEmblemMode.RedStar
                ? "AyameICCT_RedCannon_RedStarEmblem"
                : mode == RedGunEmblemMode.PlayerIdeo
                    ? "AyameICCT_RedCannon_CultureEmblem"
                    : "AyameICCT_RedCannon_NoEmblem").Translate();
        }

        private RedGunEmblemMode GetNextEmblemMode(bool hasPlayerIdeo)
        {
            if (emblem == RedGunEmblemMode.None)
            {
                return RedGunEmblemMode.RedStar;
            }
            if (emblem == RedGunEmblemMode.RedStar && hasPlayerIdeo)
            {
                return RedGunEmblemMode.PlayerIdeo;
            }
            return RedGunEmblemMode.None;
        }

        public string AmmoIconPath => ammo == RedGunAmmo.HE
            ? "UI/Icons/RedGun_Ammo_HE"
            : "UI/Icons/RedGun_Ammo_HEAT";

        public string EmblemIconPath => emblem == RedGunEmblemMode.RedStar
            ? "UI/Icons/RedGun_Emblem_RedStar"
            : "UI/Icons/RedGun_Emblem_None";

        public string PaintIconPath => paint == RedGunPaint.GreenCamo
            ? "UI/Icons/RedGun_Style_GreenCamo"
            : paint == RedGunPaint.ParadeCamo
                ? "UI/Icons/RedGun_Style_ParadeCamo"
                : "UI/Icons/RedGun_Style_BlackIron";

        public ThingDef ProjectileDef => DefDatabase<ThingDef>.GetNamed(ammo == RedGunAmmo.HE
            ? HEProjectileDefName
            : HEATProjectileDefName);

        public float DurabilityRatio => parent == null || parent.MaxHitPoints <= 0
            ? 1f
            : parent.HitPoints / (float)parent.MaxHitPoints;

        public float MisfireChance => GetMisfireChance(DurabilityRatio);

        public static float GetMisfireChance(float durabilityRatio)
        {
            if (durabilityRatio > HighPressureThreshold)
            {
                return 0f;
            }
            float severity = Mathf.Clamp01((HighPressureThreshold - Mathf.Max(0f, durabilityRatio))
                / HighPressureThreshold);
            return Mathf.Lerp(MinimumMisfireChance, MaximumMisfireChance, severity * severity);
        }

        public override void PostSpawnSetup(bool respawningAfterLoad)
        {
            ApplyPaint();
        }

        public override void PostExposeData()
        {
            Scribe_Values.Look(ref ammo, "AyameICCT_redGunAmmo", RedGunAmmo.HEAT);
            Scribe_Values.Look(ref paint, "AyameICCT_redGunPaint", RedGunPaint.BlackIron);
            Scribe_Values.Look(ref emblem, "AyameICCT_redGunEmblem", RedGunEmblemMode.None);
            if (Scribe.mode == LoadSaveMode.PostLoadInit)
            {
                ApplyPaint();
                RefreshGraphic();
            }
        }

        public void ToggleAmmo(Pawn pawn)
        {
            ammo = ammo == RedGunAmmo.HEAT ? RedGunAmmo.HE : RedGunAmmo.HEAT;
            CancelWarmup(pawn);
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        public void CyclePaint(Pawn pawn)
        {
            paint = paint == RedGunPaint.BlackIron
                ? RedGunPaint.GreenCamo
                : paint == RedGunPaint.GreenCamo
                    ? RedGunPaint.ParadeCamo
                    : RedGunPaint.BlackIron;
            ApplyPaint();
            InvalidateGroundGizmos();
            CancelWarmup(pawn);
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        public void ToggleEmblem()
        {
            emblem = GetNextEmblemMode(HasPlayerIdeo);
            InvalidateGroundGizmos();
            RefreshGraphic();
            SoundDefOf.Click.PlayOneShotOnCamera();
        }

        public void ApplyPaint()
        {
            if (parent == null)
            {
                return;
            }
            string styleName = paint == RedGunPaint.GreenCamo
                ? "AyameICCT_RedCannon_GreenCamo"
                : paint == RedGunPaint.ParadeCamo
                    ? "AyameICCT_RedCannon_ParadeCamo"
                    : "AyameICCT_RedCannon_BlackIron";
            ThingStyleDef style = DefDatabase<ThingStyleDef>.GetNamedSilentFail(styleName);
            if (style != null)
            {
                parent.StyleDef = style;
            }
            RefreshGraphic();
        }

        private void RefreshGraphic()
        {
            parent?.Notify_ColorChanged();
        }

        private void InvalidateGroundGizmos()
        {
            cachedGroundGizmos = null;
        }

        internal IEnumerable<Gizmo> GetEquippedGizmos(Pawn pawn)
        {
            bool isDiabolus = DiabolusRedGunIntegration.IsPlayerDiabolus(pawn);
            if (cachedEquippedGizmos != null && ReferenceEquals(cachedEquippedHolder, pawn)
                && cachedEquippedAmmo == ammo && cachedEquippedDiabolus == isDiabolus)
            {
                return cachedEquippedGizmos;
            }

            var gizmos = new List<Gizmo>(isDiabolus ? 2 : 1);
            gizmos.Add(new Command_Action
            {
                defaultLabel = AmmoLabel,
                defaultDesc = "AyameICCT_RedCannon_AmmoGizmoDesc".Translate(AmmoLabel, NextAmmoLabel),
                icon = ContentFinder<Texture2D>.Get(AmmoIconPath, false) ?? BaseContent.BadTex,
                groupKey = RedGunIntegration.AmmoGizmoGroupBase + (int)ammo,
                action = () => ToggleAmmo(pawn)
            });
            if (isDiabolus)
            {
                gizmos.Add(new Command_Action
                {
                    defaultLabel = "AyameICCT_RedCannon_DropForDiabolus".Translate(),
                    defaultDesc = "AyameICCT_RedCannon_DropForDiabolusDesc".Translate(),
                    icon = TexButton.Drop,
                    groupKey = RedGunIntegration.DiabolusDropGizmoGroup,
                    action = () => pawn.jobs.TryTakeOrderedJob(
                        JobMaker.MakeJob(JobDefOf.DropEquipment, parent), JobTag.Misc)
                });
            }
            cachedEquippedGizmos = gizmos;
            cachedEquippedAmmo = ammo;
            cachedEquippedHolder = pawn;
            cachedEquippedDiabolus = isDiabolus;
            return cachedEquippedGizmos;
        }

        public override IEnumerable<Gizmo> CompGetGizmosExtra()
        {
            if (parent == null || !parent.Spawned
                || (parent.ParentHolder != null && parent.ParentHolder is not Map)
                || (parent.Faction != null && parent.Faction != Faction.OfPlayer))
            {
                return Array.Empty<Gizmo>();
            }

            Ideo ideo = ModsConfig.IdeologyActive ? Faction.OfPlayer?.ideos?.PrimaryIdeo : null;
            string iconDef = ideo?.iconDef?.defName;
            Color32 color = ideo != null ? (Color32)ideo.Color : default;
            if (cachedGroundGizmos == null || cachedGizmoPaint != paint
                || cachedGizmoEmblem != emblem || cachedGizmoIconDef != iconDef
                || !cachedGizmoColor.Equals(color))
            {
                cachedGizmoPaint = paint;
                cachedGizmoEmblem = emblem;
                cachedGizmoIconDef = iconDef;
                cachedGizmoColor = color;
                cachedGroundGizmos = BuildGroundGizmos(ideo);
            }
            return cachedGroundGizmos;
        }

        private IEnumerable<Gizmo> BuildGroundGizmos(Ideo ideo)
        {
            var gizmos = new List<Gizmo>(2);
            gizmos.Add(new Command_Action
            {
                defaultLabel = PaintLabel,
                defaultDesc = "AyameICCT_RedCannon_PaintGizmoDesc".Translate(PaintLabel, NextPaintLabel),
                icon = ContentFinder<Texture2D>.Get(PaintIconPath, false) ?? BaseContent.BadTex,
                groupKey = 814360 + (int)paint,
                action = () => CyclePaint(null)
            });
            bool useCultureIcon = emblem == RedGunEmblemMode.PlayerIdeo && ideo != null;
            string nextEmblemLabel = GetEmblemLabel(GetNextEmblemMode(ideo != null));
            gizmos.Add(new Command_Action
            {
                defaultLabel = EmblemLabel,
                defaultDesc = "AyameICCT_RedCannon_EmblemGizmoDesc".Translate(EmblemLabel, nextEmblemLabel),
                icon = useCultureIcon
                    ? ideo.Icon
                    : ContentFinder<Texture2D>.Get(EmblemIconPath, false) ?? BaseContent.BadTex,
                defaultIconColor = useCultureIcon ? ideo.Color : Color.white,
                groupKey = 814370 + (int)emblem,
                action = ToggleEmblem
            });
            return gizmos;
        }

        private static void CancelWarmup(Pawn pawn)
        {
            if (pawn?.stances?.curStance is Stance_Warmup warmup
                && warmup.verb?.EquipmentSource?.GetComp<CompRedGun>() != null)
            {
                pawn.stances.CancelBusyStanceSoft();
            }
        }

        public bool TryMisfire(Pawn pawn, float roll)
        {
            if (pawn == null || parent == null)
            {
                return false;
            }
            float chance = MisfireChance;
            if (chance <= 0f || roll >= chance)
            {
                return false;
            }

            Map map = pawn.Map;
            if (map != null && pawn.Spawned)
            {
                ThingDef projectile = DefDatabase<ThingDef>.GetNamedSilentFail(HEATProjectileDefName);
                GenExplosion.DoExplosion(
                    pawn.Position, map, 1.5f, DamageDefOf.Bomb, pawn,
                    damAmount: 35, armorPenetration: 0.25f,
                    explosionSound: DefDatabase<SoundDef>.GetNamedSilentFail("Explosion_Bomb")
                        ?? DamageDefOf.Bomb.soundExplosion,
                    weapon: parent.def, projectile: projectile, intendedTarget: pawn,
                    chanceToStartFire: 0.20f, doVisualEffects: true,
                    screenShakeFactor: 0.40f);
            }
            if (!parent.Destroyed)
            {
                parent.HitPoints = Mathf.Max(0, parent.HitPoints - 25);
                if (parent.HitPoints <= 0)
                {
                    parent.Destroy();
                }
            }
            if (pawn.Faction == Faction.OfPlayer)
            {
                Messages.Message("AyameICCT_RedCannon_Misfire".Translate(parent.LabelShort,
                    pawn.LabelShort, chance.ToStringPercent()), pawn,
                    MessageTypeDefOf.ThreatBig, historical: false);
            }
            return true;
        }

        public override string CompInspectStringExtra()
        {
            string text = "AyameICCT_RedCannon_Inspect".Translate(AmmoLabel, PaintLabel, EmblemLabel);
            if (MisfireChance > 0f)
            {
                text += "\n" + "AyameICCT_RedCannon_MisfireRisk".Translate(MisfireChance.ToStringPercent());
            }
            return text;
        }

        public override IEnumerable<StatDrawEntry> SpecialDisplayStats()
        {
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_HeavyEquipment".Translate(),
                "AyameICCT_RedCannon_EquipmentDesc".Translate(), 4210);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_AmmoSwitch".Translate(),
                "AyameICCT_RedCannon_AmmoSwitchDesc".Translate(AmmoLabel), 4195);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_InformationFireControl".Translate(),
                "AyameICCT_RedCannon_NetworkDesc".Translate(), 4170);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_HighPressure".Translate(),
                "AyameICCT_RedCannon_HighPressureDesc".Translate(MisfireChance.ToStringPercent()), 4165);
            yield return SpecialMechanicsStats.CreateEntry(
                "AyameICCT_RedCannon_CosmeticSwitch".Translate(),
                "AyameICCT_RedCannon_CosmeticSwitchDesc".Translate(PaintLabel, EmblemLabel), 4140);
            yield return new StatDrawEntry(StatCategoryDefOf.Weapon,
                "AyameICCT_RedCannon_SupportedBodySize".Translate(), "2.75",
                "AyameICCT_RedCannon_EquipmentDesc".Translate(), 1183);
        }
    }

    public sealed class Verb_RedGunShoot : Verb_Shoot
    {
        public override ThingDef Projectile => EquipmentSource?.GetComp<CompRedGun>()?.ProjectileDef
            ?? base.Projectile;

        public override void DrawHighlight(LocalTargetInfo target)
        {
            CompRedGun comp = EquipmentSource?.GetComp<CompRedGun>();
            if (comp == null || comp.Ammo == RedGunAmmo.HE)
            {
                base.DrawHighlight(target);
                return;
            }

            verbProps.DrawRadiusRing(caster.Position, this);
            if (!target.IsValid)
            {
                return;
            }
            GenDraw.DrawTargetHighlight(target);
            if (!TryFindShootLineFromTo(caster.Position, target, out ShootLine line))
            {
                return;
            }
            List<IntVec3> coneCells = BuildPreviewConeCells(caster.Map, caster.Position, line.Dest);
            GenDraw.DrawFieldEdges(coneCells, verbProps.explosionRadiusRingColor);
        }

        public static List<IntVec3> BuildPreviewConeCells(Map map, IntVec3 casterPosition, IntVec3 impactPosition)
        {
            Vector3 direction = (impactPosition - casterPosition).ToVector3();
            return Projectile_RedGunHEAT.BuildConeCells(map, impactPosition, direction);
        }

        protected override bool TryCastShot()
        {
            CompRedGun comp = EquipmentSource?.GetComp<CompRedGun>();
            if (comp != null && comp.TryMisfire(CasterPawn, Rand.Value))
            {
                return false;
            }
            return base.TryCastShot();
        }
    }

    public sealed class Projectile_RedGunHEAT : Bullet
    {
        public const float ConeRadius = 5f;
        public const float ConeHalfAngle = 22.5f;
        public const float CellHalfExtent = 0.45f;
        public const int ConeDamage = 52;
        public const float ConeArmorPenetration = 0.65f;

        protected override void Impact(Thing hitThing, bool blockedByShield = false)
        {
            Map map = Map;
            IntVec3 impactPosition = Position;
            Vector3 direction = (destination - origin).Yto0();
            if (direction.sqrMagnitude < 0.0001f)
            {
                direction = Vector3.forward;
            }
            direction.Normalize();
            Thing launcher = this.launcher;
            Thing intended = intendedTarget.Thing;
            ThingDef weapon = equipmentDef;
            ThingDef projectile = def;

            base.Impact(hitThing, blockedByShield);
            if (!blockedByShield && map != null)
            {
                ApplyAftereffect(map, impactPosition, direction, launcher, weapon, projectile, intended, hitThing);
            }
        }

        public static void ApplyAftereffect(Map map, IntVec3 impactPosition, Vector3 direction,
            Thing launcher, ThingDef weapon, ThingDef projectile, Thing intendedTarget, Thing ignoredTarget)
        {
            if (map == null)
            {
                return;
            }
            Vector3 flatDirection = direction.Yto0();
            if (flatDirection.sqrMagnitude < 0.0001f)
            {
                flatDirection = Vector3.forward;
            }
            flatDirection.Normalize();
            IntVec3 center = impactPosition;
            var ignored = new List<Thing>(2);
            if (ignoredTarget != null)
            {
                ignored.Add(ignoredTarget);
            }
            List<IntVec3> coneCells = BuildConeCells(map, center, flatDirection);
            DamageDef coneDamage = DefDatabase<DamageDef>.GetNamedSilentFail("AyameICCT_RedCannonCone")
                ?? DamageDefOf.Bullet;
            GenExplosion.DoExplosion(
                center, map, ConeRadius, coneDamage, launcher,
                damAmount: ConeDamage, armorPenetration: ConeArmorPenetration,
                explosionSound: DefDatabase<SoundDef>.GetNamedSilentFail("Explosion_Bomb")
                    ?? DamageDefOf.Bomb.soundExplosion,
                weapon: weapon, projectile: projectile, intendedTarget: intendedTarget,
                ignoredThings: ignored, overrideCells: coneCells,
                doVisualEffects: true, screenShakeFactor: 0.30f);
        }

        public static List<IntVec3> BuildConeCells(Map map, IntVec3 center, Vector3 direction)
        {
            var cells = new List<IntVec3>(32);
            if (map == null || !center.InBounds(map))
            {
                return cells;
            }
            cells.Add(center);
            Vector3 forward = direction.Yto0();
            if (forward.sqrMagnitude < 0.0001f)
            {
                forward = Vector3.forward;
            }
            forward.Normalize();
            float halfAngleRad = ConeHalfAngle * Mathf.Deg2Rad;
            float minimumDot = Mathf.Cos(halfAngleRad);
            float sinHalf = Mathf.Sin(halfAngleRad);
            float maxRadiusSq = ConeRadius * ConeRadius + 0.0001f;
            int radius = Mathf.CeilToInt(ConeRadius);
            int minX = Mathf.Max(0, center.x - radius);
            int maxX = Mathf.Min(map.Size.x - 1, center.x + radius);
            int minZ = Mathf.Max(0, center.z - radius);
            int maxZ = Mathf.Min(map.Size.z - 1, center.z + radius);
            for (int x = minX; x <= maxX; x++)
            {
                for (int z = minZ; z <= maxZ; z++)
                {
                    IntVec3 cell = new IntVec3(x, center.y, z);
                    if (cell == center || !cell.InBounds(map))
                    {
                        continue;
                    }
                    float dx = x - center.x;
                    float dz = z - center.z;
                    float distSq = dx * dx + dz * dz;
                    if (distSq > maxRadiusSq || distSq <= 0.0001f)
                    {
                        continue;
                    }
                    if (!CellIntersectsCone(dx, dz, distSq, forward.x, forward.z, minimumDot, sinHalf))
                    {
                        continue;
                    }
                    if (!GenSight.LineOfSight(center, cell, map))
                    {
                        continue;
                    }
                    cells.Add(cell);
                }
            }
            return cells;
        }

        private static bool CellIntersectsCone(float dx, float dz, float distSq,
            float fx, float fz, float cosHalf, float sinHalf)
        {
            // Keep strictly forward of the impact plane so flanking/rear cells never bleed in.
            float centerForward = dx * fx + dz * fz;
            if (centerForward <= 0.0001f)
            {
                return false;
            }
            float dist = Mathf.Sqrt(distSq);
            if (centerForward / dist >= cosHalf - 0.0001f)
            {
                return true;
            }
            // Permissive grid rasterization: include the cell if the 45-degree wedge touches
            // any corner or edge of the cell's square footprint [dx-h, dx+h] x [dz-h, dz+h].
            const float h = CellHalfExtent;
            for (int sx = -1; sx <= 1; sx += 2)
            {
                float px = dx + sx * h;
                for (int sz = -1; sz <= 1; sz += 2)
                {
                    float pz = dz + sz * h;
                    float cornerDistSq = px * px + pz * pz;
                    if (cornerDistSq <= 0.0001f)
                    {
                        return true;
                    }
                    if ((px * fx + pz * fz) / Mathf.Sqrt(cornerDistSq) >= cosHalf - 0.0001f)
                    {
                        return true;
                    }
                }
            }
            float rayMax = ConeRadius + h * 1.5f;
            for (int sign = -1; sign <= 1; sign += 2)
            {
                float s = sign * sinHalf;
                float rx = fx * cosHalf - fz * s;
                float rz = fx * s + fz * cosHalf;
                if (RayIntersectsCellBox(rx, rz, dx - h, dx + h, dz - h, dz + h, rayMax))
                {
                    return true;
                }
            }
            return false;
        }

        private static bool RayIntersectsCellBox(float rx, float rz,
            float minX, float maxX, float minZ, float maxZ, float maxT)
        {
            float tMin = 0f;
            float tMax = maxT;
            if (Mathf.Abs(rx) < 1e-6f)
            {
                if (0f < minX || 0f > maxX)
                {
                    return false;
                }
            }
            else
            {
                float inv = 1f / rx;
                float t1 = minX * inv;
                float t2 = maxX * inv;
                if (t1 > t2)
                {
                    float tmp = t1;
                    t1 = t2;
                    t2 = tmp;
                }
                if (t1 > tMin) tMin = t1;
                if (t2 < tMax) tMax = t2;
            }
            if (Mathf.Abs(rz) < 1e-6f)
            {
                if (0f < minZ || 0f > maxZ)
                {
                    return false;
                }
            }
            else
            {
                float inv = 1f / rz;
                float t1 = minZ * inv;
                float t2 = maxZ * inv;
                if (t1 > t2)
                {
                    float tmp = t1;
                    t1 = t2;
                    t2 = tmp;
                }
                if (t1 > tMin) tMin = t1;
                if (t2 < tMax) tMax = t2;
            }
            return tMax >= tMin;
        }

        public static bool IsInCone(Vector3 center, Vector3 point, Vector3 direction)
        {
            Vector3 delta = (point - center).Yto0();
            float distance = delta.magnitude;
            if (distance > ConeRadius || distance <= 0.0001f)
            {
                return distance <= 0.0001f;
            }
            Vector3 forward = direction.Yto0();
            if (forward.sqrMagnitude < 0.0001f)
            {
                forward = Vector3.forward;
            }
            forward.Normalize();
            float dot = Vector3.Dot(delta / distance, forward);
            float angle = Mathf.Acos(Mathf.Clamp(dot, -1f, 1f)) * Mathf.Rad2Deg;
            return angle <= ConeHalfAngle + 0.0001f;
        }
    }

    public sealed class Projectile_RedGunHE : Projectile
    {
        public const float ExplosionRadius = 3f;
        public const int ExplosionDamage = 65;
        public const float ExplosionArmorPenetration = 0.65f;

        protected override void Impact(Thing hitThing, bool blockedByShield = false)
        {
            Map map = Map;
            IntVec3 impactPosition = Position;
            Thing launcher = this.launcher;
            Thing intended = intendedTarget.Thing;
            ThingDef weapon = equipmentDef;
            ThingDef projectile = def;
            if (!blockedByShield && map != null)
            {
                DamageDef damage = DefDatabase<DamageDef>.GetNamedSilentFail("AyameICCT_RedCannonHE")
                    ?? DamageDefOf.Bomb;
                GenExplosion.DoExplosion(
                    impactPosition, map, ExplosionRadius, damage, launcher,
                    damAmount: ExplosionDamage, armorPenetration: ExplosionArmorPenetration,
                    explosionSound: DefDatabase<SoundDef>.GetNamedSilentFail("Explosion_Bomb")
                        ?? DamageDefOf.Bomb.soundExplosion,
                    weapon: weapon, projectile: projectile, intendedTarget: intended,
                    doVisualEffects: true, screenShakeFactor: 0.60f);
            }
            base.Impact(hitThing, blockedByShield);
        }
    }

    public static class RedGunEquipmentRules
    {
        public const float RequiredManipulation = 1.50f;
        public const float RequiredMoving = 1.50f;
        public const float RequiredBodySize = 2.75f;

        public static bool CanEquip(Pawn pawn, ThingWithComps weapon)
        {
            return CanEquip(pawn, weapon, out _);
        }

        public static bool CanEquip(Pawn pawn, ThingWithComps weapon, out string reason)
        {
            return CanEquip(pawn, weapon?.def, out reason);
        }

        public static bool CanEquip(Pawn pawn, ThingDef weaponDef)
        {
            return CanEquip(pawn, weaponDef, out _);
        }

        public static bool CanEquip(Pawn pawn, ThingDef weaponDef, out string reason)
        {
            reason = null;
            if (pawn == null || pawn.Dead || weaponDef == null
                || weaponDef.defName != "AyameICCT_RedCannon105mm")
            {
                return true;
            }

            if (pawn.BodySize >= RequiredBodySize)
            {
                return true;
            }

            float mass = weaponDef.GetStatValueAbstract(StatDefOf.Mass);
            float capacity = MassUtility.Capacity(pawn);
            if (capacity >= mass)
            {
                return true;
            }

            float manipulation = pawn.health?.capacities != null
                ? pawn.health.capacities.GetLevel(PawnCapacityDefOf.Manipulation)
                : 0f;
            float moving = pawn.health?.capacities != null
                ? pawn.health.capacities.GetLevel(PawnCapacityDefOf.Moving)
                : 0f;
            if (manipulation >= RequiredManipulation && moving >= RequiredMoving)
            {
                return true;
            }

            reason = "AyameICCT_RedCannon_EquipFailure".Translate(
                manipulation.ToStringPercent(), moving.ToStringPercent(),
                capacity.ToString("0.#"), mass.ToString("0.#"), pawn.BodySize.ToString("0.##"));
            return false;
        }
    }

    internal static class RedGunIntegration
    {
        internal const int AmmoGizmoGroupBase = 814308;
        internal const int DiabolusDropGizmoGroup = 814340;

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(EquipmentUtility), nameof(EquipmentUtility.CanEquip),
                    new[] { typeof(Thing), typeof(Pawn), typeof(string).MakeByRefType(), typeof(bool) }),
                postfix: new HarmonyMethod(typeof(RedGunIntegration), nameof(AfterCanEquip)));
            harmony.Patch(AccessTools.Method(typeof(Pawn_EquipmentTracker), nameof(Pawn_EquipmentTracker.AddEquipment)),
                prefix: new HarmonyMethod(typeof(RedGunIntegration), nameof(BeforeAddEquipment)));
            harmony.Patch(AccessTools.Method(typeof(JobDriver_Equip), nameof(JobDriver_Equip.TryMakePreToilReservations)),
                prefix: new HarmonyMethod(typeof(RedGunIntegration), nameof(BeforeEquipReservations)));
            harmony.Patch(AccessTools.Method(typeof(PawnWeaponGenerator), "GetCommonality"),
                postfix: new HarmonyMethod(typeof(RedGunIntegration), nameof(AfterWeaponCommonality)));
            harmony.Patch(AccessTools.Method(typeof(FloatMenuOptionProvider), nameof(FloatMenuOptionProvider.SelectedPawnValid)),
                postfix: new HarmonyMethod(typeof(RedGunIntegration), nameof(AfterEquipProviderPawnValid)));
            harmony.Patch(AccessTools.Method(typeof(FloatMenuOptionProvider_Equip), "GetSingleOptionFor",
                    new[] { typeof(Thing), typeof(FloatMenuContext) }),
                prefix: new HarmonyMethod(typeof(RedGunIntegration), nameof(BeforeVanillaEquipOption)));
            InstallOptionalFffPatches(harmony);
            DiabolusRedGunIntegration.Install(harmony);
        }

        private static void InstallOptionalFffPatches(Harmony harmony)
        {
            Type checkUtility = AccessTools.TypeByName("Fortified.CheckUtility");
            if (checkUtility != null)
            {
                MethodInfo isUsable = AccessTools.Method(checkUtility, "IsMechUseable",
                    new[] { typeof(Thing), typeof(ThingDef) });
                if (isUsable != null)
                {
                    harmony.Patch(isUsable,
                        prefix: new HarmonyMethod(typeof(RedGunIntegration), nameof(BeforeFffIsMechUseable)));
                }
            }

            Type fffProvider = AccessTools.TypeByName("Fortified.FloatMenuOptionProvider_WeaponUsable");
            if (fffProvider != null)
            {
                MethodInfo options = AccessTools.Method(fffProvider, "GetOptionsFor",
                    new[] { typeof(Thing), typeof(FloatMenuContext) });
                if (options != null)
                {
                    harmony.Patch(options,
                        prefix: new HarmonyMethod(typeof(RedGunIntegration), nameof(BeforeFffProviderOptions)));
                }
            }
        }

        private static void AfterEquipProviderPawnValid(Pawn pawn, ref bool __result)
        {
            if (FloatMenuMakerMap.currentProvider is FloatMenuOptionProvider_Equip
                && DiabolusRedGunIntegration.IsPlayerDiabolus(pawn))
            {
                __result = true;
            }
        }

        [HarmonyPriority(Priority.Last)]
        private static void AfterCanEquip(Thing __0, Pawn __1, ref string __2, ref bool __result)
        {
            if (__0?.def?.defName != "AyameICCT_RedCannon105mm" || __1 == null)
            {
                return;
            }
            if (!RedGunEquipmentRules.CanEquip(__1, __0 as ThingWithComps, out string reason))
            {
                __result = false;
                __2 = reason;
            }
        }

        private static bool BeforeAddEquipment(ThingWithComps newEq, Pawn_EquipmentTracker __instance)
        {
            if (newEq?.def?.defName != "AyameICCT_RedCannon105mm" || __instance.pawn == null
                || RedGunEquipmentRules.CanEquip(__instance.pawn, newEq))
            {
                return true;
            }
            if (__instance.pawn.Map != null)
            {
                if (newEq.Spawned)
                {
                    newEq.DeSpawn();
                }
                GenPlace.TryPlaceThing(newEq, __instance.pawn.Position, __instance.pawn.Map,
                    ThingPlaceMode.Near, placedAction: null, extraValidator: null, rot: null);
            }
            return false;
        }

        private static bool BeforeEquipReservations(JobDriver_Equip __instance, ref bool __result)
        {
            Thing target = __instance.job.targetA.Thing;
            if (target?.def?.defName == "AyameICCT_RedCannon105mm"
                && !RedGunEquipmentRules.CanEquip(__instance.pawn, target as ThingWithComps))
            {
                __result = false;
                return false;
            }
            return true;
        }

        private static void AfterWeaponCommonality(Pawn pawn, ThingStuffPair pair, ref float __result)
        {
            if (pair.thing?.defName != "AyameICCT_RedCannon105mm")
            {
                return;
            }
            __result = pawn != null && pawn.RaceProps.IsMechanoid
                && RedGunEquipmentRules.CanEquip(pawn, pair.thing)
                ? Mathf.Max(1f, pair.Price)
                : 0f;
        }

        private static bool BeforeFffIsMechUseable(Thing mech, ThingDef weaponDef, ref bool __result)
        {
            if (weaponDef?.defName != "AyameICCT_RedCannon105mm")
            {
                return true;
            }
            __result = RedGunEquipmentRules.CanEquip(mech as Pawn, weaponDef);
            return false;
        }

        private static bool BeforeFffProviderOptions(ref IEnumerable<FloatMenuOption> __result,
            Thing clickedThing, FloatMenuContext context)
        {
            if (clickedThing?.def?.defName != "AyameICCT_RedCannon105mm"
                || context?.FirstSelectedPawn == null)
            {
                return true;
            }
            if (DiabolusRedGunIntegration.IsPlayerDiabolus(context.FirstSelectedPawn))
            {
                __result = Array.Empty<FloatMenuOption>();
                return false;
            }
            if (!IsFffWeaponUsable(context.FirstSelectedPawn))
            {
                return true;
            }
            __result = BuildFffRedGunOption(clickedThing, context);
            return false;
        }

        private static bool BeforeVanillaEquipOption(ref FloatMenuOption __result,
            Thing clickedThing, FloatMenuContext context)
        {
            Pawn pawn = context?.FirstSelectedPawn;
            if (pawn == null || clickedThing == null)
            {
                return true;
            }
            if (DiabolusRedGunIntegration.IsPlayerDiabolus(pawn))
            {
                if (clickedThing.def?.defName != "AyameICCT_RedCannon105mm")
                {
                    __result = null;
                    return false;
                }
                return true;
            }
            if (clickedThing.def?.defName == "AyameICCT_RedCannon105mm"
                && IsFffWeaponUsable(pawn))
            {
                __result = null;
                return false;
            }
            return true;
        }

        private static bool IsFffWeaponUsable(Pawn pawn)
        {
            return AccessTools.TypeByName("Fortified.IWeaponUsable") != null
                && AccessTools.TypeByName("Fortified.IWeaponUsable").IsInstanceOfType(pawn);
        }

        private static IEnumerable<FloatMenuOption> BuildFffRedGunOption(Thing weapon, FloatMenuContext context)
        {
            Pawn pawn = context.FirstSelectedPawn;
            if (!RedGunEquipmentRules.CanEquip(pawn, weapon as ThingWithComps, out string reason))
            {
                yield return new FloatMenuOption("CannotEquip".Translate(weapon.LabelShort) + ": " + reason,
                    null, MenuOptionPriority.Default, null, weapon);
                yield break;
            }
            yield return new FloatMenuOption("Equip".Translate(weapon.LabelShort), () =>
            {
                weapon.SetForbidden(false);
                pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(JobDefOf.Equip, weapon), JobTag.Misc);
            }, MenuOptionPriority.High, null, weapon);
        }

        internal static IEnumerable<Gizmo> AppendGizmos(Pawn_EquipmentTracker tracker)
        {
            Pawn pawn = tracker?.pawn;
            if (pawn == null || pawn.Faction != Faction.OfPlayer
                || tracker.Primary?.GetComp<CompRedGun>() is not CompRedGun comp)
            {
                return Array.Empty<Gizmo>();
            }
            return comp.GetEquippedGizmos(pawn);
        }
    }
}

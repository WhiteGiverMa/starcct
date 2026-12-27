using System;
using System.Collections.Generic;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    public sealed class CompProperties_LongRecoilBarrel : CompProperties
    {
        public float maxRecoilFraction = 0.10f;
        public int retractTicks = 2;
        public int returnTicks = 20;
        public float barrelLayerOffset = -0.002f;
        public string chassisSuffix = "_Chassis";
        public string barrelSuffix = "_Barrel";

        public CompProperties_LongRecoilBarrel()
        {
            compClass = typeof(CompLongRecoilBarrel);
        }
    }

    /// <summary>
    /// Stateless GM6 Lynx long-recoil barrel animation component.
    /// Zero per-frame ticking and zero extra save data: progress is derived directly
    /// from the weapon verb's LastShotTick during PawnRenderUtility.DrawEquipmentAiming.
    /// </summary>
    public sealed class CompLongRecoilBarrel : ThingComp
    {
        public CompProperties_LongRecoilBarrel Props => (CompProperties_LongRecoilBarrel)props;

        /// <summary>
        /// Evaluates normalized barrel retraction in [0, 1].
        /// Snaps backward rapidly over retractTicks (instant punch on tick 0), then glides
        /// forward into battery along a hydraulic damped ease-out curve over returnTicks.
        /// </summary>
        public static float EvaluateRecoilProgress(int ticksSinceShot, int retractTicks, int returnTicks)
        {
            if (ticksSinceShot < 0)
            {
                return 0f;
            }
            int safeRetract = Math.Max(1, retractTicks);
            int safeReturn = Math.Max(1, returnTicks);
            if (ticksSinceShot >= safeRetract + safeReturn)
            {
                return 0f;
            }
            if (ticksSinceShot <= safeRetract)
            {
                float t = ticksSinceShot / (float)safeRetract;
                return Mathf.Lerp(0.65f, 1.0f, t);
            }
            float u = (ticksSinceShot - safeRetract) / (float)safeReturn;
            return Mathf.Pow(1f - Mathf.Clamp01(u), 2.2f);
        }

        /// <summary>
        /// Computes the unit world-space vector pointing backward along the barrel axis
        /// (from muzzle toward receiver) for any 360-degree rotation and flip state.
        /// </summary>
        public static Vector3 GetWorldBackwardAxis(Quaternion rotation, bool flipped)
        {
            return rotation * (flipped ? Vector3.right : Vector3.left);
        }
    }

    internal static class LongRecoilBarrelIntegration
    {
        private static readonly Dictionary<LayerGraphicKey, Graphic> LayerCache =
            new Dictionary<LayerGraphicKey, Graphic>();

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(
                AccessTools.Method(typeof(PawnRenderUtility), nameof(PawnRenderUtility.DrawEquipmentAiming),
                    new[] { typeof(Thing), typeof(Vector3), typeof(float) }),
                prefix: new HarmonyMethod(typeof(LongRecoilBarrelIntegration), nameof(BeforeDrawEquipmentAiming)));
        }

        internal static void ResetCache()
        {
            LayerCache.Clear();
        }

        private static bool BeforeDrawEquipmentAiming(Thing eq, Vector3 drawLoc, float aimAngle)
        {
            if (eq is not ThingWithComps twc)
            {
                return true;
            }
            CompLongRecoilBarrel recoilComp = twc.GetComp<CompLongRecoilBarrel>();
            if (recoilComp == null)
            {
                return true;
            }

            CompProperties_LongRecoilBarrel props = recoilComp.Props;
            string baseTexPath = eq.StyleDef?.graphicData?.texPath ?? eq.def?.graphicData?.texPath;
            if (string.IsNullOrEmpty(baseTexPath))
            {
                return true;
            }

            Vector2 drawSize = eq.Graphic != null ? eq.Graphic.drawSize : Vector2.one;
            Graphic chassisGraphic = GetLayerGraphic(baseTexPath + props.chassisSuffix, drawSize);
            Graphic barrelGraphic = GetLayerGraphic(baseTexPath + props.barrelSuffix, drawSize);
            if (chassisGraphic == null || barrelGraphic == null)
            {
                return true;
            }

            float num = aimAngle - 90f;
            Mesh mesh;
            bool flipped;
            if (aimAngle > 20f && aimAngle < 160f)
            {
                mesh = MeshPool.plane10;
                flipped = false;
                num += eq.def.equippedAngleOffset;
            }
            else if (aimAngle > 200f && aimAngle < 340f)
            {
                mesh = MeshPool.plane10Flip;
                flipped = true;
                num -= 180f;
                num -= eq.def.equippedAngleOffset;
            }
            else
            {
                mesh = MeshPool.plane10;
                flipped = false;
                num += eq.def.equippedAngleOffset;
            }
            num %= 360f;

            float recoilProgress = 0f;
            CompEquippable compEquippable = twc.GetComp<CompEquippable>();
            if (compEquippable != null)
            {
                Verb_LaunchProjectile recoilVerb = EquipmentUtility.GetRecoilVerb(compEquippable.AllVerbs);
                EquipmentUtility.Recoil(eq.def, recoilVerb, out Vector3 drawOffset, out float angleOffset, aimAngle);
                drawLoc += drawOffset;
                num += angleOffset;

                if (recoilVerb != null && recoilVerb.LastShotTick > 0 && Find.TickManager != null)
                {
                    int ticksSinceShot = Find.TickManager.TicksGame - recoilVerb.LastShotTick;
                    recoilProgress = CompLongRecoilBarrel.EvaluateRecoilProgress(
                        ticksSinceShot, props.retractTicks, props.returnTicks);
                }
            }

            Quaternion rotation = Quaternion.AngleAxis(num, Vector3.up);
            Vector3 scale = new Vector3(drawSize.x, 0f, drawSize.y);

            Vector3 worldBackward = CompLongRecoilBarrel.GetWorldBackwardAxis(rotation, flipped);
            float travelWorld = recoilProgress * props.maxRecoilFraction * drawSize.x;
            Vector3 barrelLoc = drawLoc + worldBackward * travelWorld + new Vector3(0f, props.barrelLayerOffset, 0f);

            Material barrelMat = barrelGraphic.MatSingleFor(eq);
            Material chassisMat = chassisGraphic.MatSingleFor(eq);
            if (barrelMat == null || chassisMat == null)
            {
                return true;
            }

            Graphics.DrawMesh(mesh, Matrix4x4.TRS(barrelLoc, rotation, scale), barrelMat, 0);
            Graphics.DrawMesh(mesh, Matrix4x4.TRS(drawLoc, rotation, scale), chassisMat, 0);
            return false;
        }

        private static Graphic GetLayerGraphic(string texPath, Vector2 drawSize)
        {
            LayerGraphicKey key = new LayerGraphicKey(texPath, drawSize.x, drawSize.y);
            if (LayerCache.TryGetValue(key, out Graphic cached))
            {
                return cached;
            }
            if (ContentFinder<Texture2D>.Get(texPath, reportFailure: false) == null)
            {
                return null;
            }
            Graphic graphic = GraphicDatabase.Get<Graphic_Single>(texPath, ShaderDatabase.Cutout, drawSize, Color.white);
            if (graphic != null)
            {
                LayerCache[key] = graphic;
            }
            return graphic;
        }

        private readonly struct LayerGraphicKey : IEquatable<LayerGraphicKey>
        {
            private readonly string texPath;
            private readonly float width;
            private readonly float height;

            internal LayerGraphicKey(string texPath, float width, float height)
            {
                this.texPath = texPath;
                this.width = width;
                this.height = height;
            }

            public bool Equals(LayerGraphicKey other)
            {
                return string.Equals(texPath, other.texPath, StringComparison.Ordinal)
                    && width.Equals(other.width)
                    && height.Equals(other.height);
            }

            public override bool Equals(object obj)
            {
                return obj is LayerGraphicKey other && Equals(other);
            }

            public override int GetHashCode()
            {
                unchecked
                {
                    int hash = texPath != null ? StringComparer.Ordinal.GetHashCode(texPath) : 0;
                    hash = (hash * 397) ^ width.GetHashCode();
                    hash = (hash * 397) ^ height.GetHashCode();
                    return hash;
                }
            }
        }
    }
}

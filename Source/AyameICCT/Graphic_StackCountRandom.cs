using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    public sealed class Graphic_StackCountRandom : Graphic_StackCount
    {
        private Graphic[][] tierVariants;

        public override void Init(GraphicRequest req)
        {
            base.Init(req);
            var byPath = new Dictionary<string, Graphic>(StringComparer.OrdinalIgnoreCase);
            foreach (Graphic graphic in subGraphics)
            {
                if (graphic?.path != null)
                {
                    byPath[graphic.path] = graphic;
                }
            }

            // Keep four representatives for MatSingle and the non-virtual SubGraphicForStackCount.
            tierVariants = new Graphic[4][];
            subGraphics = new Graphic[tierVariants.Length];
            string prefix = path + "/" + Path.GetFileName(path) + "_";
            for (int tier = 0; tier < tierVariants.Length; tier++)
            {
                string stem = prefix + (char)('a' + tier);
                byPath.TryGetValue(stem + "_astra", out Graphic astra);
                byPath.TryGetValue(stem + "_neon", out Graphic neon);
                if (astra == null && neon == null)
                {
                    Log.Error($"[AyameICCT] Missing both stack variants for {stem}");
                }
                // A missing texture can only fall back to its own tier.
                subGraphics[tier] = astra ?? neon ?? BaseContent.BadGraphic;
                tierVariants[tier] = new[] { subGraphics[tier], neon ?? subGraphics[tier] };
            }
        }

        public override Graphic SubGraphicFor(Thing thing)
        {
            if (thing?.def == null)
            {
                return subGraphics[0];
            }

            // RimWorld 1.7 Graphic_StackCount with four tiers (length - 3 == 1).
            int count = thing.stackCount;
            int limit = thing.def.stackLimit;
            int tier = count == 1 ? 0 : count == limit ? 3
                : Mathf.Min(1 + Mathf.RoundToInt((float)count / limit + 1E-05f), 2);
            // Take the high bit of a multiplicative hash, independent of stack size.
            uint variant = unchecked((uint)thing.thingIDNumber * 2654435769u) >> 31;
            return tierVariants[tier][variant];
        }

        public override void TryInsertIntoAtlas(TextureAtlasGroup groupKey)
        {
            base.TryInsertIntoAtlas(groupKey);
            foreach (Graphic[] pair in tierVariants)
            {
                if (pair[1] != pair[0])
                {
                    pair[1].TryInsertIntoAtlas(groupKey);
                }
            }
        }

        public override Graphic GetColoredVersion(Shader newShader, Color newColor, Color newColorTwo)
        {
            return GraphicDatabase.Get(typeof(Graphic_StackCountRandom), path, newShader, drawSize,
                newColor, newColorTwo, data, data?.shaderParameters, maskPath);
        }
    }
}

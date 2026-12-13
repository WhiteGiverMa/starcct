using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    public enum RedGunEmblemMode
    {
        None = 0,
        RedStar = 1,
        PlayerIdeo = 2
    }

    public sealed class Thing_RedGun : ThingWithComps
    {
        // Non-virtual escape hatch for CompRedGun's fallback. Calling parent.Graphic
        // from CurrentGraphic would re-enter this override and overflow the stack.
        internal Graphic BaseGraphic => base.Graphic;

        public override Graphic Graphic => GetComp<CompRedGun>()?.CurrentGraphic ?? BaseGraphic;
    }

    /// <summary>
    /// On-demand, cached texture composition for the optional Ideology emblem.
    /// Waylith's UnityEngine.Texture2D wrapper exposes GetPixels32/SetPixels32 and
    /// can rehydrate CPU data from its source cache; disk PNG loading is used as
    /// a deterministic fallback for the mod's own base plates.
    /// </summary>
    public static class RedGunEmblemRenderer
    {
        public const float DrawSize = 3.5f;
        private const int TextureSize = 1024;
        private const int EmblemSize = 52;
        private const int EmblemCenterX = 304;
        private const int EmblemCenterYImage = 506;
        // Texture2D.GetPixels32 is bottom-left based; the source PNG anchor is top-left based.
        private const int EmblemCenterY = TextureSize - 1 - EmblemCenterYImage;

        private static readonly Dictionary<EmblemKey, Graphic> Cache = new Dictionary<EmblemKey, Graphic>();
        private static readonly Dictionary<EmblemKey, Texture2D> TextureCache = new Dictionary<EmblemKey, Texture2D>();
        private static readonly Dictionary<RedGunPaint, Graphic> RedStarCache = new Dictionary<RedGunPaint, Graphic>();

        public static int CachedGraphicCount => Cache.Count;
        public static int CachedTextureCount => TextureCache.Count;
        public static int CachedRedStarGraphicCount => RedStarCache.Count;

        public static string GetRedStarTexPath(RedGunPaint paint)
        {
            return paint == RedGunPaint.GreenCamo
                ? "Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_GreenCamo"
                : paint == RedGunPaint.ParadeCamo
                    ? "Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo"
                    : "Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_BlackIron";
        }

        public static Graphic GetRedStarGraphic(RedGunPaint paint)
        {
            if (RedStarCache.TryGetValue(paint, out Graphic cached))
            {
                return cached;
            }
            Graphic graphic = GraphicDatabase.Get<Graphic_Single>(GetRedStarTexPath(paint),
                ShaderDatabase.Cutout, new Vector2(DrawSize, DrawSize), Color.white);
            if (graphic != null)
            {
                RedStarCache[paint] = graphic;
            }
            return graphic;
        }

        public static Texture2D GetComposedTexture(RedGunPaint paint, Ideo ideo)
        {
            if (ideo?.iconDef == null)
            {
                return null;
            }
            Color32 tint = MatteTint(ideo.Color);
            EmblemKey key = new EmblemKey(paint, ideo.iconDef.defName, tint);
            if (TextureCache.TryGetValue(key, out Texture2D cachedTexture))
            {
                return cachedTexture;
            }
            if (!TryCompose(paint, ideo, tint, out Texture2D texture))
            {
                return null;
            }
            TextureCache[key] = texture;
            return texture;
        }

        public static Graphic GetGraphic(RedGunPaint paint, Ideo ideo)
        {
            if (ideo?.iconDef == null)
            {
                return null;
            }
            Color32 tint = MatteTint(ideo.Color);
            EmblemKey key = new EmblemKey(paint, ideo.iconDef.defName, tint);
            if (Cache.TryGetValue(key, out Graphic cached))
            {
                return cached;
            }
            Texture2D texture = GetComposedTexture(paint, ideo);
            if (texture == null)
            {
                return null;
            }
            Graphic graphic = GraphicDatabase.Get<Graphic_Single>(texture, ShaderDatabase.Cutout,
                new Vector2(DrawSize, DrawSize), Color.white, 0);
            Cache[key] = graphic;
            return graphic;
        }

        private static bool TryCompose(RedGunPaint paint, Ideo ideo, Color32 tint, out Texture2D texture)
        {
            texture = null;
            if (!TryReadBasePixels(paint, out Color32[] pixels)
                || !TryReadIconPixels(ideo, out Color32[] iconPixels, out int iconWidth, out int iconHeight))
            {
                return false;
            }

            int left = EmblemCenterX - EmblemSize / 2;
            int bottom = EmblemCenterY - EmblemSize / 2;
            for (int y = 0; y < EmblemSize; y++)
            {
                int targetY = bottom + y;
                for (int x = 0; x < EmblemSize; x++)
                {
                    int targetX = left + x;
                    int baseIndex = targetY * TextureSize + targetX;
                    Color32 basePixel = pixels[baseIndex];
                    if (basePixel.a == 0)
                    {
                        continue;
                    }
                    Color32 logo = SampleBilinear(iconPixels, iconWidth, iconHeight,
                        (x + 0.5f) * iconWidth / EmblemSize - 0.5f,
                        (y + 0.5f) * iconHeight / EmblemSize - 0.5f);
                    float alpha = logo.a / 255f * 0.90f;
                    if (alpha <= 0f)
                    {
                        continue;
                    }
                    pixels[baseIndex] = new Color32(
                        (byte)Math.Max(0, Math.Min(255, (int)Mathf.Round(basePixel.r * (1f - alpha) + tint.r * alpha))),
                        (byte)Math.Max(0, Math.Min(255, (int)Mathf.Round(basePixel.g * (1f - alpha) + tint.g * alpha))),
                        (byte)Math.Max(0, Math.Min(255, (int)Mathf.Round(basePixel.b * (1f - alpha) + tint.b * alpha))),
                        basePixel.a);
                }
            }

            texture = new Texture2D(TextureSize, TextureSize, TextureFormat.RGBA32, mipChain: false);
            texture.name = "AyameICCT_RedCannon_" + paint + "_" + ideo.iconDef.defName;
            texture.filterMode = FilterMode.Bilinear;
            texture.wrapMode = TextureWrapMode.Clamp;
            texture.SetPixels32(pixels);
            texture.Apply(updateMipmaps: false, makeNoLongerReadable: false);
            return true;
        }

        private static bool TryReadBasePixels(RedGunPaint paint, out Color32[] pixels)
        {
            pixels = null;
            string fileName = paint == RedGunPaint.GreenCamo
                ? "ZTZ100_105mm_GreenCamo_NoEmblem.png"
                : paint == RedGunPaint.ParadeCamo
                    ? "ZTZ100_105mm_ParadeCamo_NoEmblem.png"
                    : "ZTZ100_105mm_BlackIron_NoEmblem.png";
            string relative = Path.Combine("Textures", "Things", "Item", "Equipment", "WeaponRanged", fileName);
            string modRoot = ModRoot;
            if (string.IsNullOrEmpty(modRoot))
            {
                return false;
            }
            string path = Path.Combine(modRoot, relative);
            return File.Exists(path) && TryReadPng(path, out pixels);
        }

        private static bool TryReadIconPixels(Ideo ideo, out Color32[] pixels, out int width, out int height)
        {
            pixels = null;
            width = height = 0;
            Texture2D icon = ideo.Icon;
            if (icon != null)
            {
                try
                {
                    pixels = icon.GetPixels32();
                    width = icon.width;
                    height = icon.height;
                    if (pixels != null && pixels.Length == width * height)
                    {
                        return true;
                    }
                }
                catch (Exception)
                {
                    // Waylith can normally rehydrate from its texture cache; fall back to SourcePath below.
                }
            }

            string sourcePath = GetTextureSourcePath(icon);
            if (!string.IsNullOrEmpty(sourcePath) && File.Exists(sourcePath))
            {
                return TryReadPng(sourcePath, out pixels, out width, out height);
            }
            if (!string.IsNullOrEmpty(ideo.iconDef?.iconPath))
            {
                for (int i = 0; i < LoadedModManager.RunningModsListForReading.Count; i++)
                {
                    string candidate = Path.Combine(LoadedModManager.RunningModsListForReading[i].RootDir,
                        "Textures", ideo.iconDef.iconPath + ".png");
                    if (File.Exists(candidate))
                    {
                        return TryReadPng(candidate, out pixels, out width, out height);
                    }
                }
            }
            return false;
        }

        private static bool TryReadPng(string path, out Color32[] pixels)
        {
            return TryReadPng(path, out pixels, out _, out _);
        }

        private static bool TryReadPng(string path, out Color32[] pixels, out int width, out int height)
        {
            pixels = null;
            width = height = 0;
            try
            {
                Texture2D texture = new Texture2D(2, 2, TextureFormat.RGBA32, mipChain: false);
                if (!texture.LoadImage(File.ReadAllBytes(path)))
                {
                    return false;
                }
                width = texture.width;
                height = texture.height;
                pixels = texture.GetPixels32();
                return pixels != null && pixels.Length == width * height;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static string GetTextureSourcePath(Texture2D texture)
        {
            if (texture == null)
            {
                return null;
            }
            try
            {
                PropertyInfo core = typeof(Texture2D).GetProperty("CoreTexture",
                    BindingFlags.Instance | BindingFlags.NonPublic);
                object coreTexture = core?.GetValue(texture);
                PropertyInfo source = coreTexture?.GetType().GetProperty("SourcePath");
                return source?.GetValue(coreTexture) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static string ModRoot
        {
            get
            {
                for (int i = 0; i < LoadedModManager.RunningModsListForReading.Count; i++)
                {
                    ModContentPack pack = LoadedModManager.RunningModsListForReading[i];
                    if (pack.PackageId == AyameICCTMod.PackageId)
                    {
                        return pack.RootDir;
                    }
                }
                return null;
            }
        }

        private static Color32 MatteTint(Color color)
        {
            Color.RGBToHSV(color, out float h, out float s, out float v);
            Color matte = Color.HSVToRGB(h, s * 0.72f, v * 0.86f);
            return matte;
        }

        private static Color32 SampleBilinear(Color32[] pixels, int width, int height, float x, float y)
        {
            x = Mathf.Clamp(x, 0f, width - 1f);
            y = Mathf.Clamp(y, 0f, height - 1f);
            int x0 = Mathf.FloorToInt(x);
            int y0 = Mathf.FloorToInt(y);
            int x1 = Mathf.Min(x0 + 1, width - 1);
            int y1 = Mathf.Min(y0 + 1, height - 1);
            float tx = x - x0;
            float ty = y - y0;
            Color32 a = pixels[y0 * width + x0];
            Color32 b = pixels[y0 * width + x1];
            Color32 c = pixels[y1 * width + x0];
            Color32 d = pixels[y1 * width + x1];
            return new Color32(
                (byte)Mathf.RoundToInt(Mathf.Lerp(Mathf.Lerp(a.r, b.r, tx), Mathf.Lerp(c.r, d.r, tx), ty)),
                (byte)Mathf.RoundToInt(Mathf.Lerp(Mathf.Lerp(a.g, b.g, tx), Mathf.Lerp(c.g, d.g, tx), ty)),
                (byte)Mathf.RoundToInt(Mathf.Lerp(Mathf.Lerp(a.b, b.b, tx), Mathf.Lerp(c.b, d.b, tx), ty)),
                (byte)Mathf.RoundToInt(Mathf.Lerp(Mathf.Lerp(a.a, b.a, tx), Mathf.Lerp(c.a, d.a, tx), ty)));
        }

        private readonly struct EmblemKey : IEquatable<EmblemKey>
        {
            private readonly RedGunPaint paint;
            private readonly string iconDefName;
            private readonly Color32 tint;

            internal EmblemKey(RedGunPaint paint, string iconDefName, Color32 tint)
            {
                this.paint = paint;
                this.iconDefName = iconDefName;
                this.tint = tint;
            }

            public bool Equals(EmblemKey other)
            {
                return paint == other.paint && iconDefName == other.iconDefName && tint.Equals(other.tint);
            }

            public override bool Equals(object obj)
            {
                return obj is EmblemKey other && Equals(other);
            }

            public override int GetHashCode()
            {
                unchecked
                {
                    int hash = ((int)paint * 397) ^ (iconDefName?.GetHashCode() ?? 0);
                    hash = (hash * 397) ^ tint.r;
                    hash = (hash * 397) ^ tint.g;
                    hash = (hash * 397) ^ tint.b;
                    hash = (hash * 397) ^ tint.a;
                    return hash;
                }
            }
        }
    }
}

using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    internal static class CodexRegistry
    {
        private static IReadOnlyList<CodexEntry> cachedEntries;
        private static Dictionary<string, CodexTier> cachedRatings;

        internal static IReadOnlyList<CodexEntry> Entries
        {
            get
            {
                if (cachedEntries == null)
                {
                    Rebuild();
                }
                return cachedEntries;
            }
        }

        internal static void ResetCache()
        {
            cachedEntries = null;
            cachedRatings = null;
        }

        internal static bool TryGetTier(string defName, out CodexTier tier)
        {
            if (cachedRatings == null)
            {
                Rebuild();
            }
            if (!string.IsNullOrEmpty(defName) && cachedRatings.TryGetValue(defName, out tier) && tier != CodexTier.None)
            {
                return true;
            }
            tier = CodexTier.None;
            return false;
        }

        internal static bool TryParseTier(string raw, out CodexTier tier)
        {
            tier = CodexTier.None;
            if (string.IsNullOrWhiteSpace(raw))
            {
                return false;
            }
            switch (raw.Trim().ToUpperInvariant())
            {
                case "S+":
                case "SPLUS":
                    tier = CodexTier.SPlus;
                    return true;
                case "S":
                    tier = CodexTier.S;
                    return true;
                case "A":
                    tier = CodexTier.A;
                    return true;
                case "B":
                    tier = CodexTier.B;
                    return true;
                case "C":
                    tier = CodexTier.C;
                    return true;
                case "D":
                    tier = CodexTier.D;
                    return true;
                case "N/A":
                case "NA":
                    tier = CodexTier.NA;
                    return true;
                default:
                    return false;
            }
        }

        internal static Color TierColor(CodexTier tier)
        {
            switch (tier)
            {
                case CodexTier.SPlus:
                    return new Color(1.00f, 0.45f, 0.85f);
                case CodexTier.S:
                    return new Color(1.00f, 0.78f, 0.24f);
                case CodexTier.A:
                    return new Color(0.96f, 0.45f, 0.36f);
                case CodexTier.B:
                    return new Color(0.45f, 0.76f, 0.98f);
                case CodexTier.C:
                    return new Color(0.80f, 0.84f, 0.88f);
                case CodexTier.D:
                    return new Color(0.60f, 0.64f, 0.68f);
                case CodexTier.NA:
                    return new Color(0.55f, 0.60f, 0.66f);
                default:
                    return Color.white;
            }
        }

        internal static string TierCode(CodexTier tier)
        {
            switch (tier)
            {
                case CodexTier.None:
                    return string.Empty;
                case CodexTier.SPlus:
                    return "S+";
                case CodexTier.NA:
                    return "N/A";
                default:
                    return tier.ToString();
            }
        }

        internal static string TierKeySuffix(CodexTier tier)
        {
            return tier == CodexTier.None ? string.Empty : tier.ToString();
        }

        internal static string CategoryLabel(CodexCategory category)
        {
            switch (category)
            {
                case CodexCategory.Weapon:
                    return "AyameICCT_Codex_CatWeapon".Translate();
                case CodexCategory.Apparel:
                    return "AyameICCT_Codex_CatApparel".Translate();
                case CodexCategory.Mechanoid:
                    return "AyameICCT_Codex_CatMechanoid".Translate();
                case CodexCategory.Building:
                    return "AyameICCT_Codex_CatBuilding".Translate();
                case CodexCategory.Item:
                    return "AyameICCT_Codex_CatItem".Translate();
                default:
                    return "AyameICCT_Codex_CatAll".Translate();
            }
        }

        internal static bool IsEligibleCodexThing(ThingDef def, HashSet<string> excludedDefNames)
        {
            if (def == null || string.IsNullOrEmpty(def.defName) || string.IsNullOrEmpty(def.label))
            {
                return false;
            }
            if (def.modContentPack == null
                || !string.Equals(def.modContentPack.PackageId, AyameICCTMod.PackageId, StringComparison.OrdinalIgnoreCase))
            {
                return false;
            }
            if (def.HasModExtension<DefModExtension_CodexExcluded>())
            {
                return false;
            }
            if (excludedDefNames != null && excludedDefNames.Contains(def.defName))
            {
                return false;
            }
            if (def.category != ThingCategory.Item
                && def.category != ThingCategory.Building
                && def.category != ThingCategory.Pawn
                && def.category != ThingCategory.Plant)
            {
                return false;
            }
            if (def.IsBlueprint || def.IsFrame || def.IsCorpse || def.isUnfinishedThing)
            {
                return false;
            }
            if (def.projectile != null || def.mote != null || def.filth != null || def.skyfaller != null)
            {
                return false;
            }
            if (def.thingClass == typeof(MinifiedThing))
            {
                return false;
            }
            return true;
        }

        internal static CodexCategory Classify(ThingDef def)
        {
            if (def.category == ThingCategory.Pawn || def.race != null)
            {
                return CodexCategory.Mechanoid;
            }
            if (def.category == ThingCategory.Building)
            {
                return CodexCategory.Building;
            }
            if (def.IsWeapon)
            {
                return CodexCategory.Weapon;
            }
            if (def.IsApparel)
            {
                return CodexCategory.Apparel;
            }
            return CodexCategory.Item;
        }

        private static void Rebuild()
        {
            Dictionary<string, CodexTier> ratings = new Dictionary<string, CodexTier>(StringComparer.Ordinal);
            HashSet<string> excluded = new HashSet<string>(StringComparer.Ordinal);

            List<CodexRatingConfigDef> configs = DefDatabase<CodexRatingConfigDef>.AllDefsListForReading;
            if (configs != null)
            {
                for (int i = 0; i < configs.Count; i++)
                {
                    CodexRatingConfigDef cfg = configs[i];
                    if (cfg == null)
                    {
                        continue;
                    }
                    if (cfg.excludedDefNames != null)
                    {
                        for (int j = 0; j < cfg.excludedDefNames.Count; j++)
                        {
                            string ex = cfg.excludedDefNames[j];
                            if (!string.IsNullOrWhiteSpace(ex))
                            {
                                excluded.Add(ex.Trim());
                            }
                        }
                    }
                    if (cfg.ratings != null)
                    {
                        for (int j = 0; j < cfg.ratings.Count; j++)
                        {
                            CodexRatingEntry r = cfg.ratings[j];
                            if (r == null || string.IsNullOrWhiteSpace(r.defName))
                            {
                                continue;
                            }
                            string key = r.defName.Trim();
                            if (TryParseTier(r.tier, out CodexTier parsed))
                            {
                                ratings[key] = parsed;
                            }
                            else
                            {
                                ratings.Remove(key);
                            }
                        }
                    }
                }
            }

            List<CodexEntry> list = new List<CodexEntry>();
            List<ThingDef> allDefs = DefDatabase<ThingDef>.AllDefsListForReading;
            if (allDefs != null)
            {
                for (int i = 0; i < allDefs.Count; i++)
                {
                    ThingDef def = allDefs[i];
                    if (!IsEligibleCodexThing(def, excluded))
                    {
                        continue;
                    }
                    ratings.TryGetValue(def.defName, out CodexTier tier);
                    list.Add(new CodexEntry(def, Classify(def), tier));
                }
            }

            list.Sort((a, b) =>
            {
                int catCmp = a.Category.CompareTo(b.Category);
                if (catCmp != 0)
                {
                    return catCmp;
                }
                int labelCmp = StringComparer.CurrentCultureIgnoreCase.Compare(a.DisplayLabel, b.DisplayLabel);
                if (labelCmp != 0)
                {
                    return labelCmp;
                }
                return StringComparer.Ordinal.Compare(a.ThingDef.defName, b.ThingDef.defName);
            });

            cachedRatings = ratings;
            cachedEntries = list;
        }
    }
}

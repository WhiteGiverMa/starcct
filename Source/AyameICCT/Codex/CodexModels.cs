using System.Collections.Generic;
using System.Xml;
using Verse;

namespace AyameICCT
{
    public enum CodexCategory
    {
        All = 0,
        Weapon = 1,
        Apparel = 2,
        Mechanoid = 3,
        Building = 4,
        Item = 5
    }

    public enum CodexTier
    {
        None = 0,
        SPlus = 1,
        S = 2,
        A = 3,
        B = 4,
        C = 5,
        D = 6,
        NA = 7
    }

    public sealed class DefModExtension_CodexExcluded : DefModExtension
    {
    }

    public sealed class CodexRatingEntry
    {
        public string defName;
        public string tier;

        public void LoadDataFromXmlCustom(XmlNode xmlRoot)
        {
            if (xmlRoot == null)
            {
                return;
            }
            if (xmlRoot.Name == "li")
            {
                foreach (XmlNode child in xmlRoot.ChildNodes)
                {
                    if (child.NodeType != XmlNodeType.Element)
                    {
                        continue;
                    }
                    if (child.Name == "defName")
                    {
                        defName = child.InnerText?.Trim();
                    }
                    else if (child.Name == "tier")
                    {
                        tier = child.InnerText?.Trim();
                    }
                }
                return;
            }
            defName = xmlRoot.Name?.Trim();
            tier = xmlRoot.InnerText?.Trim();
        }
    }

    public sealed class CodexRatingConfigDef : Def
    {
        public List<CodexRatingEntry> ratings = new List<CodexRatingEntry>();
        public List<string> excludedDefNames = new List<string>();
    }

    internal sealed class CodexEntry
    {
        public ThingDef ThingDef { get; }
        public CodexCategory Category { get; }
        public CodexTier Tier { get; }

        public CodexEntry(ThingDef thingDef, CodexCategory category, CodexTier tier)
        {
            ThingDef = thingDef;
            Category = category;
            Tier = tier;
        }

        public string DisplayLabel => ThingDef.LabelCap.ToString();
    }
}

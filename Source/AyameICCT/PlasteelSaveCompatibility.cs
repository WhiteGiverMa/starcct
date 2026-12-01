using System;
using System.Collections.Generic;
using System.Globalization;
using System.Xml;
using HarmonyLib;
using RimWorld;
using Verse;

namespace AyameICCT
{
    internal static class PlasteelSaveCompatibility
    {
        private const string RetiredResearch = "TechPlasteelCrafting";
        private static readonly HashSet<string> RetiredRecipes = new HashSet<string>(StringComparer.Ordinal)
        {
            "MakePlasteelFromMachining", "MakePlasteelFromMachining_5", "MakePlasteelFromMachining_10",
            "MakePlasteelFromRefining", "MakePlasteelFromRefining_5"
        };

        internal static void Install(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method(typeof(BackCompatibility), nameof(BackCompatibility.WasDefRemoved)),
                postfix: new HarmonyMethod(typeof(PlasteelSaveCompatibility), nameof(WasDefRemoved)));
            harmony.Patch(AccessTools.Method(typeof(ResearchManager), nameof(ResearchManager.ExposeData)),
                prefix: new HarmonyMethod(typeof(PlasteelSaveCompatibility), nameof(ResearchBeforeLoad)));
            harmony.Patch(AccessTools.Method(typeof(BillStack), nameof(BillStack.ExposeData)),
                prefix: new HarmonyMethod(typeof(PlasteelSaveCompatibility), nameof(BillsBeforeLoad)));
            harmony.Patch(AccessTools.Method(typeof(UnfinishedThing), nameof(UnfinishedThing.ExposeData)),
                prefix: new HarmonyMethod(typeof(PlasteelSaveCompatibility), nameof(UnfinishedBeforeLoad)));
        }

        private static void WasDefRemoved(string defName, Type type, ref bool __result)
        {
            if ((type == typeof(ResearchProjectDef) && defName == RetiredResearch)
                || (type == typeof(RecipeDef) && defName != null && RetiredRecipes.Contains(defName)))
            {
                __result = true;
            }
        }

        private static XmlNode LoadingNode => Scribe.mode == LoadSaveMode.LoadingVars
            ? Scribe.loader.curXmlParent : null;

        private static void ResearchBeforeLoad()
        {
            XmlNode root = LoadingNode;
            if (root == null)
            {
                return;
            }
            XmlNode current = root["currentProj"];
            if (current?.InnerText == RetiredResearch)
            {
                current.InnerText = "null";
            }
            // Remove both halves before Scribe builds dictionaries; no progress is assigned to the new research.
            foreach (XmlNode dictionary in root.ChildNodes)
            {
                XmlNodeList keys = dictionary["keys"]?.SelectNodes("li");
                XmlNodeList values = dictionary["values"]?.SelectNodes("li");
                if (keys == null)
                {
                    continue;
                }
                for (int i = keys.Count - 1; i >= 0; i--)
                {
                    if (keys[i].InnerText != RetiredResearch)
                    {
                        continue;
                    }
                    if (values != null && i < values.Count)
                    {
                        values[i].ParentNode.RemoveChild(values[i]);
                    }
                    keys[i].ParentNode.RemoveChild(keys[i]);
                }
            }
        }

        private static void BillsBeforeLoad()
        {
            XmlNode root = LoadingNode;
            XmlNodeList bills = root?["bills"]?.SelectNodes("li");
            if (bills == null)
            {
                return;
            }
            // Invalid Bills must never be instantiated: cross-reference registration asks for their ID before cleanup.
            for (int i = bills.Count - 1; i >= 0; i--)
            {
                string recipe = bills[i]["recipe"]?.InnerText;
                if (recipe != null && RetiredRecipes.Contains(recipe))
                {
                    bills[i].ParentNode.RemoveChild(bills[i]);
                }
            }
            XmlNode table = root.ParentNode;
            if (IsRetiredBillReference(table?["activeBill"]?.InnerText))
            {
                SetValue(table, "activeBill", "null");
                SetValue(table, "prepared", "False");
                SetValue(table, "totalWorkAmount", "0");
                SetValue(table, "curWorkAmount", "0");
            }
        }

        private static void UnfinishedBeforeLoad()
        {
            XmlNode root = LoadingNode;
            string recipe = root?["recipe"]?.InnerText;
            if ((recipe != null && RetiredRecipes.Contains(recipe)) || IsRetiredBillReference(root?["bill"]?.InnerText))
            {
                SetValue(root, "bill", "null");
            }
        }

        private static bool IsRetiredBillReference(string reference)
        {
            if (reference == null)
            {
                return false;
            }
            foreach (string recipe in RetiredRecipes)
            {
                string prefix = "Bill_" + recipe + "_";
                if (reference.StartsWith(prefix, StringComparison.Ordinal)
                    && int.TryParse(reference.Substring(prefix.Length), NumberStyles.Integer, CultureInfo.InvariantCulture, out _))
                {
                    return true;
                }
            }
            return false;
        }

        private static void SetValue(XmlNode parent, string name, string value)
        {
            XmlNode child = parent[name];
            if (child == null)
            {
                child = parent.OwnerDocument.CreateElement(name);
                parent.AppendChild(child);
            }
            child.InnerText = value;
        }
    }
}

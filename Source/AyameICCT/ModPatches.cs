using System;
using System.Collections.Generic;
using System.Xml.Linq;
using HarmonyLib;
using RimWorld;
using RimWorld.IO;
using Verse;

namespace AyameICCT
{
    internal static class ModPatches
    {
        private static bool installed;

        internal static void Install()
        {
            if (installed)
            {
                return;
            }
            Harmony harmony = new Harmony(AyameICCTMod.PackageId);
            harmony.Patch(AccessTools.PropertyGetter(typeof(ModMetaData), nameof(ModMetaData.Name)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(MetadataName)));
            harmony.Patch(AccessTools.PropertyGetter(typeof(ModMetaData), nameof(ModMetaData.Description)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(MetadataDescription)));
            harmony.Patch(AccessTools.PropertyGetter(typeof(ModContentPack), nameof(ModContentPack.Name)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(ContentName)));
            harmony.Patch(AccessTools.Method(typeof(DefInjectionPackage), nameof(DefInjectionPackage.AddDataFromFile),
                    new[] { typeof(VirtualFile), typeof(bool).MakeByRefType(), typeof(string) }),
                prefix: new HarmonyMethod(typeof(ModPatches), nameof(FilterInactiveMayRequireDefInjections)));
            harmony.Patch(AccessTools.Method(typeof(PlayDataLoader), "ResetStaticDataPost"),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(AfterDefsResolved)));
            harmony.Patch(AccessTools.Method(typeof(FoodUtility), nameof(FoodUtility.GetFoodKind), new[] { typeof(Thing) }),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(PreparedFoodKind)));
            harmony.Patch(AccessTools.Method(typeof(StockGenerator_BuyExpensiveSimple), nameof(StockGenerator_BuyExpensiveSimple.HandlesThingDef)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(ChangfenTraderPurchase)));
            harmony.Patch(AccessTools.Method(typeof(Building_CommsConsole), nameof(Building_CommsConsole.GetFloatMenuOptions),
                    new[] { typeof(Pawn) }),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(CommsConsoleOptions)));
            harmony.Patch(AccessTools.Method(typeof(PawnNamingUtility), nameof(PawnNamingUtility.NamePawnDialog)),
                prefix: new HarmonyMethod(typeof(ModPatches), nameof(NamePawnDialog)));
            harmony.Patch(AccessTools.Method(typeof(GenRecipe), nameof(GenRecipe.MakeRecipeProducts)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(SynthesisProducts)));
            harmony.Patch(AccessTools.Method(typeof(Bill_Production), nameof(Bill_Production.Notify_IterationCompleted)),
                postfix: new HarmonyMethod(typeof(ModPatches), nameof(SynthesisCompleted)));
            PlasteelSaveCompatibility.Install(harmony);
            CSLR4Integration.Install(harmony);
            RedGunIntegration.Install(harmony);
            EquipmentRequirementIntegration.Install(harmony);
            LongRecoilBarrelIntegration.Install(harmony);
            ExactFireRate.InstallUnlessYaceActive(harmony);
            LifeSupportRecycling.Install(harmony);
            if (ModsConfig.BiotechActive)
            {
                harmony.CreateClassProcessor(typeof(TacticalCommands)).Patch();
                harmony.CreateClassProcessor(typeof(NewEnergyCharging)).Patch();
                harmony.CreateClassProcessor(typeof(AssemblyWorker)).Patch();
                harmony.CreateClassProcessor(typeof(CIWSMount)).Patch();
                harmony.CreateClassProcessor(typeof(MeshCaravans)).Patch();
                harmony.CreateClassProcessor(typeof(SoldierPatches)).Patch();
                SoldierPatches.InstallOptional(harmony);
                harmony.CreateClassProcessor(typeof(CaptainPatches)).Patch();
                CaptainPatches.InstallOptional(harmony);
            }
            installed = true;
        }

        private static void SynthesisProducts(RecipeDef recipeDef, ref IEnumerable<Thing> __result)
        {
            if (PlasteelSynthesis.IsSynthesis(recipeDef))
            {
                __result = PlasteelSynthesis.LegalStacks(__result);
            }
        }

        private static void SynthesisCompleted(Bill_Production __instance, Pawn billDoer)
        {
            PlasteelSynthesis.Completed(__instance, billDoer);
        }

        private static IEnumerable<FloatMenuOption> CommsConsoleOptions(IEnumerable<FloatMenuOption> __result,
            Building_CommsConsole __instance, Pawn myPawn)
        {
            return CommsConsoleShop.AppendContactOption(__result, __instance, myPawn);
        }

        private static void NamePawnDialog(Pawn pawn)
        {
            ReprogrammingKeyUtility.EnsureName(pawn);
        }

        private static void AfterDefsResolved()
        {
            ChangfenIntegration.Apply();
            PackagingFoodFilter.Apply(AyameICCTMod.Settings);
            CSLR4Integration.ApplyStatParts();
            LongRecoilBarrelIntegration.ResetCache();
            CodexRegistry.ResetCache();
            if (ModsConfig.BiotechActive)
            {
                NewEnergyCharging.ResetCache();
                CaptainWeaponFilter.ResetCache();
            }
        }

        private static void ChangfenTraderPurchase(ThingDef thingDef, ref bool __result)
        {
            if (ChangfenIntegration.IsChangfen(thingDef))
            {
                __result = true;
            }
        }

        private static void PreparedFoodKind(Thing food, ref FoodKind __result)
        {
            if (AyameICCTMod.Settings?.PreparedIngredientsAny != true
                || food?.def != ThingDefOf.MealSurvivalPack || __result != FoodKind.NonMeat)
            {
                return;
            }
            CompIngredients ingredients = food.TryGetComp<CompIngredients>();
            if (ingredients != null && ingredients.ingredients.Exists(def => PackagingFoodFilter.IsPreparedIngredient(def)
                && (FoodUtility.GetFoodKind(def) == FoodKind.Any || PackagingFoodFilter.IsCombatRation(def))))
            {
                __result = FoodKind.Any;
            }
        }

        private static void MetadataName(ModMetaData __instance, ref string __result)
        {
            if (__instance != null && __instance.packageIdLowerCase == AyameICCTMod.PackageId)
            {
                Localize("UD_ModName", ref __result);
            }
        }

        private static void MetadataDescription(ModMetaData __instance, ref string __result)
        {
            if (__instance != null && __instance.packageIdLowerCase == AyameICCTMod.PackageId)
            {
                Localize("UD_ModDescription", ref __result);
            }
        }

        private static void ContentName(ModContentPack __instance, ref string __result)
        {
            if (__instance != null && __instance.PackageId == AyameICCTMod.PackageId)
            {
                Localize("UD_ModName", ref __result);
            }
        }

        private static void Localize(string key, ref string result)
        {
            // Never load or translate language data from metadata getters during startup.
            LoadedLanguage language = LanguageDatabase.activeLanguage;
            if (language?.keyedReplacements != null
                && language.keyedReplacements.TryGetValue(key, out LoadedLanguage.KeyedReplacement text)
                && text != null && !text.isPlaceholder && !string.IsNullOrEmpty(text.value))
            {
                result = text.value;
            }
        }

        private static void FilterInactiveMayRequireDefInjections(ref string preloadedFileContents)
        {
            if (string.IsNullOrEmpty(preloadedFileContents)
                || preloadedFileContents.IndexOf("MayRequire=", StringComparison.Ordinal) < 0)
            {
                return;
            }
            XDocument doc = VirtualFileInfoExt.LoadAsXDocument(preloadedFileContents);
            XElement root = doc.Root;
            if (root == null)
            {
                return;
            }
            string rootReq = root.Attribute("MayRequire")?.Value;
            if (!string.IsNullOrEmpty(rootReq) && !AreAllRequiredModsActive(rootReq))
            {
                root.RemoveNodes();
                preloadedFileContents = doc.ToString(SaveOptions.DisableFormatting);
                return;
            }
            List<XElement> toRemove = null;
            foreach (XElement child in root.Elements())
            {
                string req = child.Attribute("MayRequire")?.Value;
                if (!string.IsNullOrEmpty(req) && !AreAllRequiredModsActive(req))
                {
                    toRemove ??= new List<XElement>();
                    toRemove.Add(child);
                }
            }
            if (toRemove != null)
            {
                for (int i = 0; i < toRemove.Count; i++)
                {
                    toRemove[i].Remove();
                }
                preloadedFileContents = doc.ToString(SaveOptions.DisableFormatting);
            }
        }

        private static bool AreAllRequiredModsActive(string mayRequire)
        {
            string[] parts = mayRequire.Split(',');
            for (int i = 0; i < parts.Length; i++)
            {
                string id = parts[i].Trim();
                if (!string.IsNullOrEmpty(id) && ModLister.GetActiveModWithIdentifier(id, ignorePostfix: true) == null)
                {
                    return false;
                }
            }
            return true;
        }
    }
}

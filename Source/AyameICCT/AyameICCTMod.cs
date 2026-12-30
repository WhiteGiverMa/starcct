using UnityEngine;
using Verse;

namespace AyameICCT
{
    public class PackagingSettings : ModSettings
    {
        public bool IncludeNutrientPaste = true;
        public bool IncludeKibble;
        public bool AllowRepackaging;
        public bool PreparedIngredientsAny;
        public bool InheritIngredientMood;

        public void ResetDefaults()
        {
            IncludeNutrientPaste = true;
            IncludeKibble = false;
            AllowRepackaging = false;
            PreparedIngredientsAny = false;
            InheritIngredientMood = false;
        }

        public override void ExposeData()
        {
            Scribe_Values.Look(ref IncludeNutrientPaste, "includeNutrientPaste", true);
            Scribe_Values.Look(ref IncludeKibble, "includeKibble", false);
            Scribe_Values.Look(ref AllowRepackaging, "allowRepackaging", false);
            Scribe_Values.Look(ref PreparedIngredientsAny, "preparedIngredientsAny", false);
            Scribe_Values.Look(ref InheritIngredientMood, "inheritIngredientMood", false);
        }
    }

    public class AyameICCTMod : Mod
    {
        public const string PackageId = "whitegiver.ud";
        public static PackagingSettings Settings { get; private set; }

        public AyameICCTMod(ModContentPack content) : base(content)
        {
            Settings = GetSettings<PackagingSettings>();
            ModPatches.Install();
        }

        public override string SettingsCategory()
        {
            return "UD_ModName".Translate();
        }

        public override void DoSettingsWindowContents(Rect inRect)
        {
            bool paste = Settings.IncludeNutrientPaste;
            bool kibble = Settings.IncludeKibble;
            bool repackaging = Settings.AllowRepackaging;
            Listing_Standard listing = new Listing_Standard();
            listing.Begin(inRect);
            listing.CheckboxLabeled("UD_IncludeNutrientPaste".Translate(), ref Settings.IncludeNutrientPaste,
                "UD_IncludeNutrientPasteTip".Translate());
            listing.CheckboxLabeled("UD_IncludeKibble".Translate(), ref Settings.IncludeKibble,
                "UD_IncludeKibbleTip".Translate());
            listing.CheckboxLabeled("UD_AllowRepackaging".Translate(), ref Settings.AllowRepackaging,
                "UD_AllowRepackagingTip".Translate());
            listing.Gap();
            listing.CheckboxLabeled("UD_PreparedIngredientsAny".Translate(), ref Settings.PreparedIngredientsAny,
                "UD_PreparedIngredientsAnyTip".Translate());
            listing.CheckboxLabeled("UD_InheritIngredientMood".Translate(), ref Settings.InheritIngredientMood,
                "UD_InheritIngredientMoodTip".Translate());
            listing.Gap();
            if (listing.ButtonText("UD_ResetDefaults".Translate()))
            {
                Settings.ResetDefaults();
            }
            if (listing.ButtonText("UD_Codex_OpenFromSettings".Translate()))
            {
                Find.WindowStack.Add(new Dialog_Codex());
            }
            listing.Gap();
            listing.Label("UD_FoodRules".Translate());
            listing.Gap();
            listing.Label("UD_FilterChanges".Translate());
            listing.End();

            if (paste != Settings.IncludeNutrientPaste || kibble != Settings.IncludeKibble
                || repackaging != Settings.AllowRepackaging)
            {
                PackagingFoodFilter.Apply(Settings);
            }
        }
    }
}

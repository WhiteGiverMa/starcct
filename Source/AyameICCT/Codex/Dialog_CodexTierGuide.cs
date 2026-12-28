using UnityEngine;
using Verse;

namespace AyameICCT
{
    internal sealed class Dialog_CodexTierGuide : Window
    {
        private static readonly CodexTier[] OrderedTiers =
        {
            CodexTier.SPlus,
            CodexTier.S,
            CodexTier.A,
            CodexTier.B,
            CodexTier.C,
            CodexTier.D,
            CodexTier.NA
        };

        private static readonly Color BadgeBgColor = new Color(0.14f, 0.16f, 0.19f, 0.95f);

        public override Vector2 InitialSize => new Vector2(560f, 480f);

        public Dialog_CodexTierGuide()
        {
            doCloseX = true;
            doCloseButton = true;
            absorbInputAroundWindow = true;
            closeOnClickedOutside = true;
            forcePause = true;
        }

        public override void DoWindowContents(Rect inRect)
        {
            float y = 0f;

            Text.Font = GameFont.Medium;
            Widgets.Label(new Rect(0f, y, inRect.width, 32f), "AyameICCT_Codex_TierGuideTitle".Translate());
            y += 34f;

            Widgets.DrawLineHorizontal(0f, y, inRect.width);
            y += 10f;

            Text.Font = GameFont.Small;
            string intro = "AyameICCT_Codex_TierGuideIntro".Translate();
            float introHeight = Text.CalcHeight(intro, inRect.width);
            Widgets.Label(new Rect(0f, y, inRect.width, introHeight), intro);
            y += introHeight + 12f;

            for (int i = 0; i < OrderedTiers.Length; i++)
            {
                CodexTier tier = OrderedTiers[i];
                string code = CodexRegistry.TierCode(tier);
                string desc = ("AyameICCT_Codex_TierDesc_" + CodexRegistry.TierKeySuffix(tier)).Translate();

                float badgeWidth = 42f;
                float textX = badgeWidth + 12f;
                float textWidth = inRect.width - textX;
                float rowHeight = Mathf.Max(28f, Text.CalcHeight(desc, textWidth) + 4f);

                Rect badgeRect = new Rect(0f, y + 1f, badgeWidth, 24f);
                Color tierColor = CodexRegistry.TierColor(tier);
                Widgets.DrawBoxSolid(badgeRect, BadgeBgColor);
                GUI.color = tierColor;
                Widgets.DrawBox(badgeRect, 1);
                TextAnchor prevAnchor = Text.Anchor;
                Text.Anchor = TextAnchor.MiddleCenter;
                Widgets.Label(badgeRect, code);
                Text.Anchor = prevAnchor;
                GUI.color = Color.white;

                Widgets.Label(new Rect(textX, y + 2f, textWidth, rowHeight), desc);
                y += rowHeight + 8f;
            }
        }
    }
}

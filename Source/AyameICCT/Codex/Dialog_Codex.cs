using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT
{
    internal sealed class Dialog_Codex : Window
    {
        private const float GridPanelWidth = 368f;
        private const float GridCellSize = 104f;
        private const float GridGap = 8f;
        private const float GridIconSize = 42f;
        private const float ScrollbarWidth = 16f;
        private const float DetailIconSize = 72f;

        private static readonly Color CellColor = new Color(0.12f, 0.12f, 0.12f, 0.38f);
        private static readonly Color SelectedCellColor = new Color(0.24f, 0.28f, 0.34f, 1f);
        private static readonly Color RatingBoxColor = new Color(0.13f, 0.15f, 0.18f, 0.85f);
        private static readonly Color HyperlinkBoxColor = new Color(0.15f, 0.17f, 0.21f, 0.72f);

        private static readonly CodexCategory[] CategoryOrder =
        {
            CodexCategory.All,
            CodexCategory.Weapon,
            CodexCategory.Apparel,
            CodexCategory.Mechanoid,
            CodexCategory.Building,
            CodexCategory.Item
        };

        private readonly QuickSearchWidget searchWidget = new QuickSearchWidget();
        private readonly List<CodexEntry> filteredEntries = new List<CodexEntry>();

        private CodexCategory activeCategory = CodexCategory.All;
        private CodexEntry selectedEntry;
        private Vector2 gridScrollPos;
        private Vector2 detailScrollPos;
        private float detailContentHeight;
        private bool filterDirty = true;

        public override Vector2 InitialSize => new Vector2(980f, 760f);

        public Dialog_Codex()
        {
            doCloseX = true;
            absorbInputAroundWindow = true;
            forcePause = true;
            closeOnCancel = true;
        }

        public override void DoWindowContents(Rect inRect)
        {
            IReadOnlyList<CodexEntry> allEntries = CodexRegistry.Entries;
            if (filterDirty)
            {
                RebuildFilteredEntries(allEntries);
            }

            float curY = inRect.y;

            // Header row: title + search box
            Text.Font = GameFont.Medium;
            float searchWidth = 240f;
            Widgets.Label(new Rect(inRect.x, curY, inRect.width - searchWidth - 16f, 34f),
                "AyameICCT_Codex_Title".Translate());
            Text.Font = GameFont.Small;

            Rect searchRect = new Rect(inRect.xMax - searchWidth, curY + 4f, searchWidth, QuickSearchWidget.WidgetHeight);
            searchWidget.OnGUI(searchRect, () => filterDirty = true, () => filterDirty = true);
            curY += 36f;

            // Count line
            string countText = filteredEntries.Count == allEntries.Count
                ? "AyameICCT_Codex_CountTotal".Translate(allEntries.Count)
                : "AyameICCT_Codex_CountFiltered".Translate(filteredEntries.Count, allEntries.Count);
            GUI.color = ColoredText.SubtleGrayColor;
            Widgets.Label(new Rect(inRect.x, curY, inRect.width, 22f), countText);
            GUI.color = Color.white;
            curY += 26f;

            // Category filter tabs
            DrawCategoryBar(new Rect(inRect.x, curY, inRect.width, 28f), allEntries);
            curY += 36f;

            // Main split body
            Rect bodyRect = new Rect(inRect.x, curY, inRect.width, inRect.yMax - curY);
            Rect leftPanel = new Rect(bodyRect.x, bodyRect.y, GridPanelWidth, bodyRect.height);
            Rect rightPanel = new Rect(leftPanel.xMax + 14f, bodyRect.y,
                bodyRect.width - leftPanel.width - 14f, bodyRect.height);

            Widgets.DrawMenuSection(leftPanel);
            Widgets.DrawMenuSection(rightPanel);

            DrawGrid(leftPanel.ContractedBy(8f));
            DrawDetailPanel(rightPanel.ContractedBy(14f));
        }

        private void DrawCategoryBar(Rect rect, IReadOnlyList<CodexEntry> allEntries)
        {
            float gap = 6f;
            float x = rect.x;
            for (int i = 0; i < CategoryOrder.Length; i++)
            {
                CodexCategory cat = CategoryOrder[i];
                int count = CountInCategory(allEntries, cat);
                if (cat != CodexCategory.All && count == 0)
                {
                    continue;
                }
                string label = $"{CodexRegistry.CategoryLabel(cat)} ({count})";
                float btnWidth = Mathf.Max(78f, Text.CalcSize(label).x + 20f);
                if (x + btnWidth > rect.xMax)
                {
                    break;
                }
                Rect btnRect = new Rect(x, rect.y, btnWidth, rect.height);
                bool active = activeCategory == cat;
                if (active)
                {
                    Widgets.DrawBoxSolid(btnRect, SelectedCellColor);
                    Widgets.DrawBox(btnRect, 1);
                }
                else
                {
                    Widgets.DrawBoxSolid(btnRect, CellColor);
                    if (Mouse.IsOver(btnRect))
                    {
                        Widgets.DrawHighlight(btnRect);
                    }
                }
                TextAnchor prevAnchor = Text.Anchor;
                Text.Anchor = TextAnchor.MiddleCenter;
                Widgets.Label(btnRect, label);
                Text.Anchor = prevAnchor;

                if (Widgets.ButtonInvisible(btnRect))
                {
                    if (activeCategory != cat)
                    {
                        activeCategory = cat;
                        gridScrollPos = Vector2.zero;
                        filterDirty = true;
                    }
                }
                x += btnWidth + gap;
            }
        }

        private static int CountInCategory(IReadOnlyList<CodexEntry> entries, CodexCategory category)
        {
            if (category == CodexCategory.All)
            {
                return entries.Count;
            }
            int count = 0;
            for (int i = 0; i < entries.Count; i++)
            {
                if (entries[i].Category == category)
                {
                    count++;
                }
            }
            return count;
        }

        private void RebuildFilteredEntries(IReadOnlyList<CodexEntry> allEntries)
        {
            filteredEntries.Clear();
            bool hasQuery = searchWidget.filter.Active;
            for (int i = 0; i < allEntries.Count; i++)
            {
                CodexEntry entry = allEntries[i];
                if (activeCategory != CodexCategory.All && entry.Category != activeCategory)
                {
                    continue;
                }
                if (hasQuery && !MatchesSearch(entry))
                {
                    continue;
                }
                filteredEntries.Add(entry);
            }
            searchWidget.noResultsMatched = hasQuery && filteredEntries.Count == 0;
            filterDirty = false;

            if (selectedEntry == null || !filteredEntries.Contains(selectedEntry))
            {
                selectedEntry = filteredEntries.Count > 0 ? filteredEntries[0] : null;
                detailScrollPos = Vector2.zero;
            }
        }

        private bool MatchesSearch(CodexEntry entry)
        {
            QuickSearchFilter filter = searchWidget.filter;
            if (filter.Matches(entry.DisplayLabel))
            {
                return true;
            }
            if (filter.Matches(entry.ThingDef.defName))
            {
                return true;
            }
            if (!string.IsNullOrEmpty(entry.ThingDef.description) && filter.Matches(entry.ThingDef.description))
            {
                return true;
            }
            return false;
        }

        private void DrawGrid(Rect rect)
        {
            if (filteredEntries.Count == 0)
            {
                TextAnchor prevAnchor = Text.Anchor;
                Text.Anchor = TextAnchor.MiddleCenter;
                GUI.color = ColoredText.SubtleGrayColor;
                Widgets.Label(rect, "AyameICCT_Codex_Empty".Translate());
                GUI.color = Color.white;
                Text.Anchor = prevAnchor;
                return;
            }

            float step = GridCellSize + GridGap;
            int cols = Math.Max(1, Mathf.FloorToInt((rect.width - ScrollbarWidth + GridGap) / step));
            int rows = (filteredEntries.Count + cols - 1) / cols;
            Rect viewRect = new Rect(0f, 0f, rect.width - ScrollbarWidth, rows * step);

            Widgets.BeginScrollView(rect, ref gridScrollPos, viewRect);
            for (int i = 0; i < filteredEntries.Count; i++)
            {
                Rect cellRect = new Rect((i % cols) * step, (i / cols) * step, GridCellSize, GridCellSize);
                DrawGridCell(cellRect, filteredEntries[i]);
            }
            Widgets.EndScrollView();
        }

        private void DrawGridCell(Rect rect, CodexEntry entry)
        {
            bool selected = selectedEntry == entry;
            Widgets.DrawBoxSolid(rect, selected ? SelectedCellColor : CellColor);
            Widgets.DrawBox(rect, selected ? 2 : 1);
            if (Mouse.IsOver(rect))
            {
                Widgets.DrawHighlight(rect);
            }

            Rect iconRect = new Rect(rect.center.x - GridIconSize * 0.5f, rect.y + 8f, GridIconSize, GridIconSize);
            DrawFittedIcon(iconRect, entry.ThingDef);

            if (entry.Tier != CodexTier.None)
            {
                DrawTierCornerBadge(rect, entry.Tier);
            }

            Text.Font = GameFont.Small;
            TextAnchor prevAnchor = Text.Anchor;
            Text.Anchor = TextAnchor.MiddleCenter;
            Rect labelRect = new Rect(rect.x + 4f, iconRect.yMax + 2f, rect.width - 8f, rect.yMax - iconRect.yMax - 4f);
            Widgets.Label(labelRect, entry.DisplayLabel);
            Text.Anchor = prevAnchor;

            TooltipHandler.TipRegion(rect, entry.DisplayLabel);
            if (Widgets.ButtonInvisible(rect))
            {
                selectedEntry = entry;
                detailScrollPos = Vector2.zero;
            }
        }

        private static void DrawTierCornerBadge(Rect cellRect, CodexTier tier)
        {
            string code = CodexRegistry.TierCode(tier);
            float badgeWidth = code.Length <= 1 ? 18f : (code.Length == 2 ? 26f : 32f);
            Rect badgeRect = new Rect(cellRect.xMax - badgeWidth - 4f, cellRect.y + 4f, badgeWidth, 18f);
            Color tierColor = CodexRegistry.TierColor(tier);
            Widgets.DrawBoxSolid(badgeRect, RatingBoxColor);
            GUI.color = tierColor;
            Widgets.DrawBox(badgeRect, 1);
            GameFont prevFont = Text.Font;
            TextAnchor prevAnchor = Text.Anchor;
            Text.Font = GameFont.Tiny;
            Text.Anchor = TextAnchor.MiddleCenter;
            Widgets.Label(badgeRect, code);
            Text.Anchor = prevAnchor;
            Text.Font = prevFont;
            GUI.color = Color.white;
        }

        private void DrawDetailPanel(Rect rect)
        {
            if (selectedEntry == null)
            {
                return;
            }

            ThingDef def = selectedEntry.ThingDef;
            Rect viewRect = new Rect(0f, 0f, rect.width - ScrollbarWidth, Mathf.Max(rect.height, detailContentHeight));
            Widgets.BeginScrollView(rect, ref detailScrollPos, viewRect);

            float width = viewRect.width;
            float curY = 0f;

            // Header: icon + title + category & defName
            Rect iconRect = new Rect(0f, curY, DetailIconSize, DetailIconSize);
            DrawFittedIcon(iconRect, def);

            float titleX = iconRect.xMax + 14f;
            float titleWidth = width - titleX;

            Text.Font = GameFont.Medium;
            Widgets.Label(new Rect(titleX, curY + 4f, titleWidth, 34f), selectedEntry.DisplayLabel);

            Text.Font = GameFont.Small;
            GUI.color = ColoredText.SubtleGrayColor;
            string metaLine = $"{CodexRegistry.CategoryLabel(selectedEntry.Category)}  ·  {def.defName}";
            Widgets.Label(new Rect(titleX, curY + 40f, titleWidth, 24f), metaLine);
            GUI.color = Color.white;

            curY = DetailIconSize + 14f;

            // Vanilla InfoCard hyperlink row
            DrawInfoCardHyperlink(width, def, ref curY);
            curY += 14f;

            // Description section
            Text.Font = GameFont.Medium;
            Widgets.Label(new Rect(0f, curY, width, 28f), "AyameICCT_Codex_DescSection".Translate());
            curY += 30f;
            Widgets.DrawLineHorizontal(0f, curY, width);
            curY += 10f;
            Text.Font = GameFont.Small;

            string description = string.IsNullOrWhiteSpace(def.description)
                ? "AyameICCT_Codex_NoDescription".Translate().ToString()
                : def.description;
            float descHeight = Text.CalcHeight(description, width);
            Widgets.Label(new Rect(0f, curY, width, descHeight), description);
            curY += descHeight + 16f;

            // Overpowered Tier Ruling (shown only when configured)
            if (selectedEntry.Tier != CodexTier.None)
            {
                DrawTierRuling(width, selectedEntry.Tier, ref curY);
            }

            Widgets.EndScrollView();
            detailContentHeight = curY + 8f;
        }

        private static void DrawInfoCardHyperlink(float width, ThingDef def, ref float curY)
        {
            float rowHeight = 30f;
            Rect boxRect = new Rect(0f, curY, width, rowHeight);
            Widgets.DrawBoxSolid(boxRect, HyperlinkBoxColor);
            Widgets.DrawBox(boxRect, 1);

            Rect innerRect = boxRect.ContractedBy(4f, 2f);
            string linkText = "AyameICCT_Codex_OpenInfoCard".Translate(def.LabelCap);

            if (Current.Game != null)
            {
                Dialog_InfoCard.Hyperlink hyperlink = new Dialog_InfoCard.Hyperlink(def);
                Widgets.HyperlinkWithIcon(innerRect, hyperlink, linkText, iconMargin: 2f, textOffsetX: 6f,
                    color: Widgets.NormalOptionColor, truncateLabel: true);
            }
            else
            {
                DrawSafeMainMenuHyperlink(innerRect, def, linkText);
            }

            TooltipHandler.TipRegion(boxRect, "AyameICCT_Codex_OpenInfoCardTip".Translate());
            curY += rowHeight;
        }

        private static void DrawSafeMainMenuHyperlink(Rect rect, ThingDef def, string text)
        {
            Rect iconRect = new Rect(rect.x + 2f, rect.y + 2f, rect.height - 4f, rect.height - 4f);
            DrawFittedIcon(iconRect, def);

            Rect labelRect = new Rect(iconRect.xMax + 6f, rect.y, rect.xMax - iconRect.xMax - 6f, rect.height);
            TextAnchor prevAnchor = Text.Anchor;
            bool prevWrap = Text.WordWrap;
            Text.Anchor = TextAnchor.MiddleLeft;
            Text.WordWrap = false;
            GUI.color = Widgets.NormalOptionColor;
            Widgets.Label(labelRect, text.Truncate(labelRect.width));
            GUI.color = Color.white;
            Text.WordWrap = prevWrap;
            Text.Anchor = prevAnchor;

            if (Mouse.IsOver(rect))
            {
                Widgets.DrawHighlight(rect);
            }
            if (Widgets.ButtonInvisible(rect))
            {
                Find.WindowStack.Add(new Dialog_InfoCard(def));
            }
        }

        private static void DrawFittedIcon(Rect iconRect, ThingDef def)
        {
            float drawScale = GenUI.IconDrawScale(def);
            float safeScale = drawScale > 1f ? (1f / drawScale) : 1f;
            Widgets.ThingIcon(iconRect, def, scale: safeScale);
        }

        private static void DrawTierRuling(float width, CodexTier tier, ref float curY)
        {
            const string tierToken = "__AYAME_TIER__";
            string tierCode = CodexRegistry.TierCode(tier);
            string coloredTier = tierCode.Colorize(CodexRegistry.TierColor(tier));
            string rulingText = "AyameICCT_Codex_TierRuling".Translate(tierToken).ToString()
                .Replace(tierToken, coloredTier);

            float padX = 10f;
            float padY = 8f;
            float infoSize = 24f;
            float gap = 8f;
            float textWidth = width - padX * 2f - infoSize - gap;
            float textHeight = Mathf.Max(infoSize, Text.CalcHeight(rulingText, textWidth));
            float boxHeight = textHeight + padY * 2f;

            Rect boxRect = new Rect(0f, curY, width, boxHeight);
            Widgets.DrawBoxSolid(boxRect, RatingBoxColor);
            Color borderColor = CodexRegistry.TierColor(tier);
            borderColor.a = 0.65f;
            GUI.color = borderColor;
            Widgets.DrawBox(boxRect, 1);
            GUI.color = Color.white;

            Rect textRect = new Rect(boxRect.x + padX, boxRect.y + padY, textWidth, textHeight);
            TextAnchor prevAnchor = Text.Anchor;
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(textRect, rulingText);
            Text.Anchor = prevAnchor;

            Rect infoRect = new Rect(boxRect.xMax - padX - infoSize, boxRect.center.y - infoSize * 0.5f,
                infoSize, infoSize);
            TooltipHandler.TipRegion(infoRect, "AyameICCT_Codex_TierGuideTip".Translate());
            if (Widgets.ButtonImage(infoRect, TexButton.Info))
            {
                Find.WindowStack.Add(new Dialog_CodexTierGuide());
            }

            curY += boxHeight + 8f;
        }
    }
}

using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace AyameICCT
{
    internal static class CommsConsoleShop
    {
        internal const string ContactJobDefName = "UD_ContactRestaurant";

        internal static IEnumerable<FloatMenuOption> AppendContactOption(IEnumerable<FloatMenuOption> original,
            Building console, Pawn pawn)
        {
            if (original != null)
            {
                foreach (FloatMenuOption option in original)
                {
                    yield return option;
                }
            }

            FloatMenuOption contact = MakeContactOption(console, pawn);
            if (contact != null)
            {
                yield return contact;
            }
        }

        // ponytail: the shop is a direct service on the console, not a hidden faction or
        // ICommunicable singleton. If it ever needs persistent relations/trade state,
        // that state belongs in a real faction instead of a menu-only shim.
        private static FloatMenuOption MakeContactOption(Building console, Pawn pawn)
        {
            if (console == null || pawn == null)
            {
                return null;
            }

            string failure = FailureReason(console, pawn);
            if (failure != null)
            {
                return new FloatMenuOption("UD_ContactRestaurant".Translate(), null);
            }
            return new FloatMenuOption("UD_ContactRestaurant".Translate(), () => OrderContact(console, pawn));
        }

        private static string FailureReason(Building console, Pawn pawn)
        {
            if (!console.Spawned || console.Map == null || console.Map != pawn.Map || !pawn.Spawned)
            {
                return "CannotUseNoPath".Translate();
            }
            if (console.Faction != Faction.OfPlayer || console.IsForbidden(pawn))
            {
                return "UD_ShopUnavailable".Translate();
            }
            if (!pawn.CanReach(console, RestaurantTerminal.ApproachMode(console), Danger.Some))
            {
                return "CannotUseNoPath".Translate();
            }
            if (console.Map.gameConditionManager.ElectricityDisabled(console.Map))
            {
                return "CannotUseSolarFlare".Translate();
            }
            CompPowerTrader power = console.GetComp<CompPowerTrader>();
            if (power != null && !power.PowerOn)
            {
                return "CannotUseNoPower".Translate();
            }
            if (!pawn.health.capacities.CapableOf(PawnCapacityDefOf.Talking))
            {
                return "CannotUseReason".Translate("IncapableOfCapacity".Translate(
                    PawnCapacityDefOf.Talking.label, pawn.Named("PAWN")));
            }
            if (!RestaurantTerminal.CanUseNow(console)
                || (console.def.hasInteractionCell && !console.InteractionCell.InBounds(console.Map)))
            {
                return "UD_ShopUnavailable".Translate();
            }
            return null;
        }

        private static void OrderContact(Building console, Pawn pawn)
        {
            JobDef jobDef = DefDatabase<JobDef>.GetNamed(ContactJobDefName, false);
            if (jobDef == null)
            {
                Messages.Message("UD_ShopUnavailable".Translate(), pawn, MessageTypeDefOf.RejectInput, historical: false);
                return;
            }
            Job job = JobMaker.MakeJob(jobDef, console);
            pawn.jobs.TryTakeOrderedJob(job, JobTag.Misc);
        }

        private static string FailureMessage(ShopPurchaseFailure failure, int required)
        {
            switch (failure)
            {
                case ShopPurchaseFailure.InvalidQuantity:
                    return "UD_ShopInvalidQuantity".Translate();
                case ShopPurchaseFailure.InvalidPrice:
                    return "UD_ShopInvalidPrice".Translate();
                case ShopPurchaseFailure.InsufficientSilver:
                    return "UD_ShopNotEnoughSilver".Translate(required);
                case ShopPurchaseFailure.NoDropSpot:
                    return "UD_ShopNoDropSpot".Translate();
                case ShopPurchaseFailure.MissingKey:
                    return "UD_ShopMissingKey".Translate();
                case ShopPurchaseFailure.Unavailable:
                    return "UD_ShopUnavailable".Translate();
                default:
                    return "UD_ShopInvalidQuantity".Translate();
            }
        }

        private enum ShopView
        {
            Main,
            Plastics,
            Keys,
            LifeSupportRecycle
        }

        internal sealed class Dialog_ShopMerchant : Window
        {
            private readonly Building console;
            private readonly Pawn actor;
            private readonly bool recycleEligibleOnOpen;
            private ShopView view;
            private float granuleSlider;
            private float sheetSlider;
            private float keySlider = ShopPurchase.KeyMin;
            private bool purchaseStarted;

            internal Dialog_ShopMerchant(Building console, Pawn actor)
            {
                this.console = console;
                this.actor = actor;
                LifeSupportRecycling.TryDeliverPendingForTerminal(console?.Map);
                recycleEligibleOnOpen = LifeSupportRecycling.HasEligibleUnits(console?.Map);
                forcePause = true;
                closeOnAccept = false;
                closeOnCancel = true;
                doCloseX = true;
                absorbInputAroundWindow = true;
            }

            public override Vector2 InitialSize => new Vector2(620f, 400f);

            internal bool ShowsRecycleEntry =>
                LifeSupportRecycling.FeatureAvailable
                && console?.Map != null
                && recycleEligibleOnOpen;

            public override void DoWindowContents(Rect inRect)
            {
                if (!ShopPurchase.IsContextValid(console, actor))
                {
                    Close();
                    return;
                }

                if (view == ShopView.Main)
                {
                    DrawMain(inRect);
                }
                else if (view == ShopView.Plastics)
                {
                    DrawPlastics(inRect);
                }
                else if (view == ShopView.Keys)
                {
                    DrawKeys(inRect);
                }
                else
                {
                    DrawLifeSupportRecycle(inRect);
                }
            }

            private void DrawMain(Rect inRect)
            {
                Text.Font = GameFont.Medium;
                Widgets.Label(new Rect(0f, 0f, inRect.width, 34f), "UD_ShopTitle".Translate());
                Text.Font = GameFont.Small;

                float y = 44f;
                Widgets.Label(new Rect(0f, y, inRect.width, 58f), "UD_ShopDelivery".Translate());
                y += 66f;
                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    "UD_ShopSilver".Translate(ShopPurchase.CountHomeSilver(console.Map)));

                y += 36f;
                float width = (inRect.width - 12f) / 2f;
                if (Widgets.ButtonText(new Rect(0f, y, width, 40f), "UD_ShopPlastic".Translate()))
                {
                    view = ShopView.Plastics;
                }
                bool keysAvailable = ShopPurchase.KeyOfferAvailable;
                if (Widgets.ButtonText(new Rect(width + 12f, y, width, 40f),
                        "UD_ShopKeys".Translate(), active: keysAvailable) && keysAvailable)
                {
                    view = ShopView.Keys;
                }
                if (!keysAvailable)
                {
                    Widgets.Label(new Rect(width + 12f, y + 44f, width, 24f),
                        "UD_ShopMissingKey".Translate());
                }

                if (ShowsRecycleEntry)
                {
                    float recycleY = y + 52f;
                    bool isRegistered = LifeSupportRecycling.IsMapRegistered(console.Map);
                    string buttonLabel = isRegistered
                        ? "UD_RecycleButtonRegistered".Translate()
                        : "UD_RecycleButton".Translate();
                    if (Widgets.ButtonText(new Rect(0f, recycleY, inRect.width, 40f), buttonLabel, active: !isRegistered)
                        && !isRegistered)
                    {
                        view = ShopView.LifeSupportRecycle;
                    }
                    if (isRegistered)
                    {
                        Widgets.Label(new Rect(0f, recycleY + 44f, inRect.width, 44f),
                            "UD_RecycleRegisteredHint".Translate());
                    }
                }

                Rect codexRect = new Rect(0f, inRect.height - 40f, 220f, 36f);
                if (Widgets.ButtonText(codexRect, "UD_Codex_OpenFromShop".Translate()))
                {
                    Find.WindowStack.Add(new Dialog_Codex());
                }
                TooltipHandler.TipRegion(codexRect, "UD_Codex_OpenFromShopTip".Translate());

                DrawCloseButton(inRect);
            }

            private void DrawLifeSupportRecycle(Rect inRect)
            {
                Text.Font = GameFont.Medium;
                Widgets.Label(new Rect(0f, 0f, inRect.width, 34f), "UD_RecycleTitle".Translate());
                Text.Font = GameFont.Small;

                Widgets.Label(new Rect(0f, 48f, inRect.width, 160f), "UD_RecycleBody".Translate());

                bool isRegistered = LifeSupportRecycling.IsMapRegistered(console.Map);
                float buttonY = inRect.height - 40f;
                if (Widgets.ButtonText(new Rect(inRect.width - 300f, buttonY, 140f, 36f),
                        "UD_RecycleConfirm".Translate(), active: !isRegistered) && !isRegistered)
                {
                    ConfirmRecycle();
                }
                if (Widgets.ButtonText(new Rect(inRect.width - 148f, buttonY, 140f, 36f),
                        "UD_RecycleDefer".Translate()))
                {
                    DeferRecycle();
                }
            }

            internal void ConfirmRecycle()
            {
                if (!ShopPurchase.IsContextValid(console, actor))
                {
                    Messages.Message("UD_ShopUnavailable".Translate(), new LookTargets((Thing)actor ?? console),
                        MessageTypeDefOf.RejectInput, historical: false);
                    Close();
                    return;
                }
                if (LifeSupportRecycling.TryRegisterMap(console.Map, out RecycleRegisterFailure failure))
                {
                    Messages.Message("UD_RecycleRegisteredMsg".Translate(), new LookTargets((Thing)actor ?? console),
                        MessageTypeDefOf.PositiveEvent, historical: false);
                    view = ShopView.Main;
                    return;
                }
                string messageKey = failure == RecycleRegisterFailure.AlreadyRegistered
                    ? "UD_RecycleAlreadyRegistered"
                    : failure == RecycleRegisterFailure.NoEligibleUnits
                        ? "UD_RecycleNoEligibleUnits"
                        : "UD_ShopUnavailable";
                Messages.Message(messageKey.Translate(), new LookTargets((Thing)actor ?? console),
                    MessageTypeDefOf.RejectInput, historical: false);
                view = ShopView.Main;
            }

            internal void DeferRecycle()
            {
                view = ShopView.Main;
            }

            private void DrawPlastics(Rect inRect)
            {
                DrawQuantityTitle(inRect);
                float y = 44f;
                int granules = PlasticGranules();
                int sheets = PlasticSheets();
                ShopPurchase.TryQuote(granules, sheets, 0, out ShopQuote quote, out ShopPurchaseFailure failure);

                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    ShopPurchase.GranuleDef.LabelCap + "  " + granules.ToString());
                float granuleValue = granuleSlider;
                Widgets.HorizontalSlider(new Rect(0f, y + 24f, inRect.width, 22f),
                    ref granuleValue, new FloatRange(ShopPurchase.PlasticMin, ShopPurchase.PlasticMax), null,
                    ShopPurchase.PlasticStep);
                granuleSlider = granuleValue;
                y += 58f;

                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    ShopPurchase.SheetDef.LabelCap + "  " + sheets.ToString());
                float sheetValue = sheetSlider;
                Widgets.HorizontalSlider(new Rect(0f, y + 24f, inRect.width, 22f),
                    ref sheetValue, new FloatRange(ShopPurchase.PlasticMin, ShopPurchase.PlasticMax), null,
                    ShopPurchase.PlasticStep);
                sheetSlider = sheetValue;
                y += 58f;

                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    "UD_ShopUnitPrice".Translate(FormatPrice(quote.GranuleUnitPrice)));
                Widgets.Label(new Rect(0f, y + 24f, inRect.width, 24f),
                    "UD_ShopUnitPrice".Translate(FormatPrice(quote.SheetUnitPrice)));
                y += 56f;

                DrawTotals(inRect, y, quote.Total, failure);
                DrawPurchaseButtons(inRect, BuyPlastic, failure, quote.Total);
            }

            private void DrawKeys(Rect inRect)
            {
                DrawQuantityTitle(inRect);
                float y = 44f;
                int keys = KeyCount();
                ShopPurchase.TryQuote(0, 0, keys, out ShopQuote quote, out ShopPurchaseFailure failure);

                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    ShopPurchase.KeyDef.LabelCap + "  " + keys.ToString());
                float keyValue = keySlider;
                Widgets.HorizontalSlider(new Rect(0f, y + 24f, inRect.width, 22f),
                    ref keyValue, new FloatRange(ShopPurchase.KeyMin, ShopPurchase.KeyMax), null,
                    ShopPurchase.KeyStep);
                keySlider = keyValue;
                y += 58f;

                Widgets.Label(new Rect(0f, y, inRect.width, 24f),
                    "UD_ShopUnitPrice".Translate(FormatPrice(quote.KeyUnitPrice)));
                y += 32f;

                DrawTotals(inRect, y, quote.Total, failure);
                DrawPurchaseButtons(inRect, BuyKeys, failure, quote.Total);
            }

            private void DrawQuantityTitle(Rect inRect)
            {
                Text.Font = GameFont.Medium;
                Widgets.Label(new Rect(0f, 0f, inRect.width, 34f), "UD_ShopQuantity".Translate());
                Text.Font = GameFont.Small;
                if (Widgets.ButtonText(new Rect(0f, inRect.height - 40f, 120f, 36f), "Back".Translate()))
                {
                    view = ShopView.Main;
                }
            }

            private void DrawTotals(Rect inRect, float y, int total, ShopPurchaseFailure failure)
            {
                Widgets.Label(new Rect(0f, y, inRect.width, 24f), "UD_ShopTotal".Translate(total));
                Widgets.Label(new Rect(0f, y + 24f, inRect.width, 24f),
                    "UD_ShopSilver".Translate(ShopPurchase.CountHomeSilver(console.Map)));
                if (failure == ShopPurchaseFailure.InvalidPrice)
                {
                    Widgets.Label(new Rect(0f, y + 48f, inRect.width, 24f),
                        "UD_ShopInvalidPrice".Translate());
                }
            }

            private void DrawPurchaseButtons(Rect inRect, Action buy, ShopPurchaseFailure failure, int total)
            {
                bool canBuy = CanPurchase(failure, total);
                float y = inRect.height - 40f;
                if (Widgets.ButtonText(new Rect(inRect.width - 300f, y, 140f, 36f),
                        "UD_ShopBuy".Translate(), active: canBuy) && canBuy)
                {
                    buy();
                }
                if (Widgets.ButtonText(new Rect(inRect.width - 148f, y, 140f, 36f),
                        "UD_ShopClose".Translate()))
                {
                    Close();
                }
            }

            private void DrawCloseButton(Rect inRect)
            {
                if (Widgets.ButtonText(new Rect(inRect.width - 148f, inRect.height - 40f, 140f, 36f),
                        "UD_ShopClose".Translate()))
                {
                    Close();
                }
            }

            private bool CanPurchase(ShopPurchaseFailure quoteFailure, int total)
            {
                if (purchaseStarted || quoteFailure != ShopPurchaseFailure.None)
                {
                    return false;
                }
                if (!ShopPurchase.IsContextValid(console, actor))
                {
                    return false;
                }
                return total > 0 && ShopPurchase.CountHomeSilver(console.Map) >= total;
            }

            private int PlasticGranules()
            {
                return Mathf.Clamp(Mathf.RoundToInt(granuleSlider / ShopPurchase.PlasticStep)
                    * ShopPurchase.PlasticStep, ShopPurchase.PlasticMin, ShopPurchase.PlasticMax);
            }

            private int PlasticSheets()
            {
                return Mathf.Clamp(Mathf.RoundToInt(sheetSlider / ShopPurchase.PlasticStep)
                    * ShopPurchase.PlasticStep, ShopPurchase.PlasticMin, ShopPurchase.PlasticMax);
            }

            private int KeyCount()
            {
                return Mathf.Clamp(Mathf.RoundToInt(keySlider), ShopPurchase.KeyMin, ShopPurchase.KeyMax);
            }

            private void BuyPlastic()
            {
                TryBuy(PlasticGranules(), PlasticSheets(), 0);
            }

            private void BuyKeys()
            {
                TryBuy(0, 0, KeyCount());
            }

            private void TryBuy(int granules, int sheets, int keys)
            {
                if (purchaseStarted)
                {
                    return;
                }
                purchaseStarted = true;
                ShopPurchase.TryQuote(granules, sheets, keys, out ShopQuote quote, out _);
                bool success = ShopPurchase.TryPurchase(console, actor, granules, sheets, keys,
                    out ShopPurchaseFailure failure, out int charged);
                if (success)
                {
                    Messages.Message("UD_ShopPurchased".Translate(charged), new LookTargets((Thing)actor ?? console),
                        MessageTypeDefOf.PositiveEvent, historical: false);
                    Close();
                    return;
                }
                // Every non-success return is guaranteed to precede the first map mutation.
                purchaseStarted = false;
                Messages.Message(FailureMessage(failure, quote.Total), new LookTargets((Thing)actor ?? console),
                    MessageTypeDefOf.RejectInput, historical: false);
            }

            private static string FormatPrice(decimal price)
            {
                return price.ToString(System.Globalization.CultureInfo.InvariantCulture);
            }
        }
    }
}

using RimWorld;
using Verse;

namespace AyameICCT
{
    public sealed class MainButtonWorker_OpenCodex : MainButtonWorker
    {
        public override void Activate()
        {
            Dialog_Codex existing = Find.WindowStack.WindowOfType<Dialog_Codex>();
            if (existing != null)
            {
                existing.Close();
                return;
            }
            Find.WindowStack.Add(new Dialog_Codex());
        }
    }
}

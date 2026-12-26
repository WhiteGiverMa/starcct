using RimWorld;
using Verse;

namespace AyameICCT;

// CarryingCapacity already includes StatPart_BodySize. The cargo module has a fixed
// rating, independent of the small chassis, but damage to manipulation still matters.
public sealed class StatPart_RoboDogCargo : StatPart
{
    private static float Factor(StatRequest req) => req.Def is ThingDef { defName: "AyameICCT_Mech_RoboDog" } dog
        ? 1f / dog.race.baseBodySize : 1f;

    public override void TransformValue(StatRequest req, ref float val) => val *= Factor(req);

    public override string ExplanationPart(StatRequest req) => Factor(req) == 1f
        ? null : "ICCT_CargoModule".Translate(Factor(req).ToStringPercent());
}

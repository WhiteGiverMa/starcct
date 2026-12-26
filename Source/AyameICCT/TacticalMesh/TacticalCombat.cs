using RimWorld;
using Verse;
using Verse.AI;

namespace AyameICCT;

public sealed class JobGiver_TacticalCombat : ThinkNode_JobGiver
{
    private const float Leash = 18f;

    protected override Job TryGiveJob(Pawn pawn)
    {
        MechanitorControlGroup group = pawn.GetMechControlGroup();
        if (group == null || pawn.Drafted || pawn.InMentalState) return null;
        bool assault = group.WorkMode.defName == "AyameICCT_Assault";
        bool escort = group.WorkMode == MechWorkModeDefOf.Escort &&
            GameComponent_TacticalMesh.IsController(group.Tracker.Pawn);
        if (!assault && !escort && group.WorkMode.defName != "AyameICCT_Overwatch") return null;

        IntVec3 origin = pawn.Position;
        IntVec3 anchor = assault ? origin : GameComponent_TacticalMesh.Mesh.Anchor(pawn, group, escort);
        Verb verb = pawn.CurrentEffectiveVerb;
        bool ranged = verb != null && !verb.verbProps.IsMeleeAttack;
        float range = ranged ? verb.EffectiveRange : 1.5f;
        float kite = assault ? 5.5f : 6f;
        Thing nearest = null, close = null;
        float best = float.MaxValue, closest = kite * kite;
        bool canFire = false;
        foreach (IAttackTarget candidate in pawn.Map.attackTargetsCache.GetPotentialTargetsFor(pawn))
        {
            Thing t = candidate.Thing;
            if (!t.Spawned || t.Map != pawn.Map || !t.HostileTo(pawn) || t.Position.Fogged(pawn.Map) ||
                candidate.ThreatDisabled(pawn) || !GenHostility.IsActiveThreatTo(candidate, pawn.Faction)) continue;
            int distance = origin.DistanceToSquared(t.Position);
            if (ranged && distance < closest && t is Pawn && GenSight.LineOfSight(origin, t.Position, pawn.Map))
            {
                close = t;
                closest = distance;
            }
            if (ranged && !canFire && distance <= (range + 2f) * (range + 2f) && verb.CanHitTarget(t)) canFire = true;
            if (canFire || distance >= best || (!assault && !anchor.InHorDistOf(t.Position, Leash + (ranged ? range : 0f))))
                continue;
            if (!pawn.CanReach(t, PathEndMode.Touch, Danger.Deadly)) continue;
            nearest = t;
            best = distance;
        }

        if (!assault && !origin.InHorDistOf(anchor, Leash)) return ReturnTo(pawn, anchor);
        if (close != null)
        {
            IntVec3 back = Retreat(pawn, close, anchor, assault);
            if (back.IsValid) return Move(back, 35, true);
        }
        if (canFire) return Hold();
        if (nearest == null)
        {
            if (assault) return null;
            return !origin.InHorDistOf(anchor, escort ? 4f : 3f)
                ? ReturnTo(pawn, anchor)
                : JobMaker.MakeJob(JobDefOf.Wait_Wander, 90, checkOverrideOnExpiry: true);
        }
        if (!ranged)
            return JobMaker.MakeJob(JobDefOf.AttackMelee, nearest, 45, checkOverrideOnExpiry: true);

        // Put the destination at standoff distance when a firing line exists. Recheck while rounding walls.
        float stop = range * (assault ? 0.85f : 0.88f);
        IntVec3 dest = IntVec3.Invalid;
        foreach (IntVec3 c in GenSight.PointsOnLineOfSight(origin, nearest.Position))
        {
            if (!assault && !c.InHorDistOf(anchor, Leash)) break;
            if (c == origin || !Clear(pawn, c)) continue;
            dest = c;
            if (c.InHorDistOf(nearest.Position, stop) && verb.CanHitTargetFrom(c, nearest)) break;
        }
        return dest.IsValid && pawn.CanReach(dest, PathEndMode.OnCell, Danger.Deadly) ? Move(dest, 45) : Hold();
    }

    private static bool Clear(Pawn p, IntVec3 c) => c.InBounds(p.Map) && c.Standable(p.Map) &&
        c.GetFirstPawn(p.Map) == null && !c.ContainsStaticFire(p.Map);

    private static bool Usable(Pawn p, IntVec3 c) => Clear(p, c) && p.CanReach(c, PathEndMode.OnCell, Danger.Deadly);

    private static IntVec3 Retreat(Pawn p, Thing threat, IntVec3 anchor, bool assault)
    {
        IntVec3 result = IntVec3.Invalid;
        float start = p.Position.DistanceTo(threat.Position), best = float.MinValue;
        foreach (var c in GenRadial.RadialCellsAround(p.Position, 3.5f, false))
        {
            float distance = c.DistanceTo(threat.Position);
            if (distance <= start || (!assault && !c.InHorDistOf(anchor, Leash)) || !Usable(p, c) ||
                !GenSight.LineOfSight(p.Position, c, p.Map) || !GenSight.LineOfSight(c, threat.Position, p.Map)) continue;
            float score = distance - (assault ? 0f : c.DistanceTo(anchor) * 0.4f);
            if (score <= best) continue;
            result = c;
            best = score;
        }
        return result;
    }

    private static Job ReturnTo(Pawn p, IntVec3 anchor)
    {
        foreach (var c in GenRadial.RadialCellsAround(anchor, 3, true))
            if (Usable(p, c)) return Move(c, 45);
        return Hold();
    }

    private static Job Hold() => JobMaker.MakeJob(JobDefOf.Wait_Combat, 40, checkOverrideOnExpiry: true);

    private static Job Move(IntVec3 cell, int duration, bool sprint = false)
    {
        Job job = JobMaker.MakeJob(JobDefOf.Goto, cell, duration, checkOverrideOnExpiry: true);
        job.locomotionUrgency = sprint ? LocomotionUrgency.Sprint : LocomotionUrgency.Jog;
        return job;
    }
}

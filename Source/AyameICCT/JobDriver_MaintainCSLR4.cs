using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace AyameICCT
{
    public sealed class JobDriver_MaintainCSLR4 : JobDriver
    {
        private const float WorkPerHitPoint = 10f;
        private float workUntilNextHitPoint;

        public override bool TryMakePreToilReservations(bool errorOnFailed)
        {
            return pawn.Reserve(job.targetA, job, 1, -1, null, errorOnFailed);
        }

        protected override IEnumerable<Toil> MakeNewToils()
        {
            this.FailOnDespawnedNullOrForbidden(TargetIndex.A);
            yield return Toils_Goto.GotoThing(TargetIndex.A, PathEndMode.Touch);
            Toil maintain = ToilMaker.MakeToil("MaintainCSLR4");
            maintain.initAction = () => workUntilNextHitPoint = WorkPerHitPoint;
            maintain.tickAction = () =>
            {
                Pawn actor = maintain.actor;
                Thing target = actor.CurJob.GetTarget(TargetIndex.A).Thing;
                if (target == null || target.HitPoints >= target.MaxHitPoints)
                {
                    actor.jobs.EndCurrentJob(JobCondition.Succeeded);
                    return;
                }
                actor.skills?.Learn(SkillDefOf.Crafting, 0.05f);
                actor.rotationTracker.FaceTarget(actor.CurJob.GetTarget(TargetIndex.A));
                float work = Mathf.Max(0.35f, actor.GetStatValue(StatDefOf.GeneralLaborSpeed)) * 1.7f;
                workUntilNextHitPoint -= work;
                if (workUntilNextHitPoint > 0f)
                {
                    return;
                }
                workUntilNextHitPoint += WorkPerHitPoint;
                target.HitPoints = Mathf.Min(target.HitPoints + 1, target.MaxHitPoints);
                target.TryGetComp<CompCSLR4>()?.ClearStatCaches();
                target.TryGetComp<CompPrecisionMachinery>()?.ClearStatCaches();
                if (target.HitPoints >= target.MaxHitPoints)
                {
                    actor.jobs.EndCurrentJob(JobCondition.Succeeded);
                }
            };
            maintain.FailOnCannotTouch(TargetIndex.A, PathEndMode.Touch);
            maintain.WithEffect(EffecterDefOf.ConstructMetal, TargetIndex.A);
            maintain.WithProgressBar(TargetIndex.A, () => TargetThingA == null
                ? 1f
                : TargetThingA.HitPoints / (float)TargetThingA.MaxHitPoints);
            maintain.defaultCompleteMode = ToilCompleteMode.Never;
            maintain.activeSkill = () => SkillDefOf.Crafting;
            maintain.handlingFacing = true;
            yield return maintain;
        }
    }
}

using System;
using System.Collections.Generic;
using System.Reflection;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace AyameICCT;

public enum MultiWeaponTargetMode
{
    Independent,
    CoaxialFollow
}

public interface IMultiWeaponSlotGizmoProvider
{
    IEnumerable<Gizmo> GetSlotGizmos(Pawn owner, SecondaryWeaponSlotState slot);
}

public sealed class SecondaryWeaponSlotDef
{
    public string slotId = "secondary";
    public ThingDef weaponDef;
    public MultiWeaponTargetMode targetMode = MultiWeaponTargetMode.Independent;
    public bool allowManualTarget = true;
    public bool allowAutoFire = true;
    public bool allowTargetLocations;
    public float maxFrontalHalfAngle = 180f;
    public int targetScanInterval = 15;
    public float idleAngleOffset;
}

public sealed class CompProperties_MultiWeapon : CompProperties
{
    public List<SecondaryWeaponSlotDef> slots = new();

    public CompProperties_MultiWeapon() => compClass = typeof(CompMultiWeapon);

    public override IEnumerable<StatDrawEntry> SpecialDisplayStats(StatRequest req)
    {
        foreach (StatDrawEntry entry in base.SpecialDisplayStats(req))
            yield return entry;

        if (slots == null || slots.Count == 0)
            yield break;

        var links = new List<Dialog_InfoCard.Hyperlink>(slots.Count);
        var names = new List<string>(slots.Count);
        for (int i = 0; i < slots.Count; i++)
        {
            ThingDef weaponDef = slots[i]?.weaponDef;
            if (weaponDef == null) continue;
            links.Add(new Dialog_InfoCard.Hyperlink(weaponDef));
            names.Add(weaponDef.LabelCap);
        }

        if (names.Count == 0)
            yield break;

        yield return new StatDrawEntry(
            StatCategoryDefOf.PawnCombat,
            "ICCT_MultiWeaponStat".Translate(),
            names.ToCommaList(),
            "ICCT_MultiWeaponStatDesc".Translate(names.ToCommaList()),
            4185,
            hyperlinks: links);
    }
}

public sealed class SecondaryWeaponSlotState : IExposable
{
    private static readonly MethodInfo MemberwiseCloneMethod =
        typeof(object).GetMethod("MemberwiseClone", BindingFlags.Instance | BindingFlags.NonPublic);

    public string slotId;
    public ThingWithComps weapon;
    public bool autoFire = true;
    public LocalTargetInfo manualTarget = LocalTargetInfo.Invalid;
    public int warmupTicksLeft;
    public int cooldownTicksLeft;

    // Transient runtime fields (rebuilt on spawn / load).
    internal bool isBursting;
    internal LocalTargetInfo currentTarget = LocalTargetInfo.Invalid;
    internal float currentAngle;
    internal bool hasAimAngle;
    private Verb clonedVerb;
    private int configuredWarmupTicks;
    private int burstGuardTicks;

    public Verb ActiveVerb => clonedVerb;
    public int ConfiguredWarmupTicks => configuredWarmupTicks;

    public void ExposeData()
    {
        Scribe_Values.Look(ref slotId, "slotId");
        Scribe_Deep.Look(ref weapon, "weapon");
        Scribe_Values.Look(ref autoFire, "autoFire", true);
        Scribe_TargetInfo.Look(ref manualTarget, "manualTarget", LocalTargetInfo.Invalid);
        Scribe_Values.Look(ref warmupTicksLeft, "warmupTicksLeft", 0);
        Scribe_Values.Look(ref cooldownTicksLeft, "cooldownTicksLeft", 0);
        if (Scribe.mode == LoadSaveMode.PostLoadInit)
        {
            isBursting = false;
            currentTarget = LocalTargetInfo.Invalid;
            clonedVerb = null;
            hasAimAngle = false;
            burstGuardTicks = 0;
        }
    }

    internal void ResetRuntimeAim()
    {
        warmupTicksLeft = 0;
        currentTarget = LocalTargetInfo.Invalid;
    }

    internal Verb EnsureVerb(Pawn pawn, SecondaryWeaponSlotDef def)
    {
        if (pawn == null || def?.weaponDef == null)
            return null;

        if (weapon == null || weapon.Destroyed)
        {
            weapon = (ThingWithComps)ThingMaker.MakeThing(def.weaponDef);
            clonedVerb = null;
        }

        CompEquippable eq = weapon.GetComp<CompEquippable>();
        if (eq == null)
            return null;

        Verb primary = eq.PrimaryVerb;
        if (primary == null)
            return null;

        if (clonedVerb != primary)
        {
            clonedVerb = primary;
            VerbProperties origProps = primary.verbProps;
            if (origProps != null)
            {
                configuredWarmupTicks = Mathf.Max(0, origProps.warmupTime.SecondsToTicks());
                if (origProps.warmupTime > 0f && MemberwiseCloneMethod != null)
                {
                    var clone = (VerbProperties)MemberwiseCloneMethod.Invoke(origProps, null);
                    clone.warmupTime = 0f;
                    primary.verbProps = clone;
                }
            }
        }

        if (primary.caster != pawn)
            primary.caster = pawn;

        return primary;
    }

    internal int GetCooldownTicks(Pawn pawn, Verb verb)
    {
        if (verb?.verbProps == null)
            return 60;
        float sec = verb.verbProps.AdjustedCooldown(verb, pawn);
        return Mathf.Max(1, sec.SecondsToTicks());
    }

    internal void Tick(Pawn pawn, SecondaryWeaponSlotDef def, int slotIndex)
    {
        Verb verb = EnsureVerb(pawn, def);
        if (verb == null)
            return;

        // Advance active burst shots first so multi-shot bursts complete cleanly.
        if (verb.state == VerbState.Bursting)
            verb.VerbTick();

        // Recover gracefully if Verb.Reset() (e.g., stun or map transfer) dropped castCompleteCallback.
        if (isBursting)
        {
            burstGuardTicks++;
            if (verb.state != VerbState.Bursting || burstGuardTicks > 600)
            {
                isBursting = false;
                burstGuardTicks = 0;
                verb.castCompleteCallback = null;
                if (cooldownTicksLeft <= 0)
                    cooldownTicksLeft = GetCooldownTicks(pawn, verb);
            }
        }

        if (!CanOperate(pawn))
        {
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
            return;
        }

        if (isBursting)
        {
            if (verb.CurrentTarget.IsValid)
                UpdateAimAngle(pawn, verb.CurrentTarget);
            return;
        }

        if (cooldownTicksLeft > 0)
        {
            cooldownTicksLeft--;
            ValidateManualTarget(pawn);
            return;
        }

        // Manual target takes priority over automatic scanning.
        if (manualTarget.IsValid)
        {
            if (!ValidateManualTarget(pawn))
            {
                warmupTicksLeft = 0;
                currentTarget = LocalTargetInfo.Invalid;
            }
            else if (verb.CanHitTarget(manualTarget))
            {
                AdvanceWarmupAndFire(pawn, def, verb, manualTarget, isManual: true);
                return;
            }
            else
            {
                warmupTicksLeft = 0;
                return;
            }
        }

        if (!autoFire)
        {
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
            return;
        }

        // Continue warming up on an existing valid auto target.
        if (warmupTicksLeft > 0 && currentTarget.IsValid)
        {
            if (IsValidAutoTarget(pawn, verb, def, currentTarget))
            {
                AdvanceWarmupAndFire(pawn, def, verb, currentTarget, isManual: false);
                return;
            }
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
        }

        int interval = Math.Max(1, def.targetScanInterval);
        if ((Find.TickManager.TicksGame + pawn.thingIDNumber + slotIndex * 7) % interval != 0)
            return;

        LocalTargetInfo found = FindAutoTarget(pawn, verb, def);
        if (found.IsValid)
            AdvanceWarmupAndFire(pawn, def, verb, found, isManual: false);
        else
            currentTarget = LocalTargetInfo.Invalid;
    }

    private void AdvanceWarmupAndFire(Pawn pawn, SecondaryWeaponSlotDef def, Verb verb, LocalTargetInfo target, bool isManual)
    {
        if (currentTarget != target)
        {
            currentTarget = target;
            warmupTicksLeft = configuredWarmupTicks;
        }

        UpdateAimAngle(pawn, target);

        if (warmupTicksLeft > 0)
        {
            warmupTicksLeft--;
            if (warmupTicksLeft > 0)
                return;
        }

        if (!verb.CanHitTarget(target))
        {
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
            return;
        }

        if (!isManual && WouldHitFriendlyWithExplosion(pawn, verb, target))
        {
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
            return;
        }

        verb.castCompleteCallback = () =>
        {
            isBursting = false;
            burstGuardTicks = 0;
            cooldownTicksLeft = GetCooldownTicks(pawn, verb);
        };

        bool started = verb.TryStartCastOn(
            target,
            surpriseAttack: false,
            canHitNonTargetPawns: true,
            preventFriendlyFire: !isManual,
            nonInterruptingSelfCast: true);

        if (started)
        {
            UpdateAimAngle(pawn, target);
            warmupTicksLeft = 0;
            if (verb.state == VerbState.Bursting)
            {
                isBursting = true;
                burstGuardTicks = 0;
            }
            else
            {
                isBursting = false;
                burstGuardTicks = 0;
                cooldownTicksLeft = GetCooldownTicks(pawn, verb);
            }
        }
        else
        {
            verb.castCompleteCallback = null;
            warmupTicksLeft = 0;
            currentTarget = LocalTargetInfo.Invalid;
        }
    }

    private bool ValidateManualTarget(Pawn pawn)
    {
        if (!manualTarget.IsValid)
            return false;
        if (manualTarget.HasThing)
        {
            Thing t = manualTarget.Thing;
            if (t == null || t.Destroyed || !t.Spawned || t.Map != pawn.Map || t is Pawn { Dead: true })
            {
                manualTarget = LocalTargetInfo.Invalid;
                return false;
            }
        }
        else if (!manualTarget.Cell.InBounds(pawn.Map))
        {
            manualTarget = LocalTargetInfo.Invalid;
            return false;
        }
        return true;
    }

    private void UpdateAimAngle(Pawn pawn, LocalTargetInfo target)
    {
        Vector3 dest = target.HasThing ? target.Thing.DrawPos : target.Cell.ToVector3Shifted();
        Vector3 delta = dest - pawn.DrawPos;
        if (delta.sqrMagnitude > 0.0001f)
        {
            currentAngle = delta.AngleFlat();
            hasAimAngle = true;
        }
    }

    private static bool CanOperate(Pawn pawn)
    {
        if (pawn == null || !pawn.Spawned || pawn.Dead || pawn.Downed || pawn.InMentalState)
            return false;
        if (pawn.Map == null || GameComponent_TacticalMesh.IsOffline(pawn))
            return false;
        if (pawn.stances?.stunner is { Stunned: true })
            return false;
        if (pawn.jobs?.curDriver is JobDriver_NewEnergyCharge or JobDriver_MechCharge)
            return false;
        return true;
    }

    private static LocalTargetInfo FindAutoTarget(Pawn pawn, Verb verb, SecondaryWeaponSlotDef def)
    {
        if (def.targetMode == MultiWeaponTargetMode.CoaxialFollow)
        {
            LocalTargetInfo primaryTarget = GetPrimaryTarget(pawn);
            if (primaryTarget.IsValid && IsValidAutoTarget(pawn, verb, def, primaryTarget, checkFrontalCone: false))
                return primaryTarget;
        }

        List<IAttackTarget> candidates = pawn.Map.attackTargetsCache.GetPotentialTargetsFor(pawn);
        if (candidates == null || candidates.Count == 0)
            return LocalTargetInfo.Invalid;

        float rangeSq = verb.EffectiveRange * verb.EffectiveRange;
        float minRangeSq = verb.verbProps.minRange * verb.verbProps.minRange;
        IntVec3 origin = pawn.Position;
        Thing best = null;
        float bestDistSq = float.MaxValue;
        bool checkCone = def.targetMode == MultiWeaponTargetMode.CoaxialFollow && def.maxFrontalHalfAngle < 179.9f;

        for (int i = 0; i < candidates.Count; i++)
        {
            IAttackTarget candidate = candidates[i];
            Thing t = candidate.Thing;
            if (t == null || !t.Spawned || t.Map != pawn.Map || !t.HostileTo(pawn))
                continue;
            if (t.Position.Fogged(pawn.Map) || candidate.ThreatDisabled(pawn))
                continue;
            if (!GenHostility.IsActiveThreatTo(candidate, pawn.Faction))
                continue;

            int distSq = origin.DistanceToSquared(t.Position);
            if (distSq > rangeSq || distSq < minRangeSq || distSq >= bestDistSq)
                continue;

            if (checkCone && !WithinFrontalCone(pawn, t.DrawPos, def.maxFrontalHalfAngle))
                continue;

            if (!verb.CanHitTarget(t))
                continue;

            if (WouldHitFriendlyWithExplosion(pawn, verb, t))
                continue;

            best = t;
            bestDistSq = distSq;
        }

        return best != null ? new LocalTargetInfo(best) : LocalTargetInfo.Invalid;
    }

    private static LocalTargetInfo GetPrimaryTarget(Pawn pawn)
    {
        if (pawn.stances?.curStance is Stance_Busy busy && busy.focusTarg.IsValid)
            return busy.focusTarg;

        if (pawn.CurJob != null && pawn.CurJob.targetA.IsValid && pawn.CurJob.targetA.HasThing)
        {
            Thing t = pawn.CurJob.targetA.Thing;
            if (t != null && t.Spawned && t.Map == pawn.Map && t.HostileTo(pawn))
                return pawn.CurJob.targetA;
        }

        return LocalTargetInfo.Invalid;
    }

    private static bool IsValidAutoTarget(Pawn pawn, Verb verb, SecondaryWeaponSlotDef def, LocalTargetInfo target, bool checkFrontalCone = false)
    {
        if (!target.IsValid)
            return false;

        if (target.HasThing)
        {
            Thing t = target.Thing;
            if (t == null || t.Destroyed || !t.Spawned || t.Map != pawn.Map || !t.HostileTo(pawn))
                return false;
            if (t.Position.Fogged(pawn.Map))
                return false;
            if (t is IAttackTarget at && (at.ThreatDisabled(pawn) || !GenHostility.IsActiveThreatTo(at, pawn.Faction)))
                return false;
            if (checkFrontalCone && def.maxFrontalHalfAngle < 179.9f && !WithinFrontalCone(pawn, t.DrawPos, def.maxFrontalHalfAngle))
                return false;
        }

        return verb.CanHitTarget(target) && !WouldHitFriendlyWithExplosion(pawn, verb, target);
    }

    private static bool WithinFrontalCone(Pawn pawn, Vector3 targetPos, float halfAngleDeg)
    {
        Vector3 delta = targetPos - pawn.DrawPos;
        if (delta.sqrMagnitude < 0.01f)
            return true;
        float angle = delta.AngleFlat();
        float diff = Mathf.Abs(Mathf.DeltaAngle(pawn.Rotation.AsAngle, angle));
        return diff <= halfAngleDeg;
    }

    private static bool WouldHitFriendlyWithExplosion(Pawn pawn, Verb verb, LocalTargetInfo target)
    {
        ThingDef projDef = (verb as Verb_LaunchProjectile)?.Projectile ?? verb.verbProps?.defaultProjectile;
        float radius = projDef?.projectile?.explosionRadius ?? 0f;
        if (radius <= 0f || pawn.Map == null)
            return false;

        // EMP grenades are safe around biological allies but still check allied mechs/pawns within blast radius.
        bool isEmp = projDef.projectile.damageDef == DamageDefOf.EMP;
        IntVec3 center = target.Cell;
        int cells = GenRadial.NumCellsInRadius(radius + 0.5f);
        for (int i = 0; i < cells; i++)
        {
            IntVec3 cell = center + GenRadial.RadialPattern[i];
            if (!cell.InBounds(pawn.Map))
                continue;
            List<Thing> things = cell.GetThingList(pawn.Map);
            for (int j = 0; j < things.Count; j++)
            {
                if (things[j] is not Pawn other || other.Dead || other.HostileTo(pawn))
                    continue;
                if (other.Faction != pawn.Faction && !other.Faction.AllyOrNeutralTo(pawn.Faction))
                    continue;
                if (isEmp && other.RaceProps is { IsFlesh: true })
                    continue;
                return true;
            }
        }
        return false;
    }
}

public sealed class CompMultiWeapon : ThingComp
{
    private List<SecondaryWeaponSlotState> slots = new();

    public CompProperties_MultiWeapon Props => (CompProperties_MultiWeapon)props;
    public IReadOnlyList<SecondaryWeaponSlotState> Slots => slots;

    public override void PostPostMake()
    {
        base.PostPostMake();
        EnsureSlots();
    }

    public override void PostSpawnSetup(bool respawningAfterLoad)
    {
        base.PostSpawnSetup(respawningAfterLoad);
        EnsureSlots();
    }

    public override void PostExposeData()
    {
        base.PostExposeData();
        Scribe_Collections.Look(ref slots, "multiWeaponSlots", LookMode.Deep);
        if (Scribe.mode == LoadSaveMode.PostLoadInit)
        {
            slots ??= new List<SecondaryWeaponSlotState>();
            EnsureSlots();
        }
    }

    private void EnsureSlots()
    {
        if (Props?.slots == null || parent is not Pawn pawn)
            return;

        slots ??= new List<SecondaryWeaponSlotState>();
        for (int i = 0; i < Props.slots.Count; i++)
        {
            SecondaryWeaponSlotDef def = Props.slots[i];
            if (def == null) continue;
            SecondaryWeaponSlotState state = GetSlot(def.slotId);
            if (state == null)
            {
                state = new SecondaryWeaponSlotState
                {
                    slotId = def.slotId,
                    autoFire = def.allowAutoFire
                };
                slots.Add(state);
            }
            state.EnsureVerb(pawn, def);
        }
    }

    public SecondaryWeaponSlotState GetSlot(string slotId)
    {
        if (slots == null || string.IsNullOrEmpty(slotId))
            return null;
        for (int i = 0; i < slots.Count; i++)
        {
            if (slots[i]?.slotId == slotId)
                return slots[i];
        }
        return null;
    }

    public SecondaryWeaponSlotDef GetSlotDef(string slotId)
    {
        if (Props?.slots == null || string.IsNullOrEmpty(slotId))
            return null;
        for (int i = 0; i < Props.slots.Count; i++)
        {
            if (Props.slots[i]?.slotId == slotId)
                return Props.slots[i];
        }
        return null;
    }

    public override void CompTick()
    {
        base.CompTick();
        if (parent is not Pawn pawn || Props?.slots == null)
            return;

        if (slots.Count < Props.slots.Count)
            EnsureSlots();

        for (int i = 0; i < Props.slots.Count; i++)
        {
            SecondaryWeaponSlotDef def = Props.slots[i];
            if (def == null) continue;
            SecondaryWeaponSlotState state = GetSlot(def.slotId);
            state?.Tick(pawn, def, i);
        }
    }

    public override IEnumerable<Gizmo> CompGetGizmosExtra()
    {
        if (parent is not Pawn pawn || pawn.Faction != Faction.OfPlayer || pawn.Dead || !pawn.Spawned)
            yield break;

        if (Props?.slots == null)
            yield break;

        bool offline = GameComponent_TacticalMesh.IsOffline(pawn);

        for (int i = 0; i < Props.slots.Count; i++)
        {
            SecondaryWeaponSlotDef def = Props.slots[i];
            if (def == null) continue;
            SecondaryWeaponSlotState state = GetSlot(def.slotId);
            if (state == null) continue;
            Verb verb = state.EnsureVerb(pawn, def);
            if (state.weapon == null) continue;

            if (state.weapon.AllComps != null)
            {
                for (int c = 0; c < state.weapon.AllComps.Count; c++)
                {
                    if (state.weapon.AllComps[c] is IMultiWeaponSlotGizmoProvider provider)
                    {
                        foreach (Gizmo g in provider.GetSlotGizmos(pawn, state))
                        {
                            if (offline && g is Command cmd)
                                cmd.Disable("ICCT_OverCapacity".Translate());
                            yield return g;
                        }
                    }
                }
            }

            string weaponLabel = state.weapon.def.LabelCap;
            Texture2D weaponIcon = state.weapon.def.uiIcon ?? BaseContent.BadTex;

            if (def.allowAutoFire)
            {
                var autoToggle = new Command_Toggle
                {
                    defaultLabel = "ICCT_SecondaryAutoFire".Translate(weaponLabel),
                    defaultDesc = "ICCT_SecondaryAutoFireDesc".Translate(weaponLabel),
                    icon = weaponIcon,
                    groupKey = 814500 + i * 10,
                    isActive = () => state.autoFire,
                    toggleAction = () =>
                    {
                        state.autoFire = !state.autoFire;
                        if (!state.autoFire && !state.manualTarget.IsValid)
                            state.ResetRuntimeAim();
                    }
                };
                if (offline)
                    autoToggle.Disable("ICCT_OverCapacity".Translate());
                yield return autoToggle;
            }

            if (def.allowManualTarget && verb != null)
            {
                if (state.manualTarget.IsValid)
                {
                    var clearCmd = new Command_Action
                    {
                        defaultLabel = "ICCT_SecondaryClearTarget".Translate(weaponLabel),
                        defaultDesc = "ICCT_SecondaryClearTargetDesc".Translate(weaponLabel),
                        icon = TexCommand.CannotShoot,
                        groupKey = 814505 + i * 10,
                        action = () =>
                        {
                            state.manualTarget = LocalTargetInfo.Invalid;
                            state.ResetRuntimeAim();
                        }
                    };
                    yield return clearCmd;
                }
                else
                {
                    var targetCmd = new Command_Action
                    {
                        defaultLabel = "ICCT_SecondaryTarget".Translate(weaponLabel),
                        defaultDesc = "ICCT_SecondaryTargetDesc".Translate(weaponLabel),
                        icon = TexCommand.Attack,
                        groupKey = 814505 + i * 10,
                        onHover = () =>
                        {
                            if (pawn.Spawned)
                            {
                                GenDraw.DrawRadiusRing(pawn.Position, verb.EffectiveRange);
                                if (verb.verbProps.minRange > 0f)
                                    GenDraw.DrawRadiusRing(pawn.Position, verb.verbProps.minRange);
                            }
                        },
                        action = () =>
                        {
                            var parms = new TargetingParameters
                            {
                                canTargetPawns = true,
                                canTargetBuildings = true,
                                canTargetLocations = def.allowTargetLocations,
                                canTargetItems = false
                            };
                            Find.Targeter.BeginTargeting(parms, target =>
                            {
                                state.manualTarget = target;
                                state.ResetRuntimeAim();
                            }, pawn, null, weaponIcon);
                        }
                    };
                    if (offline)
                        targetCmd.Disable("ICCT_OverCapacity".Translate());
                    yield return targetCmd;
                }
            }
        }
    }

    public override void PostDrawExtraSelectionOverlays()
    {
        base.PostDrawExtraSelectionOverlays();
        if (parent is not Pawn pawn || !pawn.Spawned || slots == null)
            return;

        for (int i = 0; i < slots.Count; i++)
        {
            SecondaryWeaponSlotState state = slots[i];
            if (state != null && state.manualTarget.IsValid)
            {
                Vector3 dest = state.manualTarget.HasThing
                    ? state.manualTarget.Thing.DrawPos
                    : state.manualTarget.Cell.ToVector3Shifted();
                GenDraw.DrawLineBetween(pawn.DrawPos, dest, SimpleColor.Red);
            }
        }
    }
}

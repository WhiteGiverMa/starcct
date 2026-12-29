using System;
using System.Collections.Generic;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;

namespace AyameICCT;

public sealed class CompProperties_TacticalBandNode : CompProperties
{
    public int bandwidth = 2;
    public int maxBufferTicks = GenDate.TicksPerDay;
    public int chargeRatePerTick = 2;
    public int drainRatePerTick = 1;
    public float idlePowerConsumption = 120f;
    public float chargePowerConsumption = 200f;
    public bool drawBufferBar;

    public CompProperties_TacticalBandNode()
    {
        compClass = typeof(CompTacticalBandNode);
    }
}

public sealed class CompTacticalBandNode : ThingComp
{
    private static Material barFilledMat;
    private static Material barBackupMat;
    private static Material barUnfilledMat;

    private CompPowerTrader powerComp;
    private CompFlickable flickComp;
    private CompBreakdownable breakdownComp;
    private int bufferTicks;
    private bool lastActive;

    public CompProperties_TacticalBandNode Props => (CompProperties_TacticalBandNode)props;
    public int Bandwidth => Props.bandwidth;
    public float BufferPercent => Props.maxBufferTicks > 0 ? Mathf.Clamp01((float)bufferTicks / Props.maxBufferTicks) : 0f;

    private bool SwitchAndIntact =>
        parent.Spawned && parent.Faction == Faction.OfPlayer
        && (flickComp == null || flickComp.SwitchIsOn)
        && (breakdownComp == null || !breakdownComp.BrokenDown);

    private bool ElectricityDisabled =>
        parent.Map?.gameConditionManager?.ElectricityDisabled(parent.Map) == true;

    public bool GridPowered =>
        SwitchAndIntact && !ElectricityDisabled && powerComp is { PowerOn: true };

    public bool RunningOnBattery =>
        SwitchAndIntact && !GridPowered && bufferTicks > 0;

    public bool Active => GridPowered || RunningOnBattery;



    public override void PostSpawnSetup(bool respawningAfterLoad)
    {
        base.PostSpawnSetup(respawningAfterLoad);
        powerComp = parent.GetComp<CompPowerTrader>();
        flickComp = parent.GetComp<CompFlickable>();
        breakdownComp = parent.GetComp<CompBreakdownable>();
        bufferTicks = Math.Clamp(bufferTicks, 0, Math.Max(0, Props.maxBufferTicks));
        UpdatePowerOutput();
        lastActive = Active;
        GameComponent_TacticalMesh.Mesh?.Invalidate();
    }

    public override void PostDeSpawn(Map map, DestroyMode mode = DestroyMode.Vanish)
    {
        lastActive = false;
        GameComponent_TacticalMesh.Mesh?.Invalidate();
        base.PostDeSpawn(map, mode);
    }

    public override void PostExposeData()
    {
        base.PostExposeData();
        Scribe_Values.Look(ref bufferTicks, "bufferTicks", 0);
    }

    public override void ReceiveCompSignal(string signal)
    {
        UpdatePowerOutput();
        lastActive = Active;
        GameComponent_TacticalMesh.Mesh?.Invalidate();
    }

    public override void CompTick()
    {
        if (!parent.Spawned) return;

        if (GridPowered)
        {
            if (bufferTicks < Props.maxBufferTicks)
                bufferTicks = Math.Min(Props.maxBufferTicks, bufferTicks + Props.chargeRatePerTick);
        }
        else if (SwitchAndIntact && bufferTicks > 0)
        {
            bufferTicks = Math.Max(0, bufferTicks - Props.drainRatePerTick);
        }

        UpdatePowerOutput();

        bool activeNow = Active;
        if (activeNow != lastActive)
        {
            lastActive = activeNow;
            GameComponent_TacticalMesh.Mesh?.Invalidate();
        }
    }

    private void UpdatePowerOutput()
    {
        if (powerComp == null) return;
        // Zero draw while switched off, broken down, or riding through a solar flare on internal battery
        // (suppresses the power-outage overlay during flares without tricking an unpowered non-flare PowerNet
        // into turning a 0W trader on and then hitting a negative stored-energy tick).
        if (!SwitchAndIntact || (ElectricityDisabled && bufferTicks > 0))
        {
            powerComp.PowerOutput = 0f;
            return;
        }
        float desired = bufferTicks < Props.maxBufferTicks
            ? -Props.chargePowerConsumption
            : -Props.idlePowerConsumption;
        if (Mathf.Approximately(powerComp.PowerOutput, desired)) return;
        if (powerComp.PowerOn && desired < powerComp.PowerOutput)
            powerComp.PowerOn = false;
        powerComp.PowerOutput = desired;
    }

    public override void PostDraw()
    {
        if (!Props.drawBufferBar || !parent.Spawned) return;
        barFilledMat ??= SolidColorMaterials.SimpleSolidColorMaterial(new Color(0.28f, 0.82f, 0.92f));
        barBackupMat ??= SolidColorMaterials.SimpleSolidColorMaterial(new Color(0.95f, 0.72f, 0.22f));
        barUnfilledMat ??= SolidColorMaterials.SimpleSolidColorMaterial(new Color(0.14f, 0.16f, 0.18f));

        Vector3 center = parent.DrawPos;
        center.y += 0.04f;
        center.z -= 0.36f;
        GenDraw.DrawFillableBar(new GenDraw.FillableBarRequest
        {
            center = center,
            size = new Vector2(0.58f, 0.08f),
            fillPercent = BufferPercent,
            filledMat = RunningOnBattery ? barBackupMat : barFilledMat,
            unfilledMat = barUnfilledMat,
            margin = 0.04f,
            rotation = Rot4.North
        });
    }

    public override string CompInspectStringExtra()
    {
        string state;
        if (GridPowered)
            state = (bufferTicks < Props.maxBufferTicks ? "ICCT_BandNodeCharging" : "ICCT_BandNodeReady").Translate();
        else if (RunningOnBattery)
            state = "ICCT_BandNodeBatteryMode".Translate();
        else
            state = "ICCT_BandNodeOffline".Translate();

        int pct = Mathf.RoundToInt(BufferPercent * 100f);
        float hours = (float)bufferTicks / GenDate.TicksPerHour;
        int seconds = Mathf.CeilToInt(bufferTicks / 60f);

        string nodeLine = "ICCT_BandNodeStatus".Translate(Active ? Bandwidth : 0, state);
        string bufferLine = "ICCT_BandNodeBuffer".Translate(pct, hours.ToString("F1"), seconds);
        if (parent.Faction != Faction.OfPlayer)
            return nodeLine + "\n" + bufferLine;

        return nodeLine + "\n" + bufferLine + "\n" + GameComponent_TacticalMesh.Mesh.Summary;
    }

    public override IEnumerable<Gizmo> CompGetGizmosExtra() =>
        parent.Faction == Faction.OfPlayer
            ? GameComponent_TacticalMesh.Mesh.Controls()
            : Enumerable.Empty<Gizmo>();
}

# CS/LR4 狙击步枪离线回归

## 入口

```powershell
pwsh -NoProfile -File Tools/CSLR4/run-qa.ps1
```

脚本先以 `Release -warnaserror` 构建 `Assemblies/AyameICCT.dll`，再运行 CS/LR4 的真实 RimWorld 1.7.5021 DLL 离线回归和 9 项 PNG 检查。当前独立结果为 **205 项通过（196 项 C#＋9 项贴图）**。临时项目、DLL 副本、Scribe 片段与日志均写入：

`C:\Users\A1337\AppData\Local\Temp\opencode\starcct-cslr4-20261201\qa`

### 历史基线衔接

默认入口会先寻找 `Tools/Plasteel/run-qa.ps1` 所配置的历史项目：

`C:\Users\A1337\AppData\Local\Temp\opencode\starcct-holosignboard-20261111\qa\QA.csproj`

项目存在时，入口运行完整 **1,912** 项基线，逐条比较其顺序和文本，再以 `BASELINE_QA` 编译常量把 `CSLR4.cs` 追加到同一 `Program`。临时 Plasteel 副本只更新新增的 Muzzle Flash `loadAfter` 期望，**不会修改原 Plasteel 文件，也不会改变任何基线 PASS 文本**。

本机当前临时目录只剩 `bin/`、`obj/`，上述源项目及日志已经不存在，因此无法诚实复跑那 1,912 项。入口对此给出明确警告并回退到独立套件；独立总数**不包含、也不冒充历史基线**。恢复源项目后，同一命令会自动执行完整链式回归。也可显式使用：

```powershell
pwsh -NoProfile -File Tools/CSLR4/run-qa.ps1 -Standalone
```

## 覆盖范围

- 武器、弹丸、材料、研究、近战工具、标签、图形、声音和 `WorkToMake=75000`（原生显示 `1250`）的 XML 与实际继承／交叉引用。
- 侦察／精确模式数值、同一 primary verb、运行时射程与瞄准倍率、StatPart 幂等注入和缓存可变性重算。
- 模式偏移在 `StatPart_Quality` 前执行；Masterwork/Legendary 精确基数、最终 `[0.01,1]`  clamp 与未 clamp 值并存。
- 1.7.5021 特别边界：非 immutable 的 `Thing.GetStatValue(stat, applyPostProcess: false)` 会丢失该参数。精益求精改用 `stat.Worker.GetValue(StatRequest.For(equipment), false)` 获取真正的未封顶精度，避免高品质溢出被吞掉。
- 真实 Harmony 挂载、gizmo 可见性／分组、42／225 tick 瞄准、切换取消当前武器瞄准、Scribe 字段往返。
- 精益求精插值、1/4 转化和 +5% 上限；`ShotReport` 全部原生命中率 getter、重复 readout，以及 Ideology 关闭、开启零偏移、+25%、−20% 时的独立黑暗与精益求精文本；非 CS/LR4 对照不变。
- 信息化火控共享网络：仅主手网络武器、同地图友好阵营、未倒地且持续瞄准同一目标的信息提供者计数；按提供者与目标距离处的武器精度从原版 89% 基线起算，单人 +5%、两人 +8%、三人及以上 +10% 封顶，并与精益求精在同一条 `ShotReport` 加成链和读数中共存。
- 精密设备耐久曲线（100／80／79／40／0 HP）、耐久在品质前生效、Info Card 模式／耐久／品质说明。
- 手动右键菜单的可用、禁用、不可达、已预约、操作能力、非玩家、未生成和满耐久分支；无 WorkGiverDef、零材料。
- 实际 `JobDriver_MaintainCSLR4` 两个 toil、预约、Crafting XP、50→100 HP 共 295 tick（100% GeneralLaborSpeed）、成功结束、进度条和 `ConstructMetal` 的 Spawn／Trigger／EffectTick 生命周期。
- Muzzle Flash 存在／缺失时原生 `PatchOperationFindMod` 行为，以及已有／缺失 `modExtensions` 两种结构。
- 中英文 DefInjected／Keyed 键与占位符一致性、中文原文完整性、README 受保护前缀、3 张既有 PNG 的尺寸／RGBA／黑底半透明边缘／SHA256。

## 隔离与未覆盖边界

只在临时输出目录的 `Assembly-CSharp.dll` 副本中清空 `ModsConfig`、`ModLister` 的配置扫描静态构造，绝不修改游戏 DLL、玩家配置或真实存档。QA 使用真实原生 StatWorker、Harmony、Verb、ShotReport、Scribe、FloatMenuOption、JobDriver 与 PatchOperation。完成 toil 时仅屏蔽后续自动找工作；合成 Pawn 以最小字段注册到合成地图，未模拟完整殖民地调度。

`ConstructMetal` 的原生音效与火花定义从 Core XML 核对；无头环境将其 children 置空以避免 Unity 音画资源，生产定义不修改。实际右键菜单绘制、gizmo 绘制、贴图在游戏内渲染、完整寻路／调度、真实音画、完整殖民地存读档与 Muzzle Flash 游戏内视觉位置仍需正常启动后浅测。正在运行的 RimWorld 不由本脚本启动、关闭或重启。

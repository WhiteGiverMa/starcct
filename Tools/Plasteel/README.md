# 玻璃钢合成离线回归

```powershell
pwsh -NoProfile -File Tools/Plasteel/run-qa.ps1
```

入口先运行 `Tools/Changfen/run-qa.ps1` 的全部 1,273 项检查，再追加 `Plasteel.cs`。最终逐行比较前 1,273 条 PASS，并用固定 SHA256 校验原 1,648 条 PASS 的顺序与文本。当前为 **1,912 项通过：1,273 项基线＋375 项玻璃钢检查＋264 项旧档检查**；壁挂招牌的两项 Python 像素回归也随基线运行。

## 本机引用

- RimWorld 1.7：`A:\SteamLibrary\steamapps\common\RimWorld\Assembly-CSharp.dll`、`UnityStubs.dll`、`Waylith.dll`。
- Harmony：工坊 `2009463077\1.7\Assemblies\0Harmony.dll`。
- Craftable Plasteel 1.6：工坊 `3227657835` 的实际 XML。
- DMS：工坊 `3819799478\1.7\Defs\Things_Building\DMS_Production.xml`。
- Fortified：工坊 `3498575851\1.7\Assemblies\Fortified.dll` 与 `0MultiplayerAPI.dll`。
- UFLI：工坊 `3651799915\1.7\Assemblies\UFRecipes.dll`。
- Milira：本机可用定义与程序集位于工坊 `3256974620\1.6`；核对并实例化 `Milira.Building_SunBlastFurnace`。
- 历史 QA 源项目：`C:\Users\A1337\AppData\Local\Temp\opencode\starcct-holosignboard-20261111\qa`，可用 `-BaselineQa` 指定其副本。

生成项目、DLL 副本、Scribe 片段和日志集中在 `C:\Users\A1337\AppData\Local\Temp\opencode\starcct-plasteel-20261115\qa`。`baseline.log` 保存独立基线结果，`plasteel.log` 保存追加后的完整结果。`-WorkDir` 只接受该轮临时根目录下的子目录。

## 验证内容

- 扫描 Core 与五个 DLC 的 124 个 Main 页研究节点，以游戏实际 140×50 卡片、190×100 坐标间距检查研究 `(8, 6.2)` 不重叠。
- 使用原生 XML 反序列化、MayRequire 与 PatchOperation，验证研究、全部三条配方、两种 Craftable 包名、可选 Milira 与 Biotech 开关。固定哈希校验原有 14 条塑料配方和 README 受保护前缀。
- 运行实际 `Fortified.ModExtension_RecipeInheritance.Allows` 和启动构造器，验证三条配方自动进入 `DMS_Furnace.AllRecipes`，包括多产物配方。
- 运行实际 `GenRecipe.MakeRecipeProducts`：常规与双倍效率输出均为合法堆叠；钢渣为两个独立实例。验证主产物图标、目标数量计数、容器计数及存储筛选；实际 `Comp_UFAutoOutput` 收纳后钢渣仍合法。
- 驱动原版完成 toil、真实 Milira 工作台、Fortified `Finish` 和 UFLI `Produce`／`TryProduceFreeCraft`。实际消费原料、保留全部产出，并检查技能经验字段保持不变。
- 在真实 `Map`、`PollutionGrid`、`Storyteller` 和 `CompDissolution` 上检查单次五包溶解、30 格污染、贴花与音效调用、泄露废料销毁、原有地面物品保留、不可污染地板回归、全满／无可污染格退化及工人回退定位。
- UFLI 使用未 Spawn、`Map == null` 的工人。正常投送中断时未完成账单不泄露；免材料流程空原料列表仍泄露，部分投送被 UFLI 计作完成时结算一次。
- 实际原版废料虫害组件读取 1.2% 基础概率和 120 tick 延时。QA 定向控制该随机返回值、预置原生同 tick 可行性缓存，分别验证失败分支和实际事件队列的成功分支；地图、位置与延时均保留。虫害实际生成由游戏调度器执行。
- 检查非基地地图五包好感待处理事件及无地图 Tile 的原生世界污染／好感队列；校验中英 DefInjected 与 Keyed 文本。
- 旧档修复：退役 Def 按名称与类型精确登记；在 `LoadingVars` 读取前成对移除旧研究字典项、旧账单和悬空工作台／半成品引用，新研究保持零进度。真实 `InitLoading → LoadingVars → ResolveAllCrossReferences → PostLoadInit → FinalizeLoading` 覆盖原模组启用／卸载、模组列表相同／改变、正常／退役当前研究及活动账单的 16 组组合，捕获的 `Log.Error`、`Log.Warning` 均为零。实际取消旧半成品返还 40 钢铁的原生 75%，正常账单和研究值保持一致。

隔离沿用历史套件：仅在临时游戏 DLL 副本中清空 `ModsConfig`、`ModLister` 的文件扫描初始化。原版生产、取料、溶解、污染扩散、好感通知与第三方生产入口保持原方法。完成 toil 的 QA 只关闭后续自动找工作；UFLI 测试建筑按原生字段注册到地图，跳过依赖 Unity 音频资源的 SpawnSetup。贴花数据与音效调用实际执行，音画显示、远距离搬运、完整存读档及虫害最终生成留待游戏内观察。

旧档片段只写入上述临时目录，真实存档保持不变。Waylith 在没有 UnityRuntime 时默认 `Application.isEditor=true`；旧档 QA 临时模拟玩家运行状态 `false`，由真实存档 meta 与当前模组列表驱动 `CheckSaveIdenticalToCurrentEnvironment()` 的两条路径，不替换兼容性判断或 Scribe 方法。取消材料测试的合成地图预置已初始化、无待重建区域状态。此轮为真实对象的 Scribe 片段加载，完整殖民地存档仍由游戏内复核。

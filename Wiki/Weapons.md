# 武器

[返回 Wiki 总目录](README.md) · [验证与升级边界](Changelog-And-Verification.md)

## CS/LR4 狙击步枪（2026-12-01）

新增 `AyameICCT_CSLR4_SniperRifle`（弹丸 `AyameICCT_CSLR4_Bullet`）：60 钢铁＋11 工业零部件＋320 食品级塑料粒＋10 化合燃料（无高级零部件），精准步枪研究、机械加工台 Crafting 7，工作量 1250（XML `WorkToMake=75000`）。弹丸伤害 24、穿甲 40%、抑止 1.5，重量 3.25 kg、耐久 100、远程冷却 1.3 s。

- **双模式共用一个 primary verb**：默认「侦察射击」精度 80%／85%／90%／80%、瞄准 0.7 s、射程 37；「精确射击」精度 80%／91%／92%／93%、瞄准 3.75 s、射程 52。装备己方小人时出现切换按钮，切换会取消本武器正在进行的瞄准，不能先用侦察瞄准再零代价切到精确射击；模式随物品 Scribe 保存。
- **精益求精**：按目标距离插值未封顶精度，超过 100% 的部分以 1/4 转为最终命中率加成，最多 +5%。模式偏移先于品质倍率，最终命中判定和悬浮读数共用同一加成；读数将纯黑暗战斗偏移与「精益求精」分行显示，不依赖 Ideology。
- **精密设备**：射击不额外耗耐久；耐久低于 80% 后精度线性下降，0% 时为 50%。选中己方小人右键地面受损步枪可零材料维护，使用 Crafting、ConstructMetal 火花与音效，满耐久自动完成；没有自动 WorkGiver。
- **软兼容**：安装 Muzzle Flash 时添加对应枪口火光参数，`About.xml` 仅软 `loadAfter`，不新增硬依赖。三张贴图路径为 `Things/Item/Equipment/WeaponRanged/CSLR4`、`UI/Icons/CSLR4_Mode_Scout`、`UI/Icons/CSLR4_Mode_Precision`。

中英文 DefInjected／Keyed 已同步。验证入口为 `pwsh -NoProfile -File Tools/CSLR4/run-qa.ps1`，详见 [CS/LR4 离线回归说明](../Tools/CSLR4/README.md)。当前独立真实 DLL 回归为 **205 项通过**（含原生 `ThingDef.ConfigErrors()` 校验），Debug／Release `-warnaserror` 均零警告、零错误；覆盖模式与存档、品质顺序、Ideology 开关及黑暗偏移、精度溢出读数、维护 toil 和 Muzzle Flash 补丁。历史 1,912 项基线的临时源项目在本机已缺失，入口明确警告并回退独立套件，**不宣称本轮复跑了那 1,912 项**；恢复源项目后同一入口会自动先验证其顺序和文本，再追加本套件。真实界面、音画与完整游戏内调度仍需正常启动后浅测。

本轮 14 个 CS/LR4 相关运行文件已非破坏性同步至 `Mods/starcct`，逐项 SHA256 与仓库一致；被替换文件备份在 `Temp/opencode/starcct-cslr4-20261201-backup`，运行中 DLL 使用同卷 `File.Replace`（旧映像另存 `A:/RimWorldBackups/starcct-cslr4-20261201/AyameICCT.dll`），未修改 `ModsConfig`、玩家设置或存档。部署 DLL SHA256 为 `EBAAC7246BDD4BB94EA0C527DB1FF1FD8EE1BBDFF561BC339E1A829830026B23`；未终止游戏进程，新内容于下次正常启动加载。

## 105 毫米「红炮」

105 毫米「红炮」的独立离线回归与 FFF／DMS 兼容选型记录在
[105 毫米「红炮」离线回归](../Tools/RedGun105mm/README.md)。

- 回归入口：`pwsh -NoProfile -File Tools/RedGun105mm/run-qa.ps1`。
- 工具文档当前记录：**283 项通过（247 项 C#＋36 项贴图）**。
- 覆盖范围包括 HEAT／HE 弹药、破甲后效、高爆、显式配方、装备条件、FFF／DMS 兼容、文化徽标与贴图。
- 第三方音频排除声明见 [LICENSE-ASSETS.md](../LICENSE-ASSETS.md) 与 [Sounds/SOURCES.md](../Sounds/SOURCES.md)。

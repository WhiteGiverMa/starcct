# 105 毫米「红炮」离线回归

## 入口

```powershell
pwsh -NoProfile -File Tools/RedGun105mm/run-qa.ps1
```

脚本先以 `Release -warnaserror` 构建 `Assemblies/AyameICCT.dll`，再运行真实 RimWorld 1.7 DLL 的独立回归与 PNG 检查。当前结果为 **329 项通过（293 项 C#＋36 项贴图）**。临时项目、DLL 副本、Scribe 片段与日志写入：

`C:\Users\A1337\AppData\Local\Temp\opencode\starcct-redgun105mm\qa`

## 覆盖范围

- XML/本地化：武器、HEAT/HE 两种弹药、两种 DamageDef、三套涂装、显式 RecipeDef、DMS `MayRequire` 原料与工位、Muzzle Flash 可选补丁、中英文键与占位符一致性。
- 尺寸与品质：武器、三套 StyleDef 与文化徽标合成图形统一 `drawSize=3.5`；Muzzle Flash 同步为 `(4,4)`、偏移 `(1.68,0)`。红炮直接继承 `BaseGun`，原生解析与运行时实例均不含 `CompQuality`，保留 `WeaponRanged` 交易标签且不添加 `CompBiocodable`，`ConfigErrors()` 为空。
- 原生数值：`WorkToMake=141000` 显示 `2350`，Mass 126、MaxHitPoints 325、Beauty 5、SellPriceFactor 1.0、精度 85/100/100/100、冷却 4.2 秒、瞄准 2.3 秒、射程 56。
- 弹药：同一 primary verb 的逐实例 HEAT/HE 切换、默认 HEAT、切换取消瞄准、Scribe 往返；HEAT 为自定义 `Bullet`，`forcedMissRadius=0` 且 `CausesExplosion=false`；HE 为自定义 `Projectile`。
- 破甲后效：DamageDef 显式声明 `isExplosive`、`BlastDry`、橙红爆炸颜色、每格热量与爆炸声，原版 `GenExplosion.DoExplosion` 会在 5 格半径、60° 扇形（格点方框与扇形边相交即计入的宽松光栅化）每格绘制火焰波纹；`overrideCells` 精确格点以命中点为顶点，主目标通过 `ignoredThings` 排除，52 伤害／65% 穿甲／4.0 抑止。`Verb_RedGunShoot.DrawHighlight` 为 HEAT 绘制同一组锥形预览格点，为 HE 回退原版圆形预览；东、西、南、北、斜向均有真实爆炸回归。
- 高爆：3 格圆形爆炸、65 伤害／65% 穿甲／5.0 抑止，圈内受伤、圈外不受影响。
- 显式配方：`BaseGun` 本身不提供 `recipeMaker`，ThingDef 无需再写 `IsNull=True`；RecipeDef 保留 `GeneralLaborSpeed`、Crafting 10、`UnfinishedGun`、PrecisionRifling 与 Smith 工作效果。无 DMS 时仅 Plasteel；有 DMS 时 Plasteel/Tungsteel 同槽任意比例混用，默认与固定滤器均放行，DMS 机械打印机为可选工位。
- 装备条件：操作>=150% 且移动>=150%、载重>=126、体型>=2.75 三选一及 1.49/1.50/2.74/2.75 边界；原生 `EquipmentUtility.CanEquip`、实际 `AddEquipment` 拒绝落地，仅装备时检查、持有期间不因受伤掉落。
- 高压构件：80% 以上零风险、80% 起 2%、40% 为 14%、接近损毁 50%，触发后武器扣耐久并可损毁。
- 信息化火控：自增益排除、同地图/友好/主手/目标专注 stance 判定、1/2/4 提供者封顶、距离插值精度、89% 基线零加成、ShotReport 与 CS/LR4 精益求精共同显示。
- Gizmo 缓存：地面涂装/徽标指令按状态缓存；装备态弹药与炼狱魔王卸炮 `Command_Action` 按弹药/持有者/种族状态缓存，CS/LR4 模式指令同样缓存。
- 图标解析：直接读取刚 `ThingMaker.MakeThing`、尚未 Spawn 且 `StyleDef` 未设置的红炮，以及 Spawn 后的 `Graphic`／`CurrentGraphic`；覆盖 RedStar 默认、三套涂装、PlayerIdeo 成功覆盖、合成失败与禁用 Ideology 回退，锁定虚调用递归爆栈事故。
- 文化徽标：三张无星底图离线生成；`GetPixels32` 的底部原点已实测，Logo 从图像坐标 `(304,506)` 转换到 Unity 坐标 `(304,517)`，与三张红星重心误差 <=1px，并用非对称 icon 验证未上下颠倒；Texture2D/Graphic 按 `(涂装, iconDef, Color32)` 缓存。
- 炼狱魔王：玩家阵营拥有原生右键 Equip 入口，FFF 分支不会重复弹选项；原版业火炮销毁/重生只通知一次；死亡、倒地、拆解均只完整掉落红炮，不额外重生业火炮；敌方不重生，弹药/涂装状态保留。
- 贴图：3 张红星 1024×1024、3 张无星 1024×1024、5 张 256×256 UI 图标，全部 RGBA、透明与半透明边缘黑垫、SHA256 固定，并逐张校验红星重心。

## FFF / DMS 兼容选型

- 不直接挂 `Fortified.HeavyEquippableExtension`。FFF 的 `CanEquippedBy` 只按体型/种族/服装/植入体/基因放行，会覆盖本项目“操作&&移动”或“载重”条件，无法表达三选一。
- 红炮保留独立 `RedGunEquipmentRules`，并由 Harmony 后置执行 `EquipmentUtility.CanEquip`，确保最终判定是本项目规则。
- FFF 存在时，仅通过反射修补 `CheckUtility.IsMechUseable` 与 FFF 武器右键 Provider；对 `IWeaponUsable` 机兵隐藏原版重复装备项。玩家炼狱魔王统一走原版 Equip Provider，并显式屏蔽 FFF 分支，避免零项或重复项。
- DMS 仅使用软 `loadAfter`、原生 `MayRequire` 与武器标签；显式 RecipeDef 在有 DMS 时同时允许 Plasteel 与 Tungsteel，无 DMS 时仅 Plasteel，不会放开钢铁/木材。`generateCommonality=0` 禁止普通随机生成，只有通过装备规则的机械族由 `GetCommonality` 后置获得候选权重。

## 隔离与未覆盖边界

QA 只修改临时输出目录中的 `Assembly-CSharp.dll` 副本（清空 `ModsConfig`/`ModLister` 配置扫描静态构造），不修改游戏 DLL、玩家配置或真实存档。测试使用真实原生 StatWorker、Harmony、Verb、ShotReport、Scribe、FloatMenuOptionProvider、EquipmentUtility、GenExplosion 与 Waylith Texture2D。图标递归回归使用惰性 `Graphic_Single` 占位绕过无头环境缺失的材质创建，但仍走真实 `Thing.Graphic`、`StyleDef` 与 `CompRedGun` 分发路径。

无头环境不初始化 Waylith ShaderRegistry，因此文化 Logo 的 Texture2D 合成、坐标、朝向与缓存已实测，`GraphicDatabase` 材质创建留待正常游戏启动；真实右键菜单绘制、手持渲染、Muzzle Flash 游戏内视觉位置、完整殖民地存读档与 FFF/DMS 同装实机菜单仍需浅测。正在运行的 RimWorld 不由脚本启动、关闭或重启。

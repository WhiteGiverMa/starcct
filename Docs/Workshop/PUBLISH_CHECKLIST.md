# 无人智胜：次世代外贸武备与战术网 — Steam 创意工坊发布与终检清单 (Publish Checklist)

## 1. 发布前硬指标核验（已全部实机与离线校验通过）

- [x] **模组元数据与双语分显核验（`About/About.xml` + `ModPatches.cs`）**：
  - `About/About.xml` 中 `<name>` 已设为纯英文名 `Unmanned Dominance: Next-Gen Export Armory`，`packageId` 为 `whitegiver.ud`，`supportedVersions` 含 `1.7`，仅硬依赖 `brrainz.harmony`（Biotech / Odyssey / DMS / MuzzleFlash / Craftable Plasteel / OgreStack 全部为按需联动 `loadAfter`）。
  - `Source/AyameICCT/ModPatches.cs` 通过空安全字典直查 `LanguageDatabase.activeLanguage?.keyedReplacements` 对 `ModMetaData.Name` 与 `ModContentPack.Name` 本地化：中文界面显示 `无人智胜：次世代外贸武备与战术网`（研究面板底部「出自: ...」单行清爽不折行），英文界面显示 `Unmanned Dominance: Next-Gen Export Armory`，启动早期无激活语言时零报错回退英文原名。
- [x] **门面封面体积硬上限（`< 1,000,000` bytes）与 4 张 16:9 实机画廊头图**：
  - `About/Preview.png`：`1280x720`，24-bit RGB PNG，`520,899` bytes（`508.7 KiB`，严格小于 RimWorld 工坊 1,000,000 字节上限），实机指挥大厅 11 台全涂装机械体列阵 + 新能源充电桩充电实况 + 左下角极简双语标题，无任何假 HUD 框或网格贴片。
  - `Docs/Workshop/Showcase_01_UnmannedCommandBase.png`：`1280x720`，`483,921` bytes（`472.6 KiB`）— 战术装配与司令总台、双型频带节点、新能源充电桩充电实况与四型全涂装无人机械体列阵。
  - `Docs/Workshop/Showcase_02_ExportArmory.png`：`1280x720`，`495,463` bytes（`483.9 KiB`）— 外贸单兵枪炮库（CS/LR4、CS/LR49、凌星、玻利瓦尔、短剑 PDW、MWM/MWH/MWSAC 反器材系列、战术高切头盔与通信背心、三涂装红星 105 毫米红炮）。
  - `Docs/Workshop/Showcase_03_FirelineDefense.png`：`1280x720`，`1,096,567` bytes（`1,070.9 KiB`）— 扬子龟 14.5mm 近防炮+同轴机枪、船长 VOG+冲锋枪与宇宙员外贸枪炮沙袋防线迎击机械族实况弹幕。
  - `Docs/Workshop/Showcase_04_ChaChaanTengLogistics.png`：`1280x720`，`467,165` bytes（`456.2 KiB`）— 星际茶餐厅落地/壁挂全息招牌、肠粉餐食、食品级塑料颗粒与塑料片三档堆叠贴图、合成玻璃钢、毒废料冶炼与重构密钥后勤线。
- [x] **编译、离线 QA 与双环境实机零红黄字核验**：
  - `Debug` 与 `Release` 双配置编译均 **0 错误 0 警告**，`Assemblies/AyameICCT.dll` 保留为 Release 产物。
  - 仓库 8 套离线 QA 套件（`DMSCompat`、`MechAMR`、`TacticalMesh`、`Codex`、`CSLR4`、`RedGun105mm`、`LingxingBR`、`LifeSupportRecycling`）全绿通过（含 CS/LR49 瞄准 `1.2s` / 冷却 `0.7s` 对调断言）。
  - GABS 隔离沙盒实机验证：**无 Biotech（仅 Harmony + Core）** 与 **含 Biotech 全 DLC 基线** 两种环境下本模组均 **0 红字、0 黄字**（92 条 Biotech 专属 `DefInjected` 词条均已标注 `MayRequire="Ludeon.RimWorld.Biotech"` 并由前置补丁按需过滤）。
- [x] **部署目录整洁度核验（`A:\SteamLibrary\steamapps\common\RimWorld\Mods\starcct`）**：
  - 仅保留工坊运行时必需内容（共 339 个文件）：`About/`、`Assemblies/AyameICCT.dll`、`Compat/`、`Defs/`、`Languages/`、`Patches/`、`Sounds/`、`Textures/`、`LoadFolders.xml`、`LICENSE`、`LICENSE-ASSETS.md`。
  - 旧遗留源码与开发文件（`Source/`、`.gitignore`、`README.md`）已备份移至 `%TEMP%\opencode\starcct-mods-backup-20261230-222135\`，无 `.pdb`、无 `Tools/`、无 `Docs/`、无临时草稿混入上传包，且全部运行时文件与仓库 SHA-256 逐字节一致。

---

## 2. 游戏内一键上传 Steam 创意工坊步骤

1. **启动 Steam 客户端** 并确认处于在线登录状态，确认最新文件已同步至 `A:\SteamLibrary\steamapps\common\RimWorld\Mods\starcct\`。
2. 启动 **RimWorld 1.7**，在主菜单进入 **「选项 (Options)」 -> 开启「开发者模式 (Development mode)」**。
3. 返回主菜单进入 **「模组 (Mods)」**，在左侧列表选中 **`无人智胜：次世代外贸武备与战术网`**（英文界面下显示 **`Unmanned Dominance: Next-Gen Export Armory`**）：
   - 确认右侧预览框正常显示 `1.7` 版本号与 `About/Preview.png` 实机指挥大厅头图；
   - 点击右下角 **「上传到 Steam 创意工坊 (Upload to Steam Workshop)」** 并确认工坊条款完成上传。
4. **回拷 `PublishedFileId.txt`**：
   - 首次上传成功后，游戏会在 `A:\SteamLibrary\steamapps\common\RimWorld\Mods\starcct\About\PublishedFileId.txt` 自动生成工坊物品 ID；
   - 务必第一时间将该文件复制回源码仓库 `G:\dev\starcct\About\PublishedFileId.txt` 纳入版本管理，确保后续版本更新覆盖同一创意工坊条目。

---

## 3. Steam 创意工坊网页后台配置步骤

上传完成后，在 Steam 客户端或浏览器打开刚生成的创意工坊物品主页：

1. **配置中英文标题与 BBCode 简介**：
   - 点击右侧 **「编辑标题与描述 (Edit title & description)」**：
   - **简体中文（Simplified Chinese）语言页**：
     - 标题：`无人智胜：次世代外贸武备与战术网`
     - 描述：全选粘贴 `G:\dev\starcct\Docs\Workshop\Workshop_Description_CN.bbcode` 全文。
   - **英文（English）语言页**：
     - 标题：`Unmanned Dominance: Next-Gen Export Armory`
     - 描述：全选粘贴 `G:\dev\starcct\Docs\Workshop\Workshop_Description_EN.bbcode` 全文。
2. **上传 4 张 1280x720 实机轮播图**：
   - 点击右侧 **「添加/编辑图片和视频 (Add/edit images & videos)」**，按顺序上传：
     1. `G:\dev\starcct\Docs\Workshop\Showcase_01_UnmannedCommandBase.png`
     2. `G:\dev\starcct\Docs\Workshop\Showcase_02_ExportArmory.png`
     3. `G:\dev\starcct\Docs\Workshop\Showcase_03_FirelineDefense.png`
     4. `G:\dev\starcct\Docs\Workshop\Showcase_04_ChaChaanTengLogistics.png`
3. **关联必需前置物品（Required Items）**：
   - 点击右侧 **「添加/删除必需物品 (Add/remove required items)」**，仅添加 **Harmony**（Workshop ID `2009463077`）；**Biotech** 与 **Odyssey** 属于可选联动 DLC，无需勾选硬性前置，以免未购入 DLC 的纯原版轻武器玩家被订阅拦截。
4. **公开上线**：
   - 预览确认中英文表格、列表与轮播大图排版无误后，将可见性设为 **「公开 (Public)」**。

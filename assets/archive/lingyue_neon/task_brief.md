# 任务书：程序化矢量绘制「凌月」（凌星长管无托精确射手步枪）RimWorld 贴图（Oracle Gemini 4 Neon 赛道）

## 首轮自举与收尾规程
- 首轮请先调用 `fs_bootstrap({})` 读取本机 `AGENTS.md` 与共享 `memory.md`（若无权限如实报告，不盲猜路径）。
- 收尾阶段请按 `C:\Users\A1337\.agents\skills\subagent-capability-gap\SKILL.md` 的统一规程，在最终报告尾段汇报真实工具或表面能力缺口。

## 任务背景与目标
批量制作 RimWorld 美术资产原型，**先不做进游戏，不修改任何 Defs / Source / 现有运行 Textures，也不执行 git commit**。
请使用**确定性 Python 程序化矢量绘制脚本**（严禁 AI 生图），以国产 QBU88「凌云」长管无托改装套件为蓝本、作为本仓库既有 **凌星战斗步枪（`LingxingBR`）** 的长管姐妹型号，绘制 **「凌月」（`Lingyue`）** 的 512×512 透明底 RGBA 侧视贴图，并统一归档到 `G:\dev\starcct\assets\draft\lingyue_neon\`。

## 读写边界（请严格遵守，只读参考完全开放）
- **允许只读查阅**：
  1. 凌月 3 张高清参考原图（已随单附件传入，原件也在 `G:\dev\starcct\assets\draft\lingyue_refs\`）：
     - `03_lingyue_ortho_right.png` — **纯黑底严格 90° 正交右视图（枪口已朝右 `+x`），作为整枪比例、长护木、消音器与前收折两脚架的唯一 1:1 几何基准**；
     - `02_lingyue_ortho_left.png` — 纯黑底严格 90° 正交左视图，核对左侧结构、枪带环与细节；
     - `01_lingyue_3q_couch.png` — 3/4 实景渲染图，核对材质色阶、棕铜瞄具质感、暖灰钛金属上机匣与深炭灰下身的双色关系。
  2. 姐妹枪真源标杆（已随单附件传入）：
     - `G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\LingxingBR.png`
     - `G:\dev\starcct\Tools\LingxingBR\LingxingBR.cs`（可参考既有凌星的构图尺度与材质语言）
  3. **DMS 原厂贴图参考库（网关已实测全通，允许自由只读浏览与 `inspect_image` 看图）**：
     - 整个目录 `G:\dev\starcct\ref\`（可先读 `G:\dev\starcct\ref\README.md`），请亲自翻看多把 DMS 原厂步枪/精确射手步枪/狙击枪 PNG 原图（如 `DMS-Core/1.7/Textures/Things/Weapons/` 下的 `DMS_MarksmanRifle.png`、`DMS_AntiMaterialRifle.png`、`DMS_BattleRifle.png`、`DMS_AssaultRifle.png` 等）。
- **唯一可写目录**：`G:\dev\starcct\assets\draft\lingyue_neon\`（不得向 `G:\dev\starcct` 其他任何路径写入或修改文件）。

## 造型、家族化与 DMS 硬朗风格要求
1. **严格 90° 正交侧视（枪口朝右 `+x`）与姐妹枪家族统一**：
   - 轮廓严格对齐 `03_lingyue_ortho_right.png`（1:1 比例，不要压短发胖），在 512×512 画布上保持修长利落的长管狙击/DMR 占宽比（约 93–96%）。
   - **必保留的核心结构特征**：
     - 无托后置三格加强筋直弹匣 + 斜切贴腮垫与枪托底垫；
     - 中置斜角手枪握把 + 清晰透明单窗扳机护圈；
     - 标志性双色上下分层机匣 + **提把式全长上导轨桥（桥下长条斜切减重槽必须做成干净透明镂空窗，延续 `LingxingBR.png` 特征）**；
     - 悬臂式高桥座（座下透空留白）+ **哑光棕铜色中距变倍狙击瞄具**（双环座、中央带刻度大调节塔、长目镜与物镜）；
     - **加长延伸 M-LOK 下护木** + **枪口前端大口径双段消音器**（带清晰斜向螺旋散热槽与后端锁环）；
     - **下护木前向收折两脚架**（严格按 `03_lingyue_ortho_right.png` 中收折脚架的真实长度、位置与脚掌轮廓 1:1 绘制，并与护木下沿保持清晰分离缝隙，切勿画短或粘成一团）；
     - 机匣上可保留极简精致的小红白双点微标（呼应 `LingxingBR.png` 与原图风格，同层受光不悬浮）。
2. **DMS 硬朗军工质感（零动画风 / 零塑料感）**：
   - 彻底告别圆润卡通感与软绵绵的大跨度平滑渐变，采用 **DMS 原厂硬朗阶梯平涂块面 + 利落 CNC 硬切角 + 中性冷硬枪钢炭灰**（绝不偏冷蓝塑料调），让「凌月」无论是放在 **`LingxingBR.png`** 旁边，还是放进 **`G:\dev\starcct\ref\` 的 DMS 原厂武器库**里都浑然一体。
   - 外轮廓单层干脆纯黑描边（约 3.4–4.0 px，与 `LingxingBR.png` 和 DMS 原厂步枪体量匹配），**内部零死黑硬线**（结构缝、导轨齿、M-LOK 槽、消音器螺旋槽、弹匣格纹用柔和深灰凹槽表现）。
3. **3 套配色方案（同层受光，共 3 张正式 512×512 PNG）**：
   - **原版凌云双色版（`Lingyue_Standard` / 主推）**：忠实参考图与 `LingxingBR.png` 家族配色——中性深炭灰下身/托/护木/脚架 + 暖灰褐钛色上提把护桥 + 哑光古铜棕狙击瞄具 + 暖钛灰螺旋消音器；
   - **哑光战术黑铁版（`Lingyue_TacticalBlack`）**：全枪中性冷硬 DMS 军工黑铁分件灰阶（64px 下层次依然分明）；
   - **实战军绿双色版（`Lingyue_OliveTactical`）**：军绿/橄榄灰主漆搭配中性黑铁配件与消音器，同层受光。
4. **硬质检与目视迭代闭环**：
   - 512×512 RGBA 透明底 PNG，`trans_rgb_nonzero == 0`、`semi_nonblack == 0`、内部纯黑为 0、Alpha 前景单连通且透明开窗（护圈窗、提把长窗、瞄具座窗）纯净无碎孔；
   - 独立运行两次（含 `--textures-only` 脱离参考图模式）逐字节 SHA-256 100% 一致；
   - 必出以下验收图并**亲自调用 `inspect_image` 审图做至少一轮实质性精修迭代**：
     1. `lingyue_showcase.png`（三套配色多底色浅 UI/泥地 + 144/96/64px 缩略可读性）；
     2. `lingyue_closeups.png`（4× 局部特写：消音器螺旋槽、收折脚架与缝隙、提把镂空窗、棕铜瞄具与透空桥座、弹匣与护圈）；
     3. `lingyue_ortho_overlay.png`（与 `03_lingyue_ortho_right.png` 严格 1:1 轮廓叠合自证）；
     4. `lingyue_family_dms_lineup.png`（**凌月 + 姐妹枪 `LingxingBR.png` + 从 `G:\dev\starcct\ref\` 读取的 5–6 把 DMS 原厂武器 1:1 同框风格与比例对照图**）。

## 交付清单（全部位于 `G:\dev\starcct\assets\draft\lingyue_neon\`）
1. `generate_lingyue_neon.py`（独立确定性脚本，支持 `--textures-only`）；
2. `final/` 下 3 张正式 512×512 PNG；
3. 上述 4 张验收对照图；
4. `texture_metrics.json`、`determinism_report.json` 与 `REPORT.md`。

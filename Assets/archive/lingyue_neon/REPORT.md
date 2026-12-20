# 「凌月」（`Lingyue` / QBU-88「凌云」长管无托精确射手步枪）RimWorld 贴图原型交付报告（Oracle Gemini 4 Neon 赛道）

## 1. 任务范围与读写边界核验
- **任务目标**：以国产 QBU-88「凌云」长管无托改装套件为蓝本、作为本仓库既有姐妹枪 `LingxingBR` 的长管精确射手步枪型号，使用**确定性 Python 程序化矢量绘制脚本**（零 AI 生图、零随机性）产出 3 套 512×512 RGBA 透明底贴图及 4 张验收对照图。
- **读写边界遵守**：全部产出文件严格限定于 `G:\dev\starcct\assets\draft\lingyue_neon\`，未改动任何 `Defs/`、`Source/`、运行 `Textures/`，亦未执行 `git commit`。

## 2. 1:1 正交几何基准与 DMS 硬朗风格实现
- **唯一几何真源**：基于 `03_lingyue_ortho_right.png`（去除播放器边框与水印后有效枪体边界 `1539×439`，长宽比 `3.5057`）按 `scale = 0.310591` 等比 1:1 映射至 512×512 画布居中坐标（内枪体宽 `478px`，含外描边总边界 `488×147`，占宽比 `95.31%`，左右边距严格对称 `[12, 12]`）。
- **核心结构与家族化特征完整保留**：
  - 无托后置三格加强筋直弹匣（含后部释放卡笋与底部弹匣垫）+ 斜切贴腮垫 + 带防滑槽橡胶枪托底垫；
  - 中置斜角手枪握把 + 单窗透明扳机护圈（细描边弧形扳机不粘底，保持单连通 U 型透空窗）；
  - 标志性双色上下分层机匣 + 提把式全长上导轨桥（桥下长条斜切减重窗为干净透明镂空窗，延续 `LingxingBR.png` 特征）+ 同层受光红白微标；
  - 悬臂高桥座（座下透明镂空窗清晰可读）+ 哑光棕铜色中距变倍狙击瞄具（双环座、中央带激光刻度大调节塔与圆形侧旋钮、目镜变倍环与物镜）；
  - 加长延伸 6 槽 M-LOK 下护木 + 露出式导气箍与重管 + 大口径双段消音器（深灰 QD 锁环 + 机加平面膨胀室 + 前端斜向螺旋散热槽）；
  - 下护木前向收折两脚架（严格 1:1 长度 `x=299.5..409.6`，与护木下沿保持宽敞透明分离缝隙，完全不粘连、不画短）。
- **DMS 原厂硬朗军工质感**：
  - 参考实看 6 张 DMS 原厂步枪/DMR/狙击枪贴图（`DMS_MarksmanRifle.png`、`DMS_AntiMaterialRifle.png`、`DMS_BattleRifle.png`、`DMS_AssaultRifle.png`、`DMS_SemiAutoRifle.png`、`SniperRifle.png`）与姐妹枪 `LingxingBR.png`；
  - 采用自研 8× 超采样（`4096×4096`）+ **DMS 阶梯平涂块面着色器（`stepped_block_v` / `stepped_cyl_v`）** + 中性冷硬枪钢炭灰（杜绝冷蓝塑料偏色与软绵平滑渐变）；
  - 单层欧氏距离场纯黑外描边（外轮廓 `3.7px`、内透空窗 `1.65px`、扳机细描边 `1.35px`），内部零死黑硬线（最低内色阶 `>= 24`，全槽缝以柔和深灰表现）。

## 3. 目视审图与 v1 → v2 实质性精修记录
完成 v1 后通过 `inspect_image` 逐张审查 `lingyue_showcase.png`、`lingyue_closeups.png`、`lingyue_ortho_overlay.png` 与 `lingyue_family_dms_lineup.png`，并实施以下 v2 精修：
1. **悬臂瞄具座透空窗加高**：将瞄具本体与双环整体微抬 `1.5px`、同步优化底座高度，使悬臂座下透明开窗高度扩大至 `10.6px`（内描边后净透空清晰锐利，64px 缩略图下依然一眼可读）。
2. **前向收折两脚架质感强化**：将外管段 4 条细竖线替换为 DMS 风格硬朗水平减重凹槽（64px 下更利落不糊），并修锐前端脚掌斜切倒角。
3. **消音器螺旋散热槽对比度增强**：加宽螺旋凹槽至 `2.0px` 并强化相邻钛灰高光脊边，提升 1× 与 4× 下的机械硬朗感。
4. **验收图标题排版修正**：将 PIL 默认字体无法渲染的中文破折号替换为纯 ASCII `-`，消除标题栏缺字方框。

## 4. 硬质检指标与双次确定性验证
全部 3 张 512×512 正式贴图通过 `texture_metrics.json` 全项硬断言，且独立运行两次（默认全量模式 vs `--textures-only` 脱离参考图模式）逐字节 SHA-256 100% 一致（详见 `determinism_report.json`）：

| 方案文件 | 尺寸 / 模式 | 有效边界（占宽比） | `trans_rgb_nonzero` | `semi_nonblack` | `internal_pure_black_px` | 连通域（前景 / 透明区） | SHA-256（两次运行 100% 一致） |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `final/Lingyue_Standard.png` | `512×512` RGBA | `488×147` (`95.31%`) | `0` | `0` | `0` | `1` / `4` | `f554904bb63de056165a8d514babba526f36b58b9ffc2dc426e4621548d5c5ae` |
| `final/Lingyue_TacticalBlack.png` | `512×512` RGBA | `488×147` (`95.31%`) | `0` | `0` | `0` | `1` / `4` | `4915444ed2285ceb72e8536f965421404713f1e376878457224026afeb73f1eb` |
| `final/Lingyue_OliveTactical.png` | `512×512` RGBA | `488×147` (`95.31%`) | `0` | `0` | `0` | `1` / `4` | `aac3283a532424e9332c24451380c25970f9d89546289d4b16a79db7b70ce25f` |

> 注：4 个透明区分别为：1 个外部透明背景（含两脚架与护木间的开放分离缝隙）+ 3 个纯净内镂空窗（扳机护圈单窗、提把长条减重窗、悬臂瞄具座透空窗），零碎孔、零孤岛。

## 5. 交付文件清单（均位于 `G:\dev\starcct\assets\draft\lingyue_neon\`）
1. `generate_lingyue_neon.py` — 独立确定性程序化矢量生成脚本（支持 `--textures-only --out-dir <dir>`）
2. `final/Lingyue_Standard.png` — 原版凌云双色版（主推）
3. `final/Lingyue_TacticalBlack.png` — 哑光战术黑铁版
4. `final/Lingyue_OliveTactical.png` — 实战军绿双色版
5. `lingyue_showcase.png` — 三套配色多底色（浅 UI / 泥地 / 深 UI）+ 144/96/64px 缩略可读性验收图
6. `lingyue_closeups.png` — 4× 局部特写与 Alpha 镂空拓扑图
7. `lingyue_ortho_overlay.png` — 与 `03_lingyue_ortho_right.png` 1:1 叠合与边缘轮廓自证图
8. `lingyue_family_dms_lineup.png` — 凌月 + 姐妹枪 `LingxingBR` + 6 把 DMS 原厂武器 1:1 同框风格对照图
9. `texture_metrics.json`、`determinism_report.json`、`REPORT.md`

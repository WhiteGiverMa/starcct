# CS/LR49 型 9mm 微声狙击步枪 RimWorld 512×512 程序化贴图验收报告（v4 · 真 DMS 原厂参考对齐版）

> **赛道**：Oracle Gemini 4 Neon  
> **工作目录**：`C:\Users\A1337\AppData\Local\Temp\opencode\cslr49_neon\`  
> **边界声明**：本轮严格只读浏览 `G:\dev\starcct\ref\`、`G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png` 与 `C:\Users\A1337\AppData\Local\Temp\opencode\cslr49_refs\`；所有写入仅限于 `C:\Users\A1337\AppData\Local\Temp\opencode\cslr49_neon\`，未对任何 git 仓库或模组源码做写入或修改。

---

## 一、v4 核心返修与 DMS 原厂风格对齐

本轮直接读取并目视研究了 `G:\dev\starcct\ref\DMS-Core\1.7\Textures\Things\Weapons\` 下的 6 把真 DMS 原厂武器贴图（`DMS_MarksmanRifle.png`、`DMS_AntiMaterialRifle.png`、`DMS_BattleRifle.png`、`DMS_AssaultRifle.png`、`DMS_HeavyMachineGun.png`、`DMS_LightMachineGun.png`）及 `CSLR4.png` 标杆，针对 v3 的色温偏冷蓝（`B-R = +12.0`）与局部圆筒过渡偏柔问题完成 v4 重构：

1. **中性炭灰炮钢色温精准对齐（`B-R: +12.0 -> +1.0`）**
   - 实测 6 把真 DMS 原厂武器均为严格中性的工业炭灰炮钢（`p10 = [47..58]`、`p50 = [59..74]`、`p90 = [98..100]`、`B-R = 0.0..+1.0`）。
   - v4 将 `TacticalBlack` 与 `OliveTactical`/`DesertTan` 的全部金属部件（消音管、瞄具、弹匣、握把、导轨、脚架）重构为纯中性炭灰阶，并将瞄具前镜圈高光从冷青边改为中性暗钢圈。
   - 在 `cslr49_dms_lineup.png` 的原尺寸与 96px 游戏内草地混排实测中，CS/LR49 v4 长/短瞄两版已与 6 把真 DMS 原厂武器达到色温与材质零违和。

2. **真 DMS 硬折面 3 段平切块面重构**
   - 将消音管与瞄具筒身升级为硬边界 3 段平切钢带（`dms_hard_cylinder`，`softness=0.009`：顶面亮钢条 / 中段平灰面 / 底面暗折面），彻底消除残留的喷枪式柔和圆柱过渡。
   - 机匣、枪托、护木采用平涂硬切折面（`dms_flat_planar`，`softness=0.010`）与干脆的深灰凹槽（M-LOK、护木 `>>>` 箭头纹、弹匣格纹），内部零纯黑死线。

3. **保留并验证 v3 全部硬几何与特征还原**
   - **CAD 04 1:1 正交重合**：全枪 `x = 20..492`（472 px 枪身 + 轮廓描边合计 480 px 宽），与 `04_cslr49_cad_side_ortho_short_scope.png` 严密贴合。
   - **90° 刚体等长前收折脚架**：枢轴 `(364.5, 269.5)`，展开刚体腿长 `85.3 px` vs 收折刚体腿长 `86.0 px`（偏差仅 `0.7 px`），脚掌尖端延伸至 `x = 450.5 px`，与消音管下沿保持利落分离的结构空气间隙；`cslr49_ortho_overlay.png` 保留 90° 琥珀色刚体旋转弧自证。
   - **双瞄具桥座真透明镂空窗**：长瞄（CS/OS18）双镜环桥下与短瞄（CAD 1:1）快拆桥座下方均真实打通透明留白窗，连同扳机护圈单空洞与外背景合计 `transparent_regions == 3`。
   - **机身铭文与标识**：保留低对比激光蚀刻风格 `CS/LR49` 上机匣铭文、弹匣井圆环星徽、指向枪口方向的 `>>>` 护木箭头纹及消音管前端双环槽。

---

## 二、真 DMS 原厂武器 vs CS/LR49 v4 量化色阶对照

| 贴图对象 | 分辨率 / 有效包围盒 | `p10` RGB | `p50` RGB | `p90` RGB | `B - R` |
| --- | --- | --- | --- | --- | --- |
| `DMS_MarksmanRifle.png`（真原厂） | 512×512 / `445×128` | `[50, 50, 50]` | `[67, 67, 67]` | `[99, 100, 100]` | `+0.0` |
| `DMS_AntiMaterialRifle.png`（真原厂） | 512×512 / `476×116` | `[47, 46, 46]` | `[59, 59, 59]` | `[98, 99, 99]` | `+0.0` |
| `DMS_BattleRifle.png`（真原厂） | 512×512 / `434×108` | `[58, 58, 58]` | `[73, 74, 74]` | `[99, 100, 100]` | `+1.0` |
| `DMS_AssaultRifle.png`（真原厂） | 512×512 / `442×136` | `[55, 55, 55]` | `[67, 67, 67]` | `[100, 100, 100]` | `+0.0` |
| `DMS_HeavyMachineGun.png`（真原厂） | 512×512 / `492×160` | `[56, 57, 57]` | `[66, 67, 66]` | `[98, 99, 99]` | `+1.0` |
| `DMS_LightMachineGun.png`（真原厂） | 512×512 / `502×120` | `[55, 55, 55]` | `[67, 67, 67]` | `[99, 100, 100]` | `+0.0` |
| `CSLR4.png`（现有标杆） | 512×512 / `487×121` | `[36, 38, 42]` | `[66, 69, 73]` | `[98, 101, 104]` | `+5.0` |
| **CS/LR49 v3（返修前）** | 512×512 / `480×177` | — | `[62, 67, 74]` | — | `+12.0` |
| **CS/LR49 v4 Long TacticalBlack** | 512×512 / `480×177` | `[43, 43, 43]` | `[63, 63, 64]` | `[99, 98, 99]` | **`+1.0`** |
| **CS/LR49 v4 Short TacticalBlack** | 512×512 / `480×165` | `[43, 43, 44]` | `[64, 64, 65]` | `[99, 99, 100]` | **`+1.0`** |

---

## 三、正式贴图硬质检与三路确定性校验（PASS）

全部 6 张正式 512×512 RGBA PNG 均通过像素级硬约束（`trans_rgb_nonzero == 0`、`semi_nonblack == 0`、`cc_alpha_gt_0 == 1`、`cc_alpha_ge_128 == 1`、`transparent_regions == 3`），并在**脚本内双次运行（`--verify-determinism`）+ 独立子进程（`--textures-only`）**三路比对中实现字节级 100% 一致：

| 文件名（`final/`） | 包围盒 / 长宽比 | 透明零色 / 半透非黑 | 连通域 / 透明区 | 三路一致 SHA-256 |
| --- | --- | --- | --- | --- |
| `CSLR49_LongScope_TacticalBlack.png` | `480×177` (`2.712:1`) | `0` / `0` | `1/1` / `3` | `3ccf572613845a05de0f09771f7055a7ec8cfc60a49fb193c390b26030a13c82` |
| `CSLR49_LongScope_OliveTactical.png` | `480×177` (`2.712:1`) | `0` / `0` | `1/1` / `3` | `aa75a4f7fa3f60e59a871f9d96a2d66c88f18cf4b0859966110f2cef9f1c5d3e` |
| `CSLR49_LongScope_DesertTan.png` | `480×177` (`2.712:1`) | `0` / `0` | `1/1` / `3` | `cfd022869fc4f15a25bfe90ab6648c0e698279104b860a4d8700738dc1f433e4` |
| `CSLR49_ShortScope_TacticalBlack.png` | `480×165` (`2.909:1`) | `0` / `0` | `1/1` / `3` | `5c02c83f8570deb6a435cb83a15193d26bd17d04c0f7e8140b4b2593f3450171` |
| `CSLR49_ShortScope_OliveTactical.png` | `480×165` (`2.909:1`) | `0` / `0` | `1/1` / `3` | `e83471272f534d2df82631c42f131434c13f859f4ae66b8d23b4fe17cdee5bc5` |
| `CSLR49_ShortScope_DesertTan.png` | `480×165` (`2.909:1`) | `0` / `0` | `1/1` / `3` | `1a56bb28b6496c63080911ad7973d0b887e3fd4dbcfa797bb04721377e33d595` |

---

## 四、交付物清单

- **正式贴图（6 张 512×512 RGBA）**：`final/CSLR49_{LongScope,ShortScope}_{TacticalBlack,OliveTactical,DesertTan}.png`
- **确定性生成脚本**：`generate_cslr49_neon.py`
- **QA 视觉验收板**：
  - `cslr49_dms_lineup.png`：CS/LR49 v4 长/短瞄与 6 把真 DMS 原厂武器及 `CSLR4.png` 原尺寸 + 96px 游戏草地混排对比板
  - `cslr49_v3_vs_v4.png`：v3 返修前（冷蓝偏色）vs v4 最终版（真 DMS 中性炭灰 + 硬折面）对照板
  - `cslr49_showcase.png`：全 6 版多背景展示与 144/96/64px 游戏内尺度辨识度总览
  - `cslr49_closeups.png`：12 宫格 4× 最近邻特写审计（瞄具透空窗、铭文星环、护木 `>>>`、刚体脚架间隙、消音管双环槽）
  - `cslr49_ortho_overlay.png`：CAD 04 1:1 轮廓叠合与 90° 刚体脚架等长旋转弧自证图
- **历史归档**：`v1_preview/`、`v2_prev/`、`v3_prev/`
- **机器可读指标与校验报告**：`texture_metrics.json`、`determinism_report.json`、`REPORT.md`

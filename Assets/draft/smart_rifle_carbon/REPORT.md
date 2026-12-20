# Oracle Carbon Final · 新一代无托智能步枪 RimWorld 1.7 / DMS 最终定稿报告

- **三路终稿 PK 与真 DMS 原版同框板**：[`Carbon_vs_Astra_vs_Neon_vs_DMS_PK.png`](Carbon_vs_Astra_vs_Neon_vs_DMS_PK.png)
- **三色多背景总览与军械库同框板**：[`Carbon_Showcase.png`](Carbon_Showcase.png)
- **航展原枪实拍对照与 3× 像素特写板**：[`Carbon_Ref_and_Closeups.png`](Carbon_Ref_and_Closeups.png)
- **硬像素质检与确定性校验**：[`texture_metrics.json`](texture_metrics.json) ｜ [`determinism_report.json`](determinism_report.json) ｜ [`generate_smart_rifle_carbon.py`](generate_smart_rifle_carbon.py)

---

## 1. 终稿规格与文件清单

三张正式贴图均为朝右（`+x`）的 `512 × 512` RGBA PNG，共享完全一致的 Alpha 遮罩（可见包围盒 **`483 × 188 px`**，长高比 **`2.57∶1`**，左右留白 `15 / 14 px`，上下留白 `161 / 163 px`），前护木、自调枪管颈与异形盒式制退器三段同轴中心线严格锁定在 **`y = 234.5`**。

| 配色方案 | 正式文件路径 | PNG 体积 | 96px 蓝膜像素 | 64px 蓝膜像素 | SHA-256 |
| --- | --- | ---: | ---: | ---: | --- |
| 展会双色沙黄 | [`final/SmartRifle_Carbon_Sand.png`](final/SmartRifle_Carbon_Sand.png) | 17,031 B | 8 px | 4 px | `91272319793c91ad5f2591bbb8e3df36501ad0bf726ac4064270f4133f5b2728` |
| DMS 战术哑光黑铁 | [`final/SmartRifle_Carbon_BlackIron.png`](final/SmartRifle_Carbon_BlackIron.png) | 15,113 B | 9 px | 5 px | `9c64249eb6229914b9a8959413ec43c223fe1d087108ca82ccf8874b9c22b783` |
| 军绿野战迷彩 | [`final/SmartRifle_Carbon_FieldCamo.png`](final/SmartRifle_Carbon_FieldCamo.png) | 16,924 B | 9 px | 5 px | `c1a0ad09860cccffe8b632a814ecdd9e920d443fbe97749e0f044676eb32f191` |

---

## 2. 对比 Astra v2、Neon v4 与真 DMS 原厂素材的核心审美取舍

在逐像素测量并同框对比 `DMS_AssaultRifle.png`、`DMS_BattleRifle.png`、`DMS_MarksmanRifle.png`、`DMS_SemiAutoRifle.png` 与前两版草案后，定位出前两版偏离 RimWorld / DMS 原版质感的三大根因并一次性收敛：

1. **外描边厚重度向真 DMS 靠拢（`4.2~4.4 px` → `5.5 px` 外轮廓 / `2.75 px` 扳机窗内轮廓）**：
   - 真 DMS 原厂 512px 步枪外黑边实测达 `7.0~8.5 px`（枪体包围盒约 `434~445 px`），而 Astra v2（`4.2 px`）与 Neon v4（`4.4 px`）外描边偏细，缩至 `96px / 64px` 时外轮廓压不住内部结构，显得像现代精密矢量插画而非环世界贴图。
   - Carbon Final 按 `483 px` 枪体比例将外黑边加厚至 **`5.5 px`**、封闭扳机窗内黑边定为 **`2.75 px`**，并加入凹角防积黑保护（实测纯黑最大深度 `5.385 px`），在 `96px / 64px` 泥地地表上剪影厚重干脆，同时扳机窗与虎口负空间依旧通透。
2. **彻底摒弃柔光渐变、高斯投影与随机颗粒噪点，回归 DMS 纯平 2~3 阶硬切块面**：
   - Astra v2 与 Neon v4 均叠加了连续纵向柔光渐变、高斯模糊投影及全图随机颗粒噪点（PNG 体积高达 `52~56 KiB`），视觉上带有明显的塑料渲染感。
   - 真 DMS 原版官方素材内部**零高斯渐变、零颗粒噪点**，完全依靠干净锐利的 **2~3 阶硬切平涂色块**（顶倒角亮面 + 主侧平涂面 + 底折边暗面）塑造工业体积。Carbon Final 全面改用 8× 超采样纯平硬切多边形面片（PNG 体积自然回落至 `15~17 KiB`，`BlackIron` 内部边缘密度从 Neon 的 `0.2169` / Astra 的 `0.1813` 降至 **`0.1400`**，贴近真 DMS 的 `0.10~0.14` 区间）。
3. **色彩校准与大块阶梯迷彩**：
   - **DMS 战术哑光黑铁**：前两版黑铁偏蓝灰（`B - R` 达 `+14~+20`）或局部银白过亮；真 DMS 原厂步枪实测为**中性微冷工业炭铁色**（`#393C3F` / `#414548` / `#565B5E` / `#6E7376`，`B - R ≤ 4`）。校准后与 `DMS_BattleRifle`、`DMS_AssaultRifle` 同框如同同一画师手笔。
   - **军绿野战迷彩**：摒弃前两版在 `64px` 下发花发碎的细小像素点迷彩，改为**大尺度横向咬合阶梯色块**（松针深绿 / 橄榄主绿 / 鼠尾草卡其），且仅作用于主壳体，副装甲嵌块（贴腮板、光瞄鞍座、弹匣井嵌块、握把环带）保持纯色深军绿压住结构层次。

---

## 3. 原枪特征保留与 DMS 简练减法清单

| 部位 | 吸收保留的原枪高辨识度形态特征（参考 `0095s` / `01` / `02` / `03` / `04` 与 Astra） | 执行的 RimWorld / DMS 简练减法（砍除项） |
| --- | --- | --- |
| **尾托与贴腮盖板** | 保留胶托上下倒角、贴腮盖板前缘标志性斜切缺口（与光瞄底座形成清晰鞍部折线）、尾托底部向弹匣井的下折台阶，以及左下 **1 处**暗色矩形战术挂扣块。 | 砍掉 Astra 尾托内部 7 处折线细框、圆形凹坑、斜向碎块与双层高光描边；修正 Neon 过于方正死板的垂直盒式尾托。 |
| **抛壳窗与弹匣井 / 弹匣** | 保留矩形内凹抛壳窗（精简为外框+深腔+双阶枪机）、前倾下沉式无托弹匣井护裙、以及与握把斜率呼应的**双几何块沙色嵌片**与微前倾无托弹匣姿态。 | 将原枪/Astra 弹匣井 4 块细碎三角拼片提炼合并为 **2 块**利落几何大色块；**彻底删除**前两版弹匣正面虚构的 4 道亮色金属横肋（实拍 `02` 原枪本就是素面哑光黑聚合物弹匣），彻底消除底部高频杂讯。 |
| **虎口、斜置握把与护圈** | 保留 `25 px` 宽阔开放虎口负空间、66° 斜置人体工学握把与平齐底盖、上下**双环带**双色涂装、以及壳体同色一体式折角护圈与内部弧形扳机。 | 砍掉握把中部孤立小黑槽与护圈转角碎点；上提扳机尖端并下移护圈内底面，留出充足透明净空，确保单连通封闭扳机窗（`44×18 px`，`526 px²`）在 `64px` 下依然一眼通透。 |
| **顶部一体式智能光瞄** | 保留后斜升+平顶装甲罩轮廓、顶部单块低矮黑色控制垫、侧翼单块阶梯鞍座色块，以及**前罩壳唇边内缩 `3.5 px` 的纯侧视平行窄钴蓝镀膜镜面**（`512px` 宽 `9 px`，杜绝 3/4 大蓝椭圆眼）。 | 将顶部 3 颗细碎凸起按键合并为 1 块干净整体低矮胶垫；砍掉前罩侧面孤立小黑竖条、底部微型胶囊凹槽及鞍座多重嵌套折角线。 |
| **前护木、枪管颈与制退器** | 保留护木前端上下对称 **45° 正交切角**（杜绝 3/4 护木正面黑洞）、下沿斜切托腮嵌条、侧面 **3 枚**无内描边平涂胶囊嵌块 + **1 条**上方暗色导气槽、同轴重型枪管颈及带顶侧双色梯形块与单横槽的异形盒式制退器。 | 砍掉机匣中部 2 颗细小销钉圆点、多余短黑条、胶囊嵌块外围细碎内描边以及制退器多重双线刻槽；将上机匣纵向结构缝直接从抛壳窗前缘连续引出，消除断线感。 |

---

## 4. 硬像素质检与双进程确定性验证结论

所有硬性指标均由 `generate_smart_rifle_carbon.py` 自动断言并写入 [`texture_metrics.json`](texture_metrics.json) 与 [`determinism_report.json`](determinism_report.json)：

- **透明与黑底消锯齿纯净度**：三张贴图 `trans_rgb_nonzero = 0`（零透明区残色），`semi_nonblack = 0`（全部 `1,452` 个半透明边缘像素严格 `RGB == (0,0,0)`）。
- **连通性与镂空拓扑**：`cc_alpha_gt_0 = 1`、`cc_alpha_ge_128 = 1`、`cc_alpha_eq_255 = 1`（8 连通与 4 连通均为严格单连通主前景）；`transparent_regions = 2`（外部背景 + 唯一封闭扳机护圈镂空窗 `[245, 261, 44, 18]`，面积 `526 px`）；握把后方开放留白在 `y = 275` 处净宽 **`25 px`**。
- **内部零脏黑死线**：`deep_black_interior_px = 0`，`isolated_pure_black_px = 0`，实测纯黑不透明像素距边界最大深度 **`5.385 px`**（严格处于 `5.5 px` 外轮廓带内，内部结构缝均采用有色深炭灰/深棕，绝无内部纯黑死线）。
- **正交同轴与小尺寸可读性**：前段三处截面（护木 `x=360`、枪管颈 `x=400`、制退器 `x=458`）垂直中心点全部精确等于 **`234.5`**；全画布 Lanczos 缩至 `144px / 96px / 64px` 后，光瞄窄蓝镀膜分别保留 **`17~18` / `8~9` / `4~5`** 颗高辨识度钴蓝像素。
- **跨进程与无参考隔离确定性**：
  1. 启动两个全新独立 Python 子进程（`PYTHONHASHSEED=137` 与 `PYTHONHASHSEED=917`）在临时目录完整运行，3 张正式 PNG、3 张对比板与 `texture_metrics.json` 共 **7 个文件逐字节 100% 一致**。
  2. 将脚本单独复制到无任何外部参考图的空白临时目录执行 `python -B generate_smart_rifle_carbon.py --textures-only`（`PYTHONHASHSEED=4099`），产出的 3 张 `final/*.png` 与主目录成品 **SHA-256 逐字节完全一致**。

### 复现命令

```powershell
cd G:\dev\starcct\assets\draft\smart_rifle_carbon

# 完整生成三色正式贴图、三张验收对比板、质检 JSON 与双进程确定性报告
python -B .\generate_smart_rifle_carbon.py

# 仅生成正式贴图与硬指标 JSON（零外部参考图依赖，可在任意空目录独立复现）
python -B .\generate_smart_rifle_carbon.py --textures-only
```

---

### 真实工具与表面能力缺口

无。本轮远程文件系统读写、`code_exec` 沙箱 Python/PowerShell 执行及 `inspect_image` 原图多轮视觉回传闭环均稳定直达，无需新增任何额外工具。

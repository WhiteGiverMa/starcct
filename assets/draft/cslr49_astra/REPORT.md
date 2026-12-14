# CS/LR49 · Astra v2 侧视贴图

[等长验证](CSLR49_Ortho.png)　[两版对照](CSLR49_v1_vs_v2_DMS.png)　[DMS 原图同框](CSLR49_DMS_Lineup.png)　[六款总览](CSLR49_Showcase.png)　[四倍特写](CSLR49_Details.png)

六张正式贴图均为向右的 512 × 512 RGBA PNG。只在本目录生成离线原型，未写入任何仓库或游戏目录。[v1 归档](v1/) 的六张 PNG 已逐一对照[初版记录](v1/source/texture_metrics.json)核验 SHA-256，初版脚本和验收图另存于 `v1/source/`。

## 正式文件

下表列出含外描边的可见尺寸和 SHA-256 前 12 位。全部文件的左右边距均为 16 px。

| 配色 | 长瞄 · 480 × 176 px | 短瞄 · 480 × 166 px |
| --- | --- | --- |
| 战术黑铁 | [A1](final/CSLR49_Astra_LongScope_TacticalBlack.png) `69e29d07a7dd` | [B1](final/CSLR49_Astra_ShortScope_TacticalBlack.png) `43cbe17379da` |
| 橄榄军绿 | [A2](final/CSLR49_Astra_LongScope_OliveTactical.png) `b6e9c45d9fcd` | [B2](final/CSLR49_Astra_ShortScope_OliveTactical.png) `14add4df7d80` |
| 荒漠沙色 | [A3](final/CSLR49_Astra_LongScope_DesertTan.png) `8675d70d9e62` | [B3](final/CSLR49_Astra_ShortScope_DesertTan.png) `26a04431f800` |

## 第 03 页 · 脚架如何核验

第 03 行蓝色为 04 图独有区域，橙红色为贴图独有色块，浅灰单列外描边。圆弧两端的圆点取自展开、收折图形的末端中心。图上按 2.5 倍展示，读数均为 512 画布像素。

| 画面基准 | 结果 |
| --- | --- |
| 共用枢轴 | (364.30, 270.92) |
| 展开末端 | (364.30, 355.12)，长 84.20 px |
| 收折末端 | (448.50, 270.92)，长 84.20 px |
| 90° 旋转 | 61 个顶点逐一核验，轴长差 0.00 px |
| 距前端面 | 492.0 − 448.5 = 43.5 px |
| 正式图读回 | 最前着色列中心 x = 448.5，含黑边的最后一列为 452 |

04 图的横坐标 18 至 1568 等比映射到 20 至 492。脚掌底边由源图第 771 行至第 772 行的明暗变化定位。下缘基准 453 至脚掌底边 772 共 319 个源像素，等比换算约 97.14 px。给定的腿长近似值 277 个源像素按同一比例为 84.35 px。为对齐指定的 **84.2 px** 画布腿长，固定脚掌底边并据此反推枢轴纵坐标。脚架只定义一组图形，收折时对所有顶点做同一次直角旋转。

逐列检测 x = 384 至 448 的透明间隙，直杆中段至少 6 px，脚掌上方至少 2 px。第 04 页底排从两版 PNG 读取着色末列中心，v1 为 443.5 px，v2 为 448.5 px。两版还校正了枢轴高度，不能只按横向位移估算长度。

## 第 02、04、05 页 · 风格与取舍

- 先读本地 DMS 索引，再查看 DMS Core 1.7 的单兵、精确射手、狙击与重武器原图。以分段灰阶、斜切面和少量深槽组织明暗，撤掉连续高光和柔化投影。固定随机种子的细微颗粒只作用于不透明色块，每通道最多变动 2 级。单层黑色外描边从 4.2 px 收至 3.875 px，封闭开口内沿为 1.375 px。
- 长短黑铁版的着色区亮度中位数均为 66.58，DMS 精确射手参考为 67.00。黑铁版 RGB 最大与最小通道差的中位数从 17 降到 6，仍保留少量冷色。这里统计 Alpha 为 255 且最亮通道大于 15 的像素，以 Rec.709 系数加权 sRGB 字节。
- 两张展台照片核实箭纹均朝前，六款均为 `>>>`，并从成品逐枚检查中部相对上下翼的偏移。保留星环、`CS/LR49` 铭文、透空桥座和窄色镜片。长瞄仍依 01、02 照片估画。04 正交叠合采用短瞄版。64 px 缩略图主要用于比较轮廓和明暗，铭文可在四倍特写中查看。
- 第 05 页包含 7 张 DMS 原图、项目的 CSLR4 及两张 v2 黑铁版，均按 1∶1 放置。DMS 图取自 `DMS-Core/1.7/Textures/Things/Weapons/` 及 `Style/DMS_Weapons/`，文件名见图。七张原图的 SHA-256 与参考库清单一致。另将十幅图独立按透明度合成，逐像素比对同框图，十处完全一致。第三方图片仅用于本地校样，权利归原作者。

## 验证与复现

[生成脚本](generate_cslr49_astra.py)　[像素与几何指标](texture_metrics.json)　[逐字节与 SHA-256 记录](determinism_report.json)

- 六张图的 `trans_rgb_nonzero`、`semi_nonblack`、`deep_black_interior_px`、`isolated_pure_black_px` 均为 0。纯黑像素到最近非完全不透明像素的最大距离为 3.60555 px。长短瞄分别有 1,880 和 1,705 个纯黑半透明边缘像素。
- Alpha ≥ 1、≥ 128、= 255 时，四连通和八连通均为一个前景、两个封闭开口。SciPy 独立复验全部 36 组组合。镜座下长瞄留白 77 px、短瞄 56 px，护圈留白均为 179 px。同瞄具三种配色的 Alpha 一致。六款自第 214 行起 Alpha 一致，同配色自第 226 行起 RGBA 一致，行号从 0 开始。
- 两次完整生成与两次 `--textures-only` 生成均从仅含脚本的目录启动，分别使用不同哈希种子。六张 PNG 与像素 JSON 四次逐字节及 SHA-256 一致。五张验收图在两次完整生成中逐字节一致。另在空目录以公开的独立模式命令复跑，六图及像素 JSON 与交付版完全一致。
- 本机环境为 Python 3.15.2、NumPy 2.5.5、OpenCV 5.1.0、Pillow 13.0.0。另用 SciPy 1.18.1 复核。未验证跨系统或跨库版本的压缩字节一致性。

在脚本所在目录运行完整生成命令。默认读取相邻 `cslr49_refs` 目录的 04 图、`v1` 下的六张 PNG、本机 Windows 字体、DMS 参考库及项目的 CSLR4。可用 `--refs`、`--v1`、`--dms`、`--cslr4` 指定只读来源。

```powershell
python -B .\generate_cslr49_astra.py
```

独立模式只需脚本与 Python 依赖。复制脚本到空目录再运行以下命令，即可保留本目录的完整复现记录。

```powershell
python -B .\generate_cslr49_astra.py --textures-only
```

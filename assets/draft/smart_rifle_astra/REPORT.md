# Astra v2 · 无托智能步枪正交侧视贴图

[新旧版与凌星、CSLR4 同框](Astra_v1_vs_v2_Ortho.png)　[三色并排对照 Neon v3](Astra_v2_vs_Neon_v3_PK.png)

[三色总览](Astra_Showcase.png)　[三倍细节](Astra_Details.png)　[多角度实拍参考](Astra_SideBySide.png)

三张贴图均为朝右的 512 × 512 RGBA PNG。可见轮廓从 v1 的 487 × 285 px 改为 **482 × 188 px**，宽高比从 1.71∶1 调整到 **2.56∶1**。四边留白为左右各 15 px、上下各 162 px。v1 原件完整保存在 [v1](v1/) 中。

| 正式贴图 | 96 px 蓝边像素数 | 64 px 蓝边像素数 | SHA-256 前 12 位 |
| --- | ---: | ---: | --- |
| [展会沙黄](final/SmartRifle_Astra_Sand.png) | 7 | 3 | `eb88de5bb59e` |
| [哑光黑铁](final/SmartRifle_Astra_Iron.png) | 7 | 4 | `e156f7885f5e` |
| [军绿数码迷彩](final/SmartRifle_Astra_Olive.png) | 7 | 3 | `db7ded2d025e` |

## 画面与取舍

- 0095s 的近侧视帧用于核对上盖、拼块和负形。该帧右端被截断，03、04 两张斜视帧用于补看配色与轮廓。宽高比按多帧观感和游戏贴图标杆选取，无法由这些照片精确量出实物比例。v2 生成器不读取 02 帧。
- 直接在 512 像素画布坐标中重画侧面路径。上盖只露出一条蓝膜斜边，前端以切角收束，三段水平轮廓的中心均在画布 y = 234。握把后方留白连通外部，护圈内保留一个独立的透明区域。
- 三套配色共用受光、阴影和轮廓。沙黄采用浅壳与蜂蜜色嵌面，黑铁提亮了主面和横肋，军绿用成组的阶梯色块。钴蓝窄边的像素统计采用完整画布 Lanczos 缩放，限定 B−R ≥ 65、B ≥ 120、A ≥ 200。
- 两张对比页均按整张画布统一倍率展示。PK 页两列使用完全相同的浅色底和程序生成的泥地。预览均为离线合成，此次未部署模组或启动游戏。三倍细节页取自同一份超采样原稿，新旧对比页的两倍局部取自导出的 PNG。

## 验证

[像素质检](texture_metrics.json)　[独立进程复现报告](determinism_report.json)

三张 Alpha 逐像素相同。每张有 1,603 个纯黑半透明边缘像素。透明区残色、带色半透明、内部纯黑、孤立纯黑像素均为 0。外描边标称 4.2 px，实测纯黑像素到最近 Alpha 小于 255 的像素最远为 4.0 px。Alpha 大于 0、至少 128、等于 255 时均为单连通。另用 SciPy 独立复核了四连通与八连通。

两个全新 Python 进程使用不同哈希种子，三张正式贴图、五张展示图和质检 JSON 共 9 个文件的字节及 SHA-256 全部一致。再将脚本单独复制到空目录，在无参考图的情况下双跑，三张贴图和质检 JSON 仍与本目录逐字节相同。

## 复现

[生成器](generate_smart_rifle_astra.py)只写入脚本所在目录。验证环境为 Python 3.15.2、NumPy 2.5.5、OpenCV 5.1.0、Pillow 13.0.0。

```powershell
# 生成三色贴图、五张展示图和验证报告
python -B .\generate_smart_rifle_astra.py

# 在仅有生成器的文件夹中复现贴图与指标
python -B .\generate_smart_rifle_astra.py --textures-only
```

完整模式读取本机字体、归档的 v1 沙黄版以及三个只读来源。可通过 `--frames` 指定 03、04 所在目录，其同级 `candidates` 目录提供 0095s。通过 `--cslr4` 指定与凌星同目录的 CSLR4 贴图，通过 `--neon` 指定 Neon v3 的成品目录。实拍取自本地保存的央视军事视频 BV12okkzpEnJ 的截图。

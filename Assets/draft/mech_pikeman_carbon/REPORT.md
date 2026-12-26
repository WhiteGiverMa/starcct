# 工业风机械蝎蝽 (`Mech_Pikeman` Final) · RimWorld 1.7 / 真 DMS 视觉规范定稿报告

- **四涂装 × 三朝向多地形与实机缩放总览板**：[`Pikeman_Showcase_MultiBG.png`](Pikeman_Showcase_MultiBG.png)
- **真 DMS / Cinders 官方机兵同框风格对齐板**：[`Pikeman_DMS_Cinders_Lineup.png`](Pikeman_DMS_Cinders_Lineup.png)
- **3× 像素级局部结构特写质检板**：[`Pikeman_Detail_Closeups.png`](Pikeman_Detail_Closeups.png)
- **硬像素质检与确定性校验**：[`texture_metrics.json`](texture_metrics.json) ｜ [`determinism_report.json`](determinism_report.json) ｜ [`generate_mech_pikeman_carbon.py`](generate_mech_pikeman_carbon.py)

## 1. 深度优化要点

1. **三向 ~48° 环世界俯斜透视统一**：
   - `_east` 移除早期落在车顶上方的违和远足凸包，改为低矮沉稳的重坦悬挂姿态；远侧（北翼）两只履带足按 ~48° 俯斜地面压暗错位落在车腹净空后方与前鼻右下方（`y = 270..362`），近侧（南翼）两只履带足稳踏前景（`y = 300..406`），车顶保持干净硬朗的 12 面折角圆堡斜顶与俯视椭圆武器座圈。
   - `_south` 与 `_north` 打破平面正八边形对称感：圆堡顶盖与 `70 × 49` 俯视椭圆武器座圈向北偏移，北排远端履带足透视内收压短，南排近端履带足宽厚外撑，南向完整展开大倾角 V 型迎弹首上坡面与防弹遮阳三格观察窗（`_south`）或重型双百叶散热动力尾舱（`_north`）。
2. **3D 悬浮底座坦克爆反装甲（ERA）与三阶大面光影**：
   - 每组反应装甲架新增 `+2.4 px` 外挂支架阴影底座与 `3.4 px` 锐利高光倒角，块面立体凸出；圆堡明确区分受光亮冠面、侧肩主调面与南向背光坡面，全程零柔光塑料渐变、零随机噪点、零内部纯黑死线（外黑边 `6.4 px`）。
3. **四套涂装共享逐字节一致 Alpha 遮罩**：黑铁涂装（`BlackIron`）、军绿迷彩涂装（`GreenCamo`）、沙漠迷彩（`DesertCamo`）、红白相间机甲风（`RedWhiteMecha`）。

## 2. 正式贴图清单（12 张 `512 × 512` RGBA PNG）

| 正式文件路径 | 可见包围盒 `W × H` | SHA-256 前 16 位 |
| --- | --- | --- |
| `final/MechPikeman_BlackIron_south.png` | `450 × 349` | `92690064bccb951d` |
| `final/MechPikeman_BlackIron_north.png` | `449 × 348` | `df82dcf5ada2f6b3` |
| `final/MechPikeman_BlackIron_east.png` | `449 × 304` | `8e3ee4cd8b2c9e5c` |
| `final/MechPikeman_GreenCamo_south.png` | `450 × 349` | `776ebbb5133a19dc` |
| `final/MechPikeman_GreenCamo_north.png` | `449 × 348` | `b7f3ad18bfca17ce` |
| `final/MechPikeman_GreenCamo_east.png` | `449 × 304` | `f6d84457a8013de8` |
| `final/MechPikeman_DesertCamo_south.png` | `450 × 349` | `5a2c5fd3b9bfe169` |
| `final/MechPikeman_DesertCamo_north.png` | `449 × 348` | `a8389d5256453a85` |
| `final/MechPikeman_DesertCamo_east.png` | `449 × 304` | `25745bae473f260b` |
| `final/MechPikeman_RedWhiteMecha_south.png` | `450 × 349` | `9f9127ed57c3bf8e` |
| `final/MechPikeman_RedWhiteMecha_north.png` | `449 × 348` | `35b00ffe30c5e19d` |
| `final/MechPikeman_RedWhiteMecha_east.png` | `449 × 304` | `4b72f295eff9e9a2` |

## 3. 独立复现命令

```powershell
cd G:\dev\starcct\Assets\draft\mech_pikeman_carbon
python -B .\generate_mech_pikeman_carbon.py
```

# BV1yMkBzzEWK 航展无武器俯斜机器狗 & 可穿人类衣服裸机/全装人形机械兵定稿报告

- **航展实拍 × 三套单位三向成品 × 真 DMS 同框对照板**：[`HKHT_Video_Ref_Comparison.png`](HKHT_Video_Ref_Comparison.png)
- **`DMS-Synthetic` (`Fortified.HumanlikeMech`) 人类服装实机叠穿零穿模质检板**：[`HKHT_Apparel_Fit_Showcase.png`](HKHT_Apparel_Fit_Showcase.png)
- **四地形实机棋盘格班组协同展示与 2× 像素特写板**：[`HKHT_MultiBG_Showcase.png`](HKHT_MultiBG_Showcase.png)
- **硬像素质检、服装包络实测与确定性报告**：[`texture_metrics.json`](texture_metrics.json) ｜ [`determinism_report.json`](determinism_report.json) ｜ [`generate_hkht_units_carbon.py`](generate_hkht_units_carbon.py)

## 1. 核心修正与新增设计

1. **无武器素体机器狗（`HKHT_RoboDog_{south,north,east}.png`）~50° 环世界俯斜视角重修**：
   - **`_east`（侧视）**：告别与地面平行的纯 90° 平视双腿剪影，严格对齐 `DMS hound_east` 的 **~50° 俯斜视角 + ~6° 环世界自然对角俯冲动势**：上半部清晰呈现哑光黑 T 型槽模块化平顶挂载导轨甲板顶面与前鼻椭圆激光雷达圆盘，下半部展现沙黄折角侧装甲、散热百叶与下沉电池舱；近侧与远侧四条反关节机械腿在地面深度上清晰错开高低远近。
   - **`_south` / `_north`（前视 / 背视）**：按矮底盘四足机兵斜俯视规律大幅压缩黑色挂载导轨背甲的纵向投影并向远端梯形收束（消除前视竖立墓碑感）；`_north` 尾端改为仅 `37 px` 高的窄收斜切尾臀舱并收在背甲后檐之下（消除巨型方箱屁股），四足按近低远高自然外八字支撑。
2. **人形机械兵：新增无头盔无防弹衣裸机版，并全面对齐 `DMS-Synthetic`（女士/大姐头）穿人类衣服规范**：
   - 依据 `BV1yMkBzzEWK` `140s~168s` 裸机实拍帧，还原光滑流线沙黄仿生颅壳、大曲面曜石黑光电面罩、V 字斜切沙黄胸甲、**胸口正中下部圆形全景光电传感器镜头**、内嵌式圆形肩轴承座（无手臂）、分节液压窄腰与带双黑点定位传感器的沙黄倒角盆骨座（无双腿）。
   - **人类服装零穿模 UV 锁定**：反编译 `Fortified.dll` 并实测 `DMS-Synthetic` 与 `DMS-Core` 服装贴图后，将 `final/synthroid/HKHT_SynthBody_*` 严格收束在 `Male` 服装内包络（`_south` `x ∈ [158..353], y ∈ [175..426]`；实测叠穿 `BionicSuit`、`UnitSuit`、`GarrisonCoat` 横向与下摆外溢像素均为 **`0 px`**），将 `final/synthroid/HKHT_SynthHead_*` 严格居中锚定在 `(256, 252)` 并校准为 `Male_AverageNormal` 标准男兵头围，完美适配 `PASGT` 防弹盔、`Beret` 贝雷帽、`ArmyCap` 军帽等全部人类头饰。
   - 同时将本案航展原配的 **FAST 高切墨鱼干头盔** 与 **复合迷彩三联弹匣胸挂 + 红钮双天线通信背囊** 导出为同 UV 标准的可穿脱服装分件（`final/synthroid/HKHT_Apparel_*`），并输出裸机整图 `HKHT_HumanoidBare_*` 与全装整图 `HKHT_HumanoidSoldier_*`。

## 2. 像 `DMS-Synthetic` 女士 / 大姐头一样穿人类衣服的 XML 接线参数

实装为可穿人类衣服的机兵时，直接使用 `final/synthroid/` 下的头身分件，按 `DMS_Mech_Lady` / `DMS_Mech_BigSister` 同款 `Fortified.HumanlikeMech` 配置即可零穿模穿戴原版及 DMS 人类服装：

```xml
<thingClass>Fortified.HumanlikeMech</thingClass>
<comps>
  <li Class="Fortified.CompProperties_MechApparel" />
</comps>
<modExtensions>
  <li Class="Fortified.HumanlikeMechExtension">
    <bodyTypeOverride>Male</bodyTypeOverride>
    <headTypeOverride>Male_AverageNormal</headTypeOverride>
    <headGraphic>
      <texPath>.../HKHT_SynthHead</texPath>
      <graphicClass>Graphic_Multi</graphicClass>
      <drawSize>1.5</drawSize>
    </headGraphic>
    <headOffset>(0, 0, 0)</headOffset>
  </li>
</modExtensions>
<!-- PawnKindDef.lifeStages.bodyGraphicData: -->
<bodyGraphicData>
  <texPath>.../HKHT_SynthBody</texPath>
  <graphicClass>Graphic_Multi</graphicClass>
  <drawSize>1.5</drawSize>
</bodyGraphicData>
```

## 3. 正式交付文件清单（`512 × 512` RGBA PNG）

| 正式文件路径 | 包围盒 `W × H` | 归一化 UV `[x0, y0, x1, y1]` | SHA-256 前 16 位 |
| --- | --- | --- | --- |
| `final/HKHT_HumanoidBare_east.png` | `186 × 389` | `[0.3398, 0.0703, 0.7031, 0.8301]` | `2f49ebbea0a7c351` |
| `final/HKHT_HumanoidBare_north.png` | `196 × 391` | `[0.3086, 0.0703, 0.6914, 0.834]` | `8fbd947c4166aa39` |
| `final/HKHT_HumanoidBare_south.png` | `196 × 391` | `[0.3086, 0.0703, 0.6914, 0.834]` | `70ffb5d26b93d120` |
| `final/HKHT_HumanoidSoldier_east.png` | `212 × 411` | `[0.3066, 0.0273, 0.7207, 0.8301]` | `91f27088d97b87c0` |
| `final/HKHT_HumanoidSoldier_north.png` | `206 × 413` | `[0.2988, 0.0273, 0.7012, 0.834]` | `6529e0619a4f1a2d` |
| `final/HKHT_HumanoidSoldier_south.png` | `206 × 413` | `[0.2988, 0.0273, 0.7012, 0.834]` | `b6d91e8902633b2d` |
| `final/HKHT_RoboDog_east.png` | `384 × 233` | `[0.1348, 0.3066, 0.8848, 0.7617]` | `a2bc6c0ec456fec2` |
| `final/HKHT_RoboDog_north.png` | `250 × 232` | `[0.2559, 0.291, 0.7441, 0.7441]` | `66f22cdbfd3018ce` |
| `final/HKHT_RoboDog_south.png` | `262 × 228` | `[0.2441, 0.3301, 0.7559, 0.7754]` | `6f21ba41157afb4d` |
| `final/synthroid/HKHT_Apparel_Helmet_east.png` | `210 × 163` | `[0.2871, 0.2539, 0.6973, 0.5723]` | `300427b1a7c8e1b7` |
| `final/synthroid/HKHT_Apparel_Helmet_north.png` | `206 × 173` | `[0.2988, 0.2539, 0.7012, 0.5918]` | `7affc6daf09849a7` |
| `final/synthroid/HKHT_Apparel_Helmet_south.png` | `206 × 202` | `[0.2988, 0.2539, 0.7012, 0.6484]` | `161fd23f58dd0e11` |
| `final/synthroid/HKHT_Apparel_VestPack_east.png` | `190 × 224` | `[0.3066, 0.2754, 0.6777, 0.7129]` | `f9341b69ea4aba60` |
| `final/synthroid/HKHT_Apparel_VestPack_north.png` | `176 × 234` | `[0.3262, 0.2715, 0.6699, 0.7285]` | `d7a1503463e0d092` |
| `final/synthroid/HKHT_Apparel_VestPack_south.png` | `174 × 194` | `[0.3301, 0.3652, 0.6699, 0.7441]` | `fee7aeea22c11b74` |
| `final/synthroid/HKHT_SynthBody_east.png` | `154 × 250` | `[0.3535, 0.3418, 0.6543, 0.8301]` | `9c176c96b3028f3c` |
| `final/synthroid/HKHT_SynthBody_north.png` | `196 × 252` | `[0.3086, 0.3418, 0.6914, 0.834]` | `25b496db12518412` |
| `final/synthroid/HKHT_SynthBody_south.png` | `196 × 252` | `[0.3086, 0.3418, 0.6914, 0.834]` | `15cb7654078fb6dc` |
| `final/synthroid/HKHT_SynthHead_east.png` | `186 × 192` | `[0.3164, 0.2969, 0.6797, 0.6719]` | `a7e50d4b0fdba7cd` |
| `final/synthroid/HKHT_SynthHead_north.png` | `178 × 193` | `[0.3262, 0.2969, 0.6738, 0.6738]` | `c63d38f6297c3f6b` |
| `final/synthroid/HKHT_SynthHead_south.png` | `178 × 193` | `[0.3262, 0.2969, 0.6738, 0.6738]` | `06e97e89a9884c3f` |

## 4. 独立复现命令

```powershell
cd G:\dev\starcct\Assets\draft\hkht_units_carbon
python -B .\generate_hkht_units_carbon.py
```

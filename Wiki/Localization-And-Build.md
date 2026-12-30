# 本地化与构建

[返回 Wiki 总目录](README.md) · [验证与升级边界](Changelog-And-Verification.md)

## 中英本地化

`Languages/ChineseSimplified` 与 `Languages/English` 分别存放静态单语名称、模组说明、设置、全部物品、研究与配方的文本。基础 Def 和 `About/About.xml` 采用纯英文名称（`Unmanned Dominance: Next-Gen Export Armory`）与英文说明回退。启用后模组列表、研究面板底部来源行与模组设置标题随游戏语言分别单语显示「无人智胜：次世代外贸武备与战术网」或「Unmanned Dominance: Next-Gen Export Armory」，不再中英并列合写。

原版没有 About 名称的语言注入入口，因此本地化部分仅对本模组的元数据 getter 使用 Harmony。启动语言尚未加载、模组未启用或缺少译文时回退 About 英文；getter 不加载语言、不调用翻译器，避免启动期间的语言递归。食品范围刷新及实验性饮食分类另有各自的窄范围钩子，心情传递不 patch 原版心情查询方法。

## 构建

壁挂全息招牌的地图画面为约 0.23 格深的顶视窄投影；四方向是同一底座与画面的刚性旋转，南向文字倒转、东西向文字随画面转向，不保持朝屏幕上方。完整正面菜单仅用于建造图标。原版附墙、Graphic_Multi 与卸载渲染核查及回归命令见 [旋转修复记录](../Tools/HoloSignboard/ROTATION-AUDIT.md)。

塑料贴图的程序化生成入口、隔离预览命令与历史设计材料见 [Tools/Plastic](../Tools/Plastic/README.md)。

本机 RimWorld 1.7.4998 rev1299 使用 .NET 10 / Waylith，程序集针对 `net10.0` 构建：

```sh
dotnet build Source/AyameICCT/AyameICCT.csproj -c Release
```

`GameRoot` 和 `HarmonyPath` 可通过 MSBuild 属性覆盖，输出为 `Assemblies/AyameICCT.dll`。游戏安装目录仅用作引用，构建不会自动部署。不要把 Harmony DLL 复制进本模组。

## 工具入口

| 工具             | 用途                                         | 文档                                                          |
| ---------------- | -------------------------------------------- | ------------------------------------------------------------- |
| 塑料贴图         | 八张塑料粒材／片材贴图的程序化生成与隔离预览 | [Tools/Plastic](../Tools/Plastic/README.md)                   |
| 重构密钥贴图     | 密钥贴图生成与确定性验证                     | [Tools/ReprogrammingKey](../Tools/ReprogrammingKey/README.md) |
| 全息招牌         | 立式与壁挂招牌贴图生成、预览和离线验证       | [Tools/HoloSignboard](../Tools/HoloSignboard/README.md)       |
| 壁挂招牌旋转审计 | 顶视窄投影、四向刚性旋转与回归记录           | [ROTATION-AUDIT.md](../Tools/HoloSignboard/ROTATION-AUDIT.md) |
| 肠粉贴图         | 七张肠粉／猪肠粉贴图生成与确定性验证         | [Tools/Changfen](../Tools/Changfen/README.md)                 |
| 玻璃钢回归       | 配方、共熔、第三方兼容与旧档 Scribe 回归     | [Tools/Plasteel](../Tools/Plasteel/README.md)                 |
| CS/LR4 回归      | 武器模式、精度、维护、Muzzle Flash 与独立 QA | [Tools/CSLR4](../Tools/CSLR4/README.md)                       |
| 105 毫米红炮回归 | 武器、弹药、兼容选型与贴图 QA                | [Tools/RedGun105mm](../Tools/RedGun105mm/README.md)           |
| 名称生成器       | 商号与部队番号的离线预览                     | [Tools/Namegen](../Tools/Namegen/README.md)                   |

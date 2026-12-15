# Modular UI Slides：基础设计契约

这是显式选择的设计能力，不替换PPT-Factory现有默认路线。M1的六种HTML基础原语保留；M2已验关系、数据与时间战略共十六类、三十二种变体的HTML及原生PPTX，余八类和M3—M5仍待完成，不能将本预览当作完整组件库。

## 视觉规则

配色优先级：用户覆盖 > 已确认整稿 > 模板语义映射 > 无品牌时的示例色。`theme.json`的蓝绿橙仅为候选。`palette.py`逐项记录来源，普通文字对比不足时拒绝输入；品牌强调色可保留为填充，另选可读的文字/连接线色。M1接受六角色JSON映射，不直接解析PPTX模板。

字体、字号、边框、间距与画布在theme.json；1280×720是当前模块示例画布，不强迫旧稿改尺寸。正文区域为x64/y168/w1152/h480。层级、并列、流程、数据、真实演示应按内容关系选择不同表达；概念可开放排布或用卡片，不要求全稿统一卡片或网格。

## 当前入口

在已选择的项目根目录，用项目Python运行：

```powershell
.venv/Scripts/python.exe scripts/modular_ui/preview.py --output projects/<任务ID>/preview/<新文件名>.html
```

可选`--template-palette`、`--deck-palette`和`--palette-override`，均读取含ink/knowledge/execution/notice/surface/paper角色的六位HEX JSON；可局部覆盖，最终角色必须完整。仅在任务或测试目录写新文件，已有预览不覆盖。HTML包含真实语义参数及配色来源回执；不是HTML自动转PPTX。

## 原语与后续边界

foundation.json记录概念、流程/闭环、两层层级、非负统计、结构化表及明确素材占位的范围、参数、示例和变体。roadmap.json保留原24类ID及实现/原生验收状态，完成数量不能从原语数量推算。

当前已验正式组件的场景、参数、两种变体和例子在components.json。用独立命令构建内部展示候选：

```powershell
.venv/Scripts/python.exe scripts/modular_ui/showcase.py --batch relations --output-dir projects/<任务ID>/preview/<全新目录>
```

输出同一scene的preview.html、components.pptx及build.json哈希回执；文字、形状、线条原生可编辑，连接线不自动吸附/重排。此命令只做候选，不代表用户已批准正式交付。参数schema上限不是任意布局都必然放得下；保守文字容量检查不通过时要求拆页/缩短，随后仍需浏览器和真实PowerPoint复核。完整内容驱动分页归M3，未在本批假定完成。

图片按原比例contain，截图细字另做独立放大和标注；重要内容不得为凑版式裁切。演示页媒体目标70%—85%以正文区域为分母，真实可见素材内容为分子，缺素材占位不算实际面积。M1没有真实图片输入和占比验证，不能声称已达到该目标。极端长图/多图优先完整展示、拆页并披露例外。

## 检查与保护

tests/modular_ui/test_m1.py验证配色覆盖/拒绝、不合法输入、HTML转义、组件变体、浏览器与原稿SHA；测试输出每次新建目录，不覆盖历史QA。浏览器包括三视口、无外部请求、深浅色控制区及CSS200%缩放；适应屏幕是缩略浏览，手机原尺寸模式需横向查看，不承诺缩略图正文可读。

每一套文稿仍需内容、设计和完整预览确认；这些示例不构成未来文稿的视觉批准。PPTX结构、真实PowerPoint、视觉和独立复核分别记录。培训四页确认稿只作为私有只读回归基准，不放进公共组件、Skill或Git。

数据批次用--batch data。统计图原生缓存及内嵌工作簿、轴尺度回读；KPI封顶不丢原数，漏斗以“上底宽度”编码数量，热力/排名范围0—100，矩阵阈值0.5。来源/单位空白和密集遮点明确拒绝。公开数字为合成示例，不能当企业业绩。

时间战略批用--batch time：横向时间轴按真实日期间隔、纵向仅事件等距；甘特按日历日且含结束日；阶段/金字塔不把面积当数量。派生文字和连接色同时满足paper及surface对比要求，保留原品牌填充。

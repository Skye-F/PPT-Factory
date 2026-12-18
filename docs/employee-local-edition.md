# 员工本地体验版

首版采用“解压后双击首页＋已有WorkBuddy/Codex”。无需部署云端，不新增账号或安装器；浏览、真实预览、筛选和下载无需Python/Node。AI制作仍依赖现有宿主、Skill、运行环境及PowerPoint，展台本身没有内置模型。没有AI宿主也能直接用PowerPoint编辑已下载的模板。

## 员工操作

1. 获取已核验的完整ZIP与SHA，解压到自己的可写目录，双击“开始使用.html”。保留assets、html、licenses、app.js/css等完整目录。
2. 按PPT、HTML、信息组件及行业/风格浏览，查看全部已保存页面、真实配色版本及适配状态。
3. 原生PPT可直接下载编辑；HTML选择“打开本地网页”或下载完整网页组，保留组内文件，三种形态可互相跳转。
4. 需要AI制作时复制指令到已有WorkBuddy/Codex，提供真实内容和材料；先检查所选工作根目录与环境，不自动安装。每次只补一个关键问题，按内容匹配组件，无需逐个手选。
5. 内容、设计、完整预览分别确认后再正式交付。旧稿另存，不覆盖原稿；模型、渲染、视觉与专业语义分别检查。

第一次接收Skill及维护步骤参见[WorkBuddy手册](workbuddy-receiver-runbook.md)。展台附带的是明确核验的候选Skill包，不能仅凭“下载包”就宣称专家已安装或接收机已验收。

## 模板和配色如何计数

2026-12-18 v4.2选编：19个PPT资源组/35个实际文件、17个本地HTML项目、20个HTML源码参考、12个图片稿视觉参考和24类组件。原六个基础系列归并为一个共用布局组；19组不代表19套完全独立的内容体系。原始库另提供126份PPTX和34套HTML源码，未逐套适配的范围单列，不把原始文件数量当作验收数量。来源与使用方式见[开源来源说明](employee-template-sources.md)，正确制作根目录见[引擎接续](employee-engine-startup.md)。下文的11系列/34参考为v3基线，保留作为历史对账。

一个系列中的实际配色文件不重复计为模板。当前员工素材清单包含原6个基础系列（部分内页共用），另补项目推进、问题复盘、实操培训、产品方案4个场景系列，以及一个预算叙事双稿系列。新场景各6页，结构分别包括泳道/WBS/甘特/风险矩阵、问题树/鱼骨/原生问题排序/证据对照、大图操作/提示词/练习评价、用户旅程/软件架构/能力矩阵/发布路线，非只换封面颜色。

已有3种可用HTML是同一公开合成示例的演示、分析、阅读形态，不算3套独立设计体系。34套第三方HTML设计参考只提供MIT许可的真实示例预览、署名与来源，尚未做本项目完整中文、离线生成和PPTX适配；不以截图冒充可编辑成品。24类原生/可视化组件分别展示，视频播放等未完成项标明边界。

个人历史稿、CEO/培训业务资料、品牌参考及不允许再分发的下载文件排除在员工包外；私人版本继续留原本机库。所有已许可、已明确选择的员工资源由同一个首页呈现，不扫描私人目录，也不自动上传。

## 维护者构建

`scripts/employee_portal/native_templates.cjs`只按显式参数使用已安装PptxGenJS生成原创合成模板；原生文字、形状、表格及适用数据图表保留。输出必须是新的projects子目录，实际PowerPoint渲染和视觉另行验收。可选第四参数为逗号分隔的模板ID，以免重生成未受影响的文件。

`scripts/employee_portal/build.py --manifest projects/<任务>/content/<清单>.json --output projects/<任务>/preview/<新目录>`读取明确允许清单，核对文件与证据SHA、分发许可声明和私有标志，拒绝未知字段、重复配色/重复源计数、漂移、穿越和已有输出。清单仅由维护者整理，员工不需要手写。

清单顶层为schema_version=1/title/assets/licenses/tool_package，可选source_libraries登记固定版本原始库。每个资源声明id/name/kind/description/styles/industries/scenarios/license/attribution/redistribution/private/status/source_url/total_pages/variants/evidence；kind为pptx/html/component/reference/ppt_reference，private必须false、redistribution必须allowed_with_attribution。variant_kind可声明style_and_color以标识共用布局风格，而不是冒充更多独立系列；variants声明id/label/color/file/previews/page_labels，文件/证据/许可均为项目相对path及准确sha256。HTML可加bundle作为同组目录，构建时保留真实源文件名及互相导航，另生成含许可的完整网页组ZIP。工具包校验后提取标准库接续工具及准确版本说明，不自动安装或覆盖员工环境。

许可由维护者根据实际来源人工核查，布尔字段不能自动证明版权；证据文件只在本机核验，不复制其正文进入员工包。原生文件原样复制并回读SHA，预览生成1600×1000内的JPEG缩略副本，原始源稿不写。PACKAGE.json保存构建器与界面源码哈希、资源清单哈希和逐文件SHA；员工不需要理解它们。

测试使用实际新ZIP解压、file协议浏览、组合筛选、分页、全部页预览、配色切换、真实下载与SHA、剪贴板降级、手机视口、离线网络检查；PPT逐页渲染与原生回读另存证据。自动通过不等于用户审美/独立复核、真实WorkBuddy或同事接收通过。

## 后续形式

该目录是静态网页，可后续选择性共享到内网或网站；先筛除私人素材，再按用户授权部署。后续若需要员工直接在网页内调用AI、上传资料、保存任务或协作，需另建后端、认证、模型接入和数据权限，不把静态展台宣传成已经支持。独立安装软件可后续评估，当前优先完成低门槛体验与真实任务闭环。

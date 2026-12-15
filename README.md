# PPT-Factory

面向 Windows 与 Codex 的演示文稿工作区。支持内容策划、HTML 预览、可编辑 PowerPoint 制作与交付检查。每次任务的资料与产物存放在本地 `projects/`。

1. 下载 ZIP 或克隆本仓库，在 Codex 中打开解压或克隆后的目录。
2. 确认已安装 Python 3.14，并在项目目录运行 `python install.py`。也可以让 Codex 在你确认后运行。安装会从 GitHub 拉取 8 个固定版本的 Skills，并从 PyPI 安装项目虚拟环境依赖。
3. 在这个目录开启新的 Codex 对话，描述受众、用途、演示时长和交付格式。例：“做一份 10 分钟的培训演示，先给大纲和两个视觉方向，确认后输出可编辑 PPTX。”
4. 如需验证原生导出，运行 `.\.venv\Scripts\python.exe smoke.py`，再用 PowerPoint 打开 `tests/smoke/output/sample.pptx`。完整 PowerPoint 渲染验收需要本机安装 PowerPoint。PptxGenJS 路线需要另外准备 Node.js 与项目级 PptxGenJS 或可用的 Codex 随附运行库。

阅读 [项目规则](AGENTS.md)、[工作流](config/workflow-rules.md) 和 [技能清单](config/skills-registry.md)。

升级规划见 [PPT-Factory 2.0 项目计划书](20261203_1923_PPT-Factory_项目计划书.md) 与 [S00 交接记录](docs/implementation/20261203_1923_PPT-Factory_S00交接.md)。

本仓库原创内容采用 MIT 许可证。安装器独立下载的第三方组件适用各自的许可证，详见 [第三方声明](THIRD_PARTY_NOTICES.md)。

<!-- closing-r00-status-20261214 -->

## 当前收尾状态（2026-12-15）

先从项目对话描述新建、旧稿更新、英韩版或内容讨论目标；当前能力与限制见[交付状态](config/delivery-status.json)和[收尾执行计划](docs/implementation/20261214_2119_PPT-Factory_收尾执行计划.md)。

S00—S11已有软件验收；WorkBuddy私有专家已完成现有工作区最小导入/发现/诊断，完整八项流程与分享接收方仍待验收。现有[预览ZIP](packaging/workbuddy/releases/PPT-Factory-workbuddy-preview.zip)为固定源码/Skill包，不能当作已合格专家。Modular UI已完成M1—M5软件、真实PowerPoint与独立复核，提供[24类48变体49页原生展示及HTML](examples/modular-ui/showcase/README.md)，培训回归保留原稿，配色随整稿/模板、布局随内容；真人标准对照尚未执行。当前优先单专家＋底层技能包，市场上架及投稿材料另行处理。

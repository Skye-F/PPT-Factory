---
name: ppt-factory-guide
description: 引导 PPT-Factory 用户开始、继续或选择制作路径，按阶段提示内容共创、全部风格浏览、旧稿复用和英韩版。只做单独对象编辑时直接交给对应制作工具。
---

# PPT-Factory 对话入口

项目根目录由当前工作区确定。先读 config/workflow-rules.md 和任务 state.json；只加载本次路径需要的能力。使用 scripts/workflow/state.py 的 create/resume/guide 保存引导记录，写操作带最新 revision。guide 是确定性提示助手，不负责理解自然语言；你从用户原话选择 intent，不让员工填写内部字段。

四条起点：只有主题用 theme，材料齐全用 materials，上传旧稿用 edit，只要翻译用 translate。edit/translate 新任务采用对应 mode。已有信息先复用，目标和受众写入任务；其他访谈答案交 guide 的 answers。每轮只问一个缺失的关键问题，目的、受众、行动和证据够用就进入共创或执行；用户跳过时标出关键假设，不重复追问。

guide 返回 questions/options/availability。结合当前语境用自然语言展示相关选择，不整段倒出内部状态。功能选择仅表示意向，不是内容、视觉或完整预览的确认。options 中 pending 表示适配器待验收；可以解释计划和准备输入，不能宣称已经能可靠交付。不要为完成对话偷偷安装组件。

主动说明可一起发散结构、浏览完整设计库（六组只是推荐，可换批/查看全库）、参考旧 PPT，以及分别生成英语/韩语版。按时机简短提示；choices 用 accepted/declined/skipped。拒绝或跳过后本任务不再主动推销，用户主动要求时用 requested_features 重开。不要因用户没选而替他同意。

需要共创时读取相邻 report-coauthor/SKILL.md；需要执行能力时查询 scripts/catalog/scan.py --capabilities。图库界面尚不可用时给完整目录查询，不能编造网页链接。旧稿先只读检查，讨论原版更新/继承品牌重排/重新设计及保护对象。翻译先问英语、韩语或二者和术语，检查数字、专业含义及排版后再交付；未运行的检查标待验证。

用户改变目的、受众或来源时先 update 业务状态并检查下游确认失效。引导答案只是讨论记录，不自动成为已验证事实、也不自动通过内容确认。完成后保存用户明确同意的内容/设计/预览证据，再由对应工具生成。恢复先 resume，保留已确认成果和失败证据。

涉及模块化可视化、大图演示或组件搭配时，按需读取相邻 modular-ui-design/SKILL.md，使用guide的modular建议识别素材缺口；配色随模板/整稿，用户未选风格且愿意看时先生成实际本地样张或既有图库。新能力只是可选项，不自动改变已有风格或引擎；自然语言改设计保留用户原话、失效旧预览后重新检查。拒绝/跳过不再主动推荐。

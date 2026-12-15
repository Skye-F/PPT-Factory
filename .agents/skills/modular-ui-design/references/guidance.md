# 引导与修改

项目根由当前工作区或已定位的factory确定。以下入口均为项目自有脚本，Agent运行；用户自然表达即可。

- guide：原有TaskStore的guide支持可选modular={draft,style,requested,skip_questions}。draft可在正式内容确认前讨论并保存未确认快照；后续省略时从历史恢复，正式内容变化后以新确认为准，style为unknown/known/template/current/custom/skip。每轮最多一个问题，缺失材料和推荐仅供分析，不自动确认。
- 视觉样张：scripts/modular_ui/actions.py styles --task-id <ID> --expected-revision <当前版本> --run-id <新ID>。可用--payload读取palette或固定SHA模板映射；沿用当前整稿时不另推示例色。生成后读取index/options及哈希回执，再展示实际文件链接。
- 主动重开：guide的requested_features增加modular_ui，或modular.requested=true。已拒绝/跳过时不自行重开。已有画廊用原build_gallery/select工具，新的样张不等于已接入某上游风格的完整能力。
- 设计变更：actions.py revise --task-id <ID> --expected-revision <版本> --payload <JSON>。payload含change与真实用户evidence。change三种：palette + roles语义色；layout + slide_id及component/variant；chart + slide_id及chart_type=bar/line。先验证再写状态，错误不落盘、不自动补数据。新版本预览失效，须重新prepare及完整预览确认。

例：用户说“第二页截图别缩小，单独展示”，确认其指向后选明确页面/完整原图或独立页组件；不能因数据结构不符就删除注释或裁图。用户说“柱图改折线，数据不变”，只改该原生序列图变体，保留原数和来源。内容或旧稿对象变更超出上述辅助接口时回到相应保护/内容流程。

只读inspect提供当前库指纹、素材哈希及缺口；发生换素材/模板或库变更后，重新确认设计，不伪造旧指纹。Skill文件存在或静态校验通过，不证明新对话发现或WorkBuddy真实调用已通过。

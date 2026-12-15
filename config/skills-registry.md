# Skills 注册表

所有安装路径为 `.agents/skills/<名称>/SKILL.md`，以下为固定 Commit，不自动更新。

| Skill | 来源仓库 | Commit | 许可证 | 文件数 |
|---|---|---|---|---:|
| consulting-deck-expert | hiamberhuang/presentation-agent-skills | `9e868af4104d1c07828701d4c36486bfa3ff75d7` | MIT | 5 |
| pptx-generator | hiamberhuang/presentation-agent-skills | `9e868af4104d1c07828701d4c36486bfa3ff75d7` | MIT | 7 |
| ppt-pixel-restore | hiamberhuang/presentation-agent-skills | `9e868af4104d1c07828701d4c36486bfa3ff75d7` | MIT | 8 |
| presentation-qa | hiamberhuang/presentation-agent-skills | `9e868af4104d1c07828701d4c36486bfa3ff75d7` | MIT | 3 |
| frontend-slides | zarazhangrui/frontend-slides | `9906a34d640d2111f724544cbc50f7f130569ae1` | MIT | 83 |
| guizang-ppt-skill | op7418/guizang-ppt-skill | `93d21bf4a73a851907a6eb00acbf30618236667a` | AGPL-3.0 | 43 |
| ui-ux-pro-max | nextlevelbuilder/ui-ux-pro-max-skill | `b7d5353e0130feb8c5574ef1251f8a1db1873ccb` | MIT | 75 |
| ppt-master | hugohe3/ppt-master | `f3633771fe699d327f02ae86393831bbcf5169f7` | MIT | 13055 |


安装脚本从固定 Commit 获取上游包。各包保留原许可。

<!-- closing-r00-status-20261214 -->

## 当前安装与执行状态补充

2026-12-14只读核实项目中12个Skill入口存在：上述8项＋项目自有ppt-factory-guide、report-coauthor、presentation-localizer＋固定源码Slidev。后四项见各自SKILL.md；Slidev固定来源见config/slidev/sources.json。此处只证明入口文件存在；历史Codex扫描和WorkBuddy新对话发现/调用分开记账。

已验新稿、旧稿、英韩、版式反馈及Slidev两种本地主题的具体入口与限制统一见[交付状态](delivery-status.json)。上游全能力目录的pending不等于已验适配器不可用，也不能把一个适配器通过扩展为上游全部资源适配通过。Modular自有设计Skill已建立并通过结构/独立行为验证，真实新宿主发现另验；八项WorkBuddy宿主和真人标准试点仍未执行。

<!-- modular-ui-design-m4-20261215 -->

## 项目自有Modular设计指引

modular-ui-design位于.agents/skills/modular-ui-design/SKILL.md，使用本项目MIT代码、组件规则和现有引导，不是新增第三方/全局安装。负责信息关系、组件搭配、模板色调、真实素材缺口和大图布局；只做原稿对象编辑/翻译时仍走原有保护路线。

入口文件、UTF-8结构验证、元数据/引用和独立Codex行为前测已通过；当前会话显式读取不冒充下一会话自动发现或WorkBuddy注册调用。原config/skills-lock与capabilities的8个上游来源清单保留固定语义，自有Skill/适配器执行状态见delivery-status和对应SKILL，不伪造一个上游Commit。

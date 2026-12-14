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

已验新稿、旧稿、英韩、版式反馈及Slidev两种本地主题的具体入口与限制统一见[交付状态](delivery-status.json)。上游全能力目录的pending不等于已验适配器不可用，也不能把一个适配器通过扩展为上游全部资源适配通过。Modular新Skill尚未建立；八项WorkBuddy宿主和真人标准试点仍未执行。

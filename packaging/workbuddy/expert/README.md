# 单专家最小试验说明（R01，现有工作区最小试验已验收）

2.0接续请按[runtime-guide.md](runtime-guide.md)作为入口增补，并查看[接收与维护手册](../../../docs/workbuddy-receiver-runbook.md)。保留原主体指令，不自动重写现有实例。以下R01源码、159文件包及实例指纹为历史记录，不代表本轮安装版本；新包以自身MANIFEST和外部SHA为准。一个预算同源双稿的真实宿主闭环已另留证；新对话恢复及完整八项/接收方不据此标通过。

这是私有专家指令草案，配合已有源码/Skill预览包使用，不是可直接上传市场的专家插件。已有私有实例完成Skill上传、界面发现及只读诊断，实际产物SHA已回读；仅验证现有工作区，不代表完整制作、分享或接收方环境通过。静态检查、Codex诊断和真实宿主分别留证。

## 文件和版本

- `agents/ppt-factory.md`：创建“我的专家”时提供的工作指令。客户端是否接受此文件作为导入格式尚未验证，不能直接承诺上传Markdown即可创建。
- `../releases/PPT-Factory-workbuddy-preview.zip`：159文件的固定源码/入口Skill，源码`f917464bd4e51b6b7a421b0fd9c1ff05be93f668`，SHA256为`c9032962b974d112741f8d8a414bf73bdf551052d68f7cbc0c60117e926af1b5`。
- ZIP不携带Python、Node、PowerPoint、第三方八项Skill或个人运行路径；也不包含新Modular组件。导入成功不等于接收方环境可运行。

## 安装和诊断边界

按[已有安装说明](../README.md)在客户端上传Skill，再按当前客户端“我的专家”创建流程使用工作指令。已存在同名专家时先核对，不覆盖；现有安装不重复执行。新安装、账号、费用、额外权限需用户确认。

先明确使用“ZIP中的factory副本”还是“用户选定的已有源码工作区”，不要在两处混合运行。前者从Skill实际安装位置定位，后者由用户指定可写目录；两者源码版本不同必须分别记录。本次最小试验复用已诊断的开发工作区，只能验证该环境，不能宣称干净安装或同事接收方已通过。

用选定根目录中的Python运行`packaging/workbuddy/bootstrap.py check`，仅检查、不安装；包自带环境没有Python时先说明缺项。必要时经用户指定`--python`和`--node-modules`复用已有环境，不扫描其他目录搜集依赖。诊断`ready`只说明本机依赖，不等于真实PowerPoint渲染或宿主通过。

最小宿主试验必须从WorkBuddy召唤专家，确认Skill可用，再由其执行选定根目录的实际诊断工具。记录源码ref、ZIP SHA、执行根目录、实际脚本SHA、版本、开始结束时间、工具结果和输出文件回读；保留截图时裁去账号及其他任务内容。Skill安装、专家召唤、实际工具调用三个结果分别登记。失败时记录具体步骤和原始错误，不把导入失败归咎于尚未发生的依赖检查。

## 升级和回退

本草案不自动更新。升级前保留旧ZIP及SHA、源码ref、工作指令副本和任务状态；新版本解压至独立目录，先检查依赖和最小宿主任务，再决定切换。旧任务不自动迁移或覆盖，输入、revision和文件SHA需重新核对；现有确认不能直接挪到新产物。

回退时切回已核验旧目录和对应角色指令，保留失败版本及证据，不删除或覆盖用户材料。客户端如何切换/禁用Skill及专家由实际界面验证，未经验证不承诺一键回退。私有分享和市场上架另行授权、分别验收。

## 官方资料

2026-12-14核对：[客户端专家](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Expert-Center)、[Skill入口](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)、[开放平台专家包](https://open.workbuddy.cn/docs/expert)。客户端创建和开放平台打包是不同交付路径；未生成插件manifest或作者资料，不把本目录标为已合格市场包。

## R01实际结果与未完成边界

2026-12-14用户在WorkBuddy私有专家执行诊断，源码029f02503f663e304aaecf9ad899ff7ded16e0da，doctor脚本SHA256 129c5197e202aa72cf140599d1095a5e76792265b435040abee744c414a288d1，输出SHA256 5d56ff355f8f47063daa40afe428d5c2a0d324e77c3de839f67b7473273655d2。实际输出ready、PowerPoint COM未执行；用户操作记录退出0、约0.512秒，这不是制作任务耗时。私有截图和运行路径不纳入公开包。

宿主使用Node22.23.4，原Codex诊断使用24.14.0；PptxGenJS/Playwright复用本机缓存，未验证可移植安装。客户端显示专家v1.0.0不代表项目目标1.0.0-rc.1已经发布。专家导出指令与当前源模板分别记录；这里修正的源模板不自动覆盖已创建实例。实例新增的内置工具和备用引擎尚未实测，禁止失败后自动降级；正式制作前需探测、明确选择并通过原有确认和QA门槛。R05再统一封装，不为最小诊断反复重建专家。

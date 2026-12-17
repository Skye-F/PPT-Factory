# WorkBuddy 安装与首次试用

2.0候选先看`factory/docs/workbuddy-first-release.md`。实际源码版本以本包根目录MANIFEST.json的source_commit为准；后文f917464及releases目录为历史预览，不代表当前包或已完成真实宿主验收。新候选增加限定指标PPT＋HTML联合交付；新JSON英韩增强仅内容层，界面仍中文。

安装包是本地源码及入口Skill；模型由你使用的宿主提供。包本身不包含账号、密钥、业务素材、Python/Node运行环境或PowerPoint。本地验证与WorkBuddy UI验收请查compatibility.json及发布清单，当前不宣称WorkBuddy已实测通过。

当前接收、只读恢复、升级回退和同事试用步骤见`factory/docs/workbuddy-receiver-runbook.md`；专家增补入口为`factory/packaging/workbuddy/expert/runtime-guide.md`。新版提供解压登记文件完整性检查及任务恢复诊断；只读核验通过不代表已部署到现有私有专家。预算同源双稿单场景真实宿主结果见factory/packaging/workbuddy/host-acceptance.json，完整矩阵/接收方/市场上架另验，后文历史预览说明保留历史语义。

1. 核对ZIP旁的SHA256，再用`python factory/packaging/workbuddy/build.py verify --package <ZIP文件>`核对文件清单。不要从未知来源运行脚本。
2. 在WorkBuddy的“专家·技能·连接器 → 技能 → 添加技能 → 上传技能”选择Skill ZIP，依宿主提示检查来源和权限。这是[官方当前入口](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)，核对于2026-12-06。若无法导入，保留错误与版本，使用源码工作区路径，不手改宿主私有配置。
3. 在新对话说：“使用PPT-Factory，先检查环境，用公开样例做三页工作计划。每次只问我一个关键问题，先看内容和样张再生成。” 若Skill不在当前对话可用，查看已安装/启用状态并新建对话。不能把手动解压当作宿主发现已通过。
4. 让助手只读运行`python factory/packaging/workbuddy/bootstrap.py check`。缺依赖先说明再确认安装。Python3.13/3.14、Node和PowerPoint由用户已有安装提供，不更改全局环境。

员工包和正确制作根目录按`factory/docs/employee-engine-startup.md`接续；employee_workspace.py只从固定新版ZIP建立新工作副本，不覆盖旧已安装Skill。缺tzdata也可运行诊断，核心链与可选上游Skill分别显示。存在性就绪不替代实际生成和渲染。

依赖安装采用独立步骤，已有环境不重复安装：`bootstrap.py base`只创建factory/.venv并安装最小Python锁；`bootstrap.py skills`使用已有install.py下载八项固定源码、保留第三方许可证，且该旧安装器还会安装完整Python锁，应先看其清单；`bootstrap.py node`只安装项目.runtime/node的精确Node锁，禁生命周期脚本、浏览器下载、audit和fund。首次依赖下载来自PyPI/npm/GitHub；不要自动执行这些安装步骤。Slidev另用config/slidev锁，详情见其README。

如要复用宿主随附库，环境检查可加`--node-modules <已有node_modules>`，以及`--python <已有虚拟环境python>`。这些参数只读，不把宿主绝对路径写入公共配置。bootstrap安装Node后首次创建本地config/runtime-paths.json；已有文件会保留并报告冲突。包移动后须重新检查运行路径。

任务都保存在factory/projects/，原稿另存工作副本，公开包/源码不收录用户业务文件。多人使用应分别复制到各自可写工作区。新对话直接说“继续PPT-Factory任务 <任务ID>”，入口读取state.json、确认记录和文件SHA。

正式交付需确认内容、设计和完整预览，并检查真实PowerPoint渲染、文字数字、保护对象、备注、字体图片及视觉。没有PowerPoint时写明“未执行真实渲染”。已有用户PowerPoint进程时不结束它。三页新稿、原稿更新和英韩本地化入口见routes.json；英韩译文需要模型或人工复核，不能用测试夹具冒充。完整讲稿和PDF按用户需求单独生成，不默认增加格式。

维护时固定源码ref重新打包，保留SHA、LICENSE、第三方来源和QA。业务材料不进Git。升级不自动更新全局Skill，不自动发布网站或上传源文件。回退时保留现用包与任务，另解压已核验旧包，不覆盖工作目录。

已构建的[WorkBuddy预览包](releases/PPT-Factory-workbuddy-preview.zip)、[SHA256](releases/PPT-Factory-workbuddy-preview.zip.sha256)与[发布清单](releases/RELEASE.json)可直接下载，无需自行打包。它是宿主验收前的预览包，源码固定f917464；通过70项软件回归不代表WorkBuddy实际导入通过。

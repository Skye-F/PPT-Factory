# PPT-Factory WorkBuddy首发候选使用指南

首发形态：我的专家中的单个PPT-Factory＋已安装底层Skill/本地工作区。现有专家显示v1.0.0不等于源码2.0候选已部署。先在个人工作区验证，再让一位同事接收试用；公开市场提交单独处理。

1. 保留旧包和现用任务。将新Skill ZIP作为新版本导入，或解压到全新可写目录；不要覆盖业务目录。
2. 核对MANIFEST.json中的source_commit、release_status和文件SHA。根SKILL.md定位factory，专家不能假设开发者E盘存在。
3. 运行包内packaging/workbuddy/bootstrap.py check，只检查现有Python/Node/字体/PowerPoint与脚本入口。缺依赖先报告，安装须另行确认，不更新全局环境。已有依赖允许复用，但接收方仍需实际检查。
4. 在WorkBuddy召唤PPT-Factory，先描述目标和素材。简单任务直接走相应路线；需要PPT＋网页时明确说“两种格式”，按guide保存任务状态与确认。
5. 检查内容、视觉样张与完整预览。正式交付只复制已批准版本，附成品、来源和质量限制。已有用户PowerPoint打开时等待空闲，不关闭进程。

使用场景：新稿、受保护的旧稿更新、原稿英韩版、只讨论内容；限定金额/比例可做三形态HTML或原生PPT＋HTML同源交付。原生文字、形状和表格可编辑；指标形状图不绑定Excel。新JSON英韩增强只覆盖内容，界面仍中文；专业译文和其他机器字体替代另验。

失败/恢复：保存任务ID、state.json/revision、失败步骤和日志。新对话说“继续PPT-Factory任务<任务ID>”，专家核对文件哈希后恢复；输入变动使旧批准失效。回退时另解压已验证旧包，保留现用任务，禁止用reset/clean删除工作。

当前真实验收清单仍在packaging/workbuddy/host-acceptance.json；历史导入/发现/诊断可引用原证据，其余项目逐项实测。包检查、CLI回放、角色配置均不能标记真实宿主通过。软件版本、包SHA、专家指令、截图和实际产物应对齐；没有做过的同事试用/耗时/效果对照不得补造。

具体操作与后续全项目优先级见[交付复测](2.0-delivery-retest.md)。未批准完整预览时可先在独立宿主任务真实prepare，不执行正式generate。两次重新制作与同一候选的固定SHA交付是不同检查，不能把文件创建时间差异当作模型效果差。

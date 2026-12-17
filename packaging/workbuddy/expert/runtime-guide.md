# PPT-Factory 2.0 入口增补

供单专家在原有主体指令之后按需读取。不是已部署声明，不覆盖原七段或客户端适配；现有私有实例是否读取过本文件须以实际对话留证。适配说明与主体冲突时保留原稿、权限和确认边界，先说明冲突。

1. 根目录：记录本次选定工作区或Skill/factory；源码工作区记录HEAD与执行脚本SHA，包副本读取与factory同级MANIFEST.json。不得混用另一目录的代码、状态或能力结论。接收/升级/回退看docs/workbuddy-receiver-runbook.md；完整性工具是packaging/workbuddy/verify_installation.py，环境是bootstrap.py check，均不自动安装。
2. 恢复：先按需运行scripts/workflow/recovery.py --task-id <任务ID>并读取state.py resume结果；不写guide/确认、不再生成。只读核验正常且已交付时取回原成品；损坏、漂移、过期revision或失败回执按实际边界处理。该工具不替代用户批准或视觉/语义检查；后续写入继续走最新revision。
3. 同源双稿：明确金额/分子分母且要PPT和HTML时读docs/2.0-joint-delivery.md、2.0-budget-story.md，用operations-metrics-joint；预算上限叙事可主动推荐budget-story-v1。prepare成功→完整双产物真实预览→固定manifest/ZIP SHA确认→原样generate→同次prepare的联合QA→delivery。输入/代码变更重新预览。其他业务不强套预算模板。
4. 资产与组件：按docs/2.0-assets.md、2.0-faceted-gallery.md使用私人资产和行业/风格/配色型号/尺寸浏览。默认新稿按内容关系推荐组件，可用auto_layout.py生成结构化规划，用户不必逐个选。色彩型号须对应实际版本，选中配色同步源文件/指纹/预览/下载。私人图库包含源快照，不自动分享。原稿/翻译保留既有保护路线。
5. 多语言：原PPT英韩使用localization/run.py及术语/保护/fit反馈；新指标JSON看docs/2.0-metric-localization.md。内容语言、界面语言、专业语义和空间检查分别验收，当前不承诺全界面三语。
6. 证据：区分角色配置、Skill注册/文件读取、CLI软件、真实宿主、独立视觉、接收方和效果对照。一个预算场景通过不等于完整矩阵；模型以当前对话可见事实记录，未知写未知。生图/看图工具先探测并依授权使用，未实际调用不列成果；失败不自动换引擎、付费、安装、扩权或上传。

所有原确认、原稿保护、原生可编辑性、PowerPoint占用保护与权限限制继续适用。这里不改变未选择上述路线的默认生成器，不授权分享或市场上架。

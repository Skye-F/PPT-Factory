# Modular UI：内容、布局和确认链

这是显式可选的新稿路线，原生主引擎仍是PptxGenJS。日常可说“这份新稿选择Modular，根据内容和素材排版”；不选择此路线时，原工作方式不变。旧稿定向编辑和英韩版继续各自的保护、映射和术语流程，不重做原稿。

## 内容与版式

内容模型见schemas/modular-ui.deck.schema.json。deck必须含title、brand、slides；每页含稳定id、title、page_type、data、notes、sources，可增加logic或明确component/variant。五类page_type分别是knowledge、software、comparison、full-result、data；逻辑与24类对应表在design-systems/modular-ui/layouts.json。data仍遵守components.json各组件的严格schema，不能悄悄补造来源、数据或成果。

自动选择先按页面类型和内容逻辑匹配；只有一个有效组件才可继续，多义时明确列出候选而不任意猜。用户指定组件/变体优先。未指定变体时，概念数量、问答轮次、层级规模、日历密度、真实素材和可容纳文字决定布局；图像优先完整展示，对比默认独立大图页。只对LayoutFitError容量不足尝试同语义变体；数据语义、来源和参数错误直接拒绝。线性流程不会因排不下偷偷变成闭环，闭环须明确选择。

每页保留品牌、原标题、备注、来源和完整语义数据；自动拆出的对比页另加前/后标签，不能丢页。中文布局名称用于页面和导航；内部ID、选择原因、被拒布局及原因记录在scene.decisions。外部页面的“公开示例”固定声明不会被无条件套在用户内容上。

## 配色、模板及素材

design.spec需显式style=modular-ui:v1和当前library_fingerprint。配色为override > 已确认palette > template颜色映射 > 无品牌示例。模板输入绑定本地path、精确sha256、明确theme（单主题可省略）及六角色roles；只提取颜色，不声称复制母版或模板字体。多主题未选择、未解析颜色和lumMod等变换明确拒绝，可由用户提供已复核的扁平颜色映射。

实际图像/视频路径和SHA必须列入asset_bindings。只读inspect给出建议设计、资源指纹、当前素材哈希及缺口，读取不等于确认。素材或模板换字节、组件实现/契约变化，必须重新确认设计并prepare；缺素材保留占位，新出现的真实素材也不能绕过原设计绑定。图片保比例、放大仅独立副本、每页单focus，素材范围与编辑性边界沿用M2。

## 接入现有任务

复用scripts/workflow/state.py创建任务及revision机制，不新建另一套状态。内容确认数据为content.data.deck；通过inspect取得建议后，以resource_id=modular-ui:v1和同一fingerprint显式select，再由用户确认design.data.spec。下列为维护者/Agent入口，普通用户无需手工操作：

```powershell
.venv/Scripts/python.exe scripts/modular_ui/run.py inspect --task-id <任务ID>
.venv/Scripts/python.exe scripts/modular_ui/run.py prepare --task-id <任务ID> --expected-revision <当前版本> --run-id <独立运行ID>
```

prepare写入全新preview子目录：scene.json、preview.html、candidate.pptx、objects.json、日志、真实渲染及manifest.json。默认必须完成真实PowerPoint且无文字溢出；已有PowerPoint进程时停止，不关闭用户文稿。--html-only仅为探索，工具栏明确不能正式交付。正常预览包含页面标题导航、原尺寸查看和实际PowerPoint渲染链接；HTML是近似预览，完整确认应依据实际渲染。

用户确认prepare返回的manifest_path、manifest_sha256、candidate_sha256后，写入原有preview确认，再执行：

```powershell
.venv/Scripts/python.exe scripts/modular_ui/run.py generate --task-id <任务ID> --expected-revision <当前版本> --run-id <新交付ID>
```

generate复用scripts/adapters/approved.py门禁：manifest必须来自已登记成功的modular-ui:prepare、当前输入与资源相同、所有产物哈希有效、真实渲染通过。正式文件复制已批准候选，不重新排版；临时文件和最终回读均核对固定的批准SHA。旧pptxgenjs入口仅委托同一门禁，默认能力名/模型/调用方式不变，不加载Modular新路线。

## 失败与边界

失败回执记录具体阶段和错误，保留候选及failure.json，不删除原内容/确认或覆盖别的文件。同输入失败运行可用同ID重试并增加attempt；已成功运行只能校验后复用，不覆盖。内容/设计改变由TaskStore使后续确认失效。最终delivery仍需原QA门禁，生成成功不等于任务已完成。

浏览器、PowerPoint、原生对象、视觉、独立复核和真实WorkBuddy分开记录。自动化夹具中的确认不代表用户批准；M3通过不代表M4自然语言引导、新Skill发现、M5培训应用或WorkBuddy完整宿主通过。手机fit为缩略浏览，原尺寸模式可横向查看，不承诺小屏缩略正文可读。

# Slidev 本地适配器

输入为确认后的 JSON：`confirmed: true`、`title`、`theme`（default/seriph）、`slides`（每页 title/body 数组/notes，可选 visual=none/gradient 装饰预设）。只生成受控文本与固定装饰，拒绝未知字段及任意CSS。外部 Markdown/Vue 可执行代码，必须另行审查，不能直接代入本入口。

使用 config/slidev 的精确锁文件，在项目隔离 runtime 执行 npm ci --ignore-scripts --no-audit --no-fund。先设 PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1，复用现有 Edge，禁止全局安装。首次下载需要网络。运行前检查 Node>=22.22，CLI 与两种主题版本必须匹配。

`run.py prepare --source <confirmed.json> --output <projects/任务/preview/新目录> --runtime <已安装runtime>`，再 `run.py export --workspace <目录> --format pptx-editable --browser <Edge路径>`。图片式另选 pptx。Python 使用项目 .venv。`serve()`供宿主启动预览；127.0.0.1绑定、仅关闭本次服务、写出端口释放记录。MCP、录制、远程字体/资源关闭，不发布网站。

确认输入与生成Markdown的SHA绑定，变更后必须重新prepare，已有成品不会覆盖。导出日志保留逐页回退与字体说明，report统计原生文字、图片、形状和备注。pptx-editable并不保证每页全原生，SVG、渐变、复杂CSS等可栅格化；正式交付还需PowerPoint渲染、字体及视觉核对。使用系统字体替代主题默认远程字体，动画降级为静态页面，with-clicks=false避免重复页。

官方Skill的上游全局安装、MCP、远程控制和部署示例均不自动执行。优先遵守本项目规则。

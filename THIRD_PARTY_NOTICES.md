# 第三方组件

安装器按 [固定版本](config/skills-lock.json) 从各自上游下载，包内保留许可证和声明。归藏为 AGPL-3.0。PPT Master 的图标、音频和部分数据具有附加声明，请查阅包内对应的 NOTICE。Python 依赖由 PyPI 获取并适用各自许可证。

本仓库收录的完整 Slidev 官方 Skill 适用 MIT，原许可证保存在 `.agents/skills/slidev/LICENSE`，固定源码与审查见 `config/slidev/sources.json`。Slidev CLI 和两种主题的许可副本及 npm 完整性锁保存在 `config/slidev/`；它们的运行环境不随源码包分发。

WorkBuddy 预览包只含固定提交的公开源码及声明，不包含八项另行下载的第三方 Skill、用户业务目录或运行环境。PptxGenJS 4.0.1 为 MIT，Playwright 1.62.1 为 Apache-2.0，版本与来源见 `packaging/workbuddy/runtime/`。实际下载的各个依赖及其传递依赖均保留各自许可；项目原创内容的 MIT 声明不替代第三方许可。

# 员工模板包与制作引擎接续

模板网页能读到文件，并不意味着工厂引擎已就绪。模板分发包根目录没有README.md/config/scripts等是正常的，不能把它直接当制作根目录；已安装旧Skill找到f917464也不表示已更新到当前版本。

## 当前开发电脑无需重装

本机已有E:\09 PPT-Factory及其.venv，环境诊断实际通过。WorkBuddy先关联用户指定源码目录，再明确使用该目录和其中的Python；不要静默切回~/.workbuddy/skills中的旧factory副本。只读核验实际脚本和源码版本，COM/真实渲染仍分别检查。开发者路径只适用于该已选电脑，不写进通用员工指令或公共配置。

## 新员工的独立工作副本

1. 从员工包的AI工具中取得本轮明确固定的新版Skill ZIP和SHA；不要复用旧f917464。
2. 用可信诊断工具执行employee_workspace.py create --package <固定ZIP> --expected-sha256 <完整SHA> --output <新目录>。这是源码复制，不安装依赖、不改已安装Skill/专家。
3. 新目录的WORKSPACE.json记录版本；真正制作根目录为它下面的factory，任务在factory/projects。关联模板目录和这个制作目录，资源只读、工作副本另存。
4. 先运行employee_workspace.py check --workspace <新目录>。缺tzdata等不应崩溃，而应返回incomplete与逐项缺项；ready只说明列出的存在性，不代表COM/视觉或宿主通过。
5. 若本人已有可用运行环境，可经明确选择使用bind-runtime绑定现有Python与Node模块。只创建新工作副本内的config/runtime-paths.json和RUNTIME.json，写后重查；不安装、不改变全局环境。不存在的路径不猜测、不扫描其他私人目录，不覆盖旧绑定。
6. 确需安装时，plan-install只给出最小锁定依赖计划。经用户确认后才在factory/.venv和factory/.runtime/node安装；不装第三方Skill全集、不下载浏览器、不改全局Python/Node。支持现有Python3.13/3.14，实际选定版本仍需验证。Playwright、PptxGenJS和Python依赖按现有锁文件，不自动升级。

## 能力与确认

环境报告把核心工具链、可选上游Skills、真实PowerPoint、视觉/语义和宿主分开。核心链就绪不代表缺失的ppt-master等能力已安装，任务用到时如实说明。环境未就绪可以讨论内容，但不能承诺能正式生成，不能失败后自动改用宿主内置PPT引擎绕过原QA。

跨根目录源模板先复制进本次任务inputs并核对SHA，原稿不变；保存内容/设计/完整预览确认后按固定版本交付。用户要求只读不写时，结果只在对话中报告，不额外创建工作日志；获准保存QA日志时明确记录该项写入。

源码目录、实际Python和Node解析路径以本轮探测为准。新工作副本和运行绑定不会自动部署到原私有专家；必须在真实WorkBuddy中指定正确根目录并留证。新同事的实际安装/召唤/生成/交付仍须单独验收。

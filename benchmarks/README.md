# 用户试点：先记录，再比较

当前只有公开试点工具与软件能力证据，真实员工四臂试点尚未执行，不能声称节省时间、降低成本或获得用户好评。

使用同一个公开数据集，在WorkBuddy中分别测试原生能力、固定专业提示词、S05稳定参考版本、已发布升级版。每组独立新对话、相同模型版本/附件/时限，轮换顺序并记录使用熟练程度。不要修改现用工作区来切换S05；需要历史版本时解压到独立目录，检查依赖并保护用户PowerPoint。protocol.json中的30分钟是建议，正式开始前统一冻结，不能看完结果后调整目标。

`python benchmarks/run.py prepare --output projects/<试点>/inputs`生成三类公开合成任务、旧稿/译稿源PPTX、术语和输入哈希。三页新稿、只改第二页的表格图表与正文、分别生成英韩版，均有明确约束。所有对照复用同一份生成结果，不能为每组重新生成附件造成SHA不一致。

计时与留证：`start --dataset <目录> --record projects/<试点>/run.json --case new_deck --arm workbuddy_native --model <真实模型版本> --host <宿主及版本> --participant P01 --minutes 30`。收到任务即start；中间用`event --record ... --kind question|confirmation|revision|error|recovery|review`记录实际事件。等待、生成、修订和检查都计入总耗时，另记人工活跃分钟。

完成后准备质量复核JSON，字段为approved、匿名reviewer、actual_powerpoint、visual_review、semantic_review（布尔）、data_errors、term_errors、major_layout_errors（非负整数）、protected_unchanged（布尔）、rating（1—5）。本地化另列languages为en/ko。用`finish --record ... --outcome usable --artifact <PPTX> --review <复核.json> --active-minutes <实际值>`，韩英两个--artifact；费用可用`--cost <实际账单金额> --currency CNY`填写，没有就保留unknown，各币种分别统计。失败或超时用failed/incomplete，仍计入结果，不剔除失败样本。

`summary --dataset <目录> --records <记录目录> --output <新JSON>`只汇总真实human_pilot且已完成记录，按操作者/模型/宿主/时限/输入SHA分组。缺格、失败和未知成本如实列出，未完成12格时不计算提升比例。匿名评价是参与者声明，文件哈希和结构检查不能自动证明评价真实或语义正确。保留原始记录供复核。

回归测试必须带--test-fixture并被报告排除。70项软件回归与PowerPoint输出证据来自S12交接，它们证明运行链路，不是12格人类试点。完整试点之前的对外材料只引用已验证能力和明确限制。

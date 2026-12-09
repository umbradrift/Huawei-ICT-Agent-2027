# 中文记忆向量查询验证

## 验证目标

跑通「简述和详述分别向量化 → 写入 SQLite → 关闭数据库并重新打开 → 查询返回简述与 ID → 按 ID 展开详情」。用 20 条合成中文记忆，其中有同名实验报告、已提交与未提交版本，以及同主题但答不上问题的记录。查询和预期命中在运行前记录在 [fixture.json](../experiments/memory-vector-retrieval/fixture.json)。

约束保持简单。用同一个模型对短查询只编码一次。每个候选的简述向量和详述向量各算一次余弦相似度，双索引模式取较高的分数。小样本逐条计算相似度，最多返回 3 条卡片。已知项目范围使用 SQLite 条件过滤。所有数据和请求都在本机。

## 实测

环境为 Linux、CPU 2 线程、llama.cpp b13098。使用社区 `ritrieve_zh_v1.Q4_K_M`，输出未归一化的 1024 维平均池化向量后，接上游 Dense 投影和最终归一化，校验为 1792 维。成功保存并重新打开 20 条记忆、40 个向量。首轮建索引用 **5.22 秒**，9 条查询耗时中位数 **95 ms**，包括本机向量请求和 SQLite 排序。

| 检索方式 | Top-1 | 正确记忆进前 3 |
| --- | ---: | ---: |
| 只检索简述 | 4 / 8 | 7 / 8 |
| 简述和详述分别索引 | 5 / 8 | 8 / 8 |
| 双索引加项目范围 | 3 / 4 | 4 / 4 |

最后一行只统计已有已知项目范围的 4 个正例。双索引在同一子集也是 3/4 和 4/4。范围过滤能移除跨课程的候选，同课程内的语义歧义仍需单独处理。

- **详述确实有用。** 回执尾号 `K7RX` 只出现在详情里。只索引简述时正确记录 `M03` 未进前 3。双索引中，`M03` 排第一，返回卡片中仍无回执细节。按这个 ID 展开可看到文件名和原始编号。
- **前 3 命中仍需要选择。** 问真正交上去的是哪一版时，双索引把未提交的新稿排第一、提交记录排第二。已知课程也无法区分同课程的两份文件。验收脚本按预先标注的 ID 展开，尚未评估大模型是否会从候选中选对。
- **高相似分不代表有答案。** 问实验三得多少分，首位候选分数约 0.804，但库中只有提交回执，没有评分证据。本轮记录了这个反例，拒答和证据判定留给后续验证。

本轮结论为向量化、持久化、检索与展开展示均可行。准确率来自合成小样本。后续用同一批数据测「从已找到的记忆沿实体和显式关系追到提交证据」，并把大模型选择与缺证据判定单独计分。

## 复现

准备 Python 3 与 NumPy、[llama.cpp b13098](https://github.com/ggml-org/llama.cpp/releases/tag/b13098)、[Q4 GGUF 文件](https://huggingface.co/mradermacher/ritrieve_zh_v1-GGUF/blob/main/ritrieve_zh_v1.Q4_K_M.gguf) 及 [上游 2_Dense/model.safetensors](https://huggingface.co/richinfoai/ritrieve_zh_v1/blob/main/2_Dense/model.safetensors)。实验使用的两份权重文件 SHA-256 如下：

| 文件 | SHA-256 |
| --- | --- |
| Q4 GGUF | `23c41c81be613f14e2984c2b919d5f2ced055e93ea2ec2a20fcca4042bb06db0` |
| Dense 投影 | `f52706b282b5c45aff98006a3bc3e7a5a7d45f9623c0877b746598e39823f836` |

从仓库根目录运行。临时数据库会在运行结束时清理，结果以 JSON 输出。具体路径换成已下载文件的位置。

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 experiments/memory-vector-retrieval/verify.py \
  --llama-server /path/to/llama-server \
  --model /path/to/ritrieve_zh_v1.Q4_K_M.gguf \
  --projection /path/to/2_Dense/model.safetensors \
  --threads 2
```

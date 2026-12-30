# 正式基线对照：Naive Full Rebuild、Hash/CDC 与 DeltaRAG（2026-12-30）

对应 Roadmap「**基线**」里程碑：将朴素全量重建（`naive_full_rebuild`）与纯内容哈希/FastCDC 增量管线（`hash_fixed_window`、`fastcdc_hash_only`）提升为与 `deltarag_incremental` 同口径的一等对照臂，避免仅与高成本图谱方案比较而高估增量收益。

- 复现命令：
  ```sh
  uv run --extra dev python benchmarks/run_formal_baselines.py --repeats 2 --output benchmarks/evidence/formal-baselines-2026-12-30.json
  uv run --extra dev python -m pytest -q tests/test_formal_baselines.py
  ```
- 证据文件：[benchmarks/evidence/formal-baselines-2026-12-30.json](../benchmarks/evidence/formal-baselines-2026-12-30.json)

## 1. 五版受控 50 页 PDF 演进（v2–v5 累计 4 次更新）

四条基线共用同一双时态存储层与验证断言，所有版本快照与引用校验均为 `100%` 通过。

| 对照臂 | 4 次更新中位总耗时 | 重解析页数 | 跳过页数 | 实际嵌入条目数 | 相对 `naive` 耗时 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `naive_full_rebuild` | 849.11 ms | 205 | 0 | 448 | 1.00× |
| `hash_fixed_window` | 694.30 ms | 205 | 0 | 14 | 0.82× |
| `fastcdc_hash_only` | 680.42 ms | 205 | 0 | 14 | 0.80× |
| `deltarag_incremental` | **310.13 ms** | **7** | **198** | **14** | **0.37×（2.74× 提速）** |

## 2. 长文头部插入边界级联测试

在约 90 句连续长文头部插入 1 句修订声明，对比固定字符窗口与 FastCDC 的抗边界漂移能力：

| 对照臂 | 中位耗时 | 复用块 / 复用率 | 实际嵌入条目数 |
| :--- | ---: | ---: | ---: |
| `naive_full_rebuild` | 24.15 ms | 0 / 0.00% | 14 |
| `hash_fixed_window` | 21.41 ms | 0 / 0.00% | 18 |
| `fastcdc_hash_only` | 10.72 ms | 12 / **92.31%** | **1** |
| `deltarag_incremental` | **9.97 ms** | 12 / **92.31%** | **1** |

## 结论与归因

1. **只靠精确内容哈希缓存就能砍掉 96.9% 的 PDF 嵌入调用（448 → 14）**：这说明在局部小改场景下，绝大部分嵌入节省来自内容去重，不应全部归功于复杂管线。
2. **DeltaRAG 相对纯 Hash+CDC 的独立增量贡献集中在两处**：
   - 在多页 PDF 修订中，**Stage-0 页级跳过**将重解析页数从 `205` 降至 `7`（−96.6%），端到端耗时相对 `fastcdc_hash_only` 再提速 **`2.19×`**（在重型 PDF 解析器如 Docling/MinerU 下该差距会进一步放大）；
   - 在长文本头部插入场景中，**FastCDC** 消除了 `hash_fixed_window` 的 `0%` 边界级联失效，将块复用率保持在 **`92.31%`**（嵌入 `18 → 1`）。

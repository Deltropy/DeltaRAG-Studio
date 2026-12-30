# DR-MF-02 / 03：同一组文档，哪些入口真的执行过滤？

对应 [#89](https://github.com/Deltropy/DeltaRAG-Studio/issues/89) 和 [#90](https://github.com/Deltropy/DeltaRAG-Studio/issues/90)。仅诊断 v0.3.12，不修改接口。**在调用方确认实现前，需要属性过滤时用普通 REST search；不要把 metadata_filter 当成授权机制。**

## 复现

安装开发依赖后，在仓库根目录运行：

```sh
uv run --extra dev python -m benchmarks.run_dr_mf_transport
uv run --extra dev python -m benchmarks.run_dr_mf_transport --require-support
uv run --extra dev pytest -q tests/test_dr_mf_transport.py tests/test_metadata_filter.py tests/test_routed_retrieval.py tests/test_mcp_readonly_client.py
```

前两条启动临时 SQLite Studio、回环 HTTP 和官方 MCP 客户端，使用 mock 嵌入，关闭重排。注册临时账号，两个文档均可读；MCP 使用仅可检索和时间回查的临时密钥。JSON 只输出合成文档代号和差异路径。对照失败时探针报错；基线模式允许存在差异，严格模式在差异清零前退出 1。不要把基线退出 0 解释成已经支持。

## 观测结果

A、B 分属两个部门，2020 年生效；历史查询在 2021 年。比较不同 lineage 的集合，不比较得分或排名。

|入口|不传|dept=A|dept=Z|缺字段|非法 contains|
|---|---|---|---|---|---|
|REST search 当前 / 指定时点|AB|A|空|空|422|
|REST retrieve auto / corpus_hybrid|AB|AB|AB|AB|AB|
|MCP search_latest、time_travel_search、routed_search|AB|AB|AB|AB|AB|

五个被测入口各有四项调用差异，另有三个 MCP inputSchema 未声明该字段，共 **23 项检查不一致**，不是 23 个独立缺陷。路由请求模型反序列化后已不含该字段；MCP 是在 tools/list 后显式传参实测，不能推断所有客户端 UI 都允许发送。所有文档在同一授权范围，没有据此推断越权。

## 从诊断到验收

- 先验证普通检索已有的截断前过滤、元数据修订与双时态回查（见 test_metadata_filter.py）。当前探针的历史对照不含回溯修订，不能独立证明记录时间语义。
- 路由：条件必须进入候选集和缓存键，不可先取 top-k 再裁剪。下钻、混合、比较、跨集合和 merge_evidence 需单独证明过滤覆盖，未支持时显式拒绝。不得用空结果掩盖错误。
- MCP：声明 schema 和实际执行缺一不可。非法谓词须明确报参数错误；拒绝合法谓词不等于支持。历史过滤与 at_time、as_known_at 对齐；routed_search 还需依赖路由侧验收。
- 严格模式仅覆盖上表，不能替代 PostgreSQL、独立授权与高基数截断测试。保持两项议题开放。

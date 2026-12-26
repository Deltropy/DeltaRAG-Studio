# 品牌一致性检查

[tests/brand.json](../tests/brand.json) 记录主仓当前对外使用的产品名、组织名、官网、产品页、GitHub 仓库和官方云。它只供测试读取，不参与应用配置。组织官网和产品页是不同入口；About 只展示组织官网。不要从运行时代码反向生成这份基准，否则多处一起改错也会通过。

## 本地验证

在仓库根目录安装项目现有的开发依赖后运行：

```sh
uv run pytest -q tests/test_brand_contract.py tests/test_cli_login.py tests/test_release_check.py
pnpm --dir frontend test src/lib/brand.test.ts src/pages/LandingPage.loading.test.tsx src/components/settings/AboutOverview.test.tsx
```

[现有 CI](../.github/workflows/ci.yml) 的后端 pytest 和前端 Vitest 会自动发现这些测试。检查本身不访问官网、GitHub 或云服务，不需要凭据，也不触发发布。

- **文档**：分别核对各语言 README 的标题、署名、Release 徽章、导航（组织、产品、云、GitHub）和 `login` 省略 `--host` 的说明。新增 `README.<语言>.md` 会自动加入。导航和登录段落分开验证，一处正确不能抵消另一处错误。
- **客户端**：检查前端实际导出的名称和链接、浏览器与 PWA 元数据、CLI 默认登录目标、两个 Demo Compose 的默认工作区名。远程上下文仍可使用自托管地址。
- **分发**：检查 Python 包的描述和项目链接、GitHub 更新检查及仓库信息地址、Release 与 PyPI 工作流的仓库条件。这里验证的是主仓配置，不要求贡献者的 fork 改名。

## 维护与复现

例如在临时工作树中只改动 `README.zh-CN.md` 的登录段落，保留页首链接。运行 `uv run pytest -q tests/test_brand_contract.py -k zh-CN` 应报告 `README login default`，恢复后通过。

正式调整品牌或地址时，在同一 PR 中说明依据，更新基准及受影响的公开入口。若改变导航结构或文档语法，同步更新对应字段的提取逻辑。不要为消除报错批量改写历史版本记录、旧镜像迁移规则、包名、命令、环境变量、自托管示例或第三方链接。

# DR-SSO-02｜强制模式与 Keycloak 分层验收

[议题 #15](https://github.com/Deltropy/DeltaRAG-Studio/issues/15) · [现有企业 OIDC 说明](ENTERPRISE_OIDC.md)

**两组独立测试，不构成企业环境端到端验收。** v0.3.12 已有 `force_sso` 和 `admins_keep_password`。本次不新增配置项，不修改认证逻辑。

## 1. Studio 会话策略

`uv run --extra dev python -m pytest -q tests/test_workspace_sso.py tests/test_sso_options.py`

新用例使用真实 Studio HTTP 服务和测试 IdP。在临时企业工作区验证同一成员的三次新登录：启用前成功；试登录成功并启用强制模式后，新的密码登录被拒绝且未建立会话；关闭策略后，重新登录并进入工作区成功。关闭普通管理员密码例外时，由所有者新登录执行恢复。沿用 SQLite 和企业栈 PostgreSQL 夹具；跳过不是通过。

## 2. 真实 Keycloak 的本地协议演练

准备一份经校验、未配置的 Keycloak 发行包，设置 JDK 21 的 `JAVA_HOME`，并确保 PATH 有支持 `-addext` 的 OpenSSL。请使用干净发行目录，勿使用现有服务、生产配置或自定义插件。示例在 macOS、Keycloak 26.8.4、OpenSSL 3.6.4 上验证：

```sh
uv run --extra dev python -m benchmarks.run_dr_sso_02 /path/to/keycloak-26.8.4
```

脚本复制发行文件到临时目录，创建随机本地测试凭据、临时 TLS 证书和独立测试 realm，仅监听回环地址。使用 Studio 的授权 URL 构造与 ID Token 校验逻辑，执行用户登录、state 核对、S256 授权码交换、JWKS/RS256 验证和错误 nonce 拒绝。测试客户端只信任本次证书；不访问示例回调域名，不修改系统信任或原始发行目录。结束时停止子进程、清理临时文件。演练依赖 Keycloak 默认登录表单，非生产浏览器兼容性保证。

Studio 默认不访问私网 IdP。本演练由独立测试客户端执行发现、交换和取钥，**不**改写 Studio 地址校验，也不证明其服务端发现、回调及账号绑定已与该 IdP 全链路接通。

## 3. 仍需企业管理员验收

用真实可达的 HTTPS IdP 和独立测试租户，事先确认试点范围、应急所有者和恢复窗口。记录发行版本、授权策略版本、测试角色、预期与实际结果及经脱敏的审计事件；不记录密码、密钥、授权码或原始令牌。逐项核对显式绑定、已有会话策略、不同登录渠道、跨工作区隔离、API Key 例外、退出与撤回、所有者应急恢复。未获得真实环境验收前保留议题开放。

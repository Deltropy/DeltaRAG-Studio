const release = { version: "v0.3.8", date: "2026-12-17", tag: "" };

export const release038 = {
  zh: {
    ...release,
    items: [
      "相同的 Markdown，包括只改行尾，保持当前文档版本。标题、格式、元数据、有效期或嵌入模型变了仍会升版。",
      "Git 推送会导入全部受支持文件。超过 5000 个受支持文件时整库拒绝，不导入也不删除。入库失败时推送返回 HTTP 500。",
      "目录同步在版本没有确认时以退出码 7 结束，该文件的清单不前进。指向目录外的符号链接会在上传前停下。",
      "`deltarag doctor` 报告配置文件、SQLite 备份提示，以及凭据文件是否只限所有者读取。钥匙串写入失败时，密钥落到权限 0600 的本地文件。",
      "`deltarag eval` 拒绝把 DeltaRAG 主目录当作评估目录。发布说明会写上 wheel 和源码包的字节数。",
    ],
  },
  en: {
    ...release,
    items: [
      "Repeating the same Markdown, including a line-ending-only change, keeps the current document version. A title, format, metadata, validity, or embedding-model change still creates a version.",
      "A Git push imports every supported file. A repository with more than 5000 supported files is refused as a whole. A push whose ingest fails returns HTTP 500.",
      "A directory sync exits 7 when a bound file was written but its version was not confirmed. A symlink that points outside the directory stops the sync before any upload.",
      "deltarag doctor reports the config file, a SQLite backup hint, and whether the credential file is owner-only. A keychain write failure stores the key in a mode 0600 file.",
      "deltarag eval refuses the DeltaRAG home. Release notes record the byte size of the wheel and the source archive.",
    ],
  },
  ja: {
    ...release,
    items: [
      "同じ Markdown は、改行だけの変更を含めて、現在の文書バージョンを保ちます。タイトル、形式、メタデータ、有効期間、埋め込みモデルが変わったときは版が増えます。",
      "Git の push は対応ファイルをすべて取り込みます。対応ファイルが 5000 を超えるリポジトリは全体を拒否します。取り込みに失敗した push は HTTP 500 を返します。",
      "バインドしたファイルは書けても版が確定しないとき、ディレクトリ同期は終了コード 7 で終わり、そのファイルのマニフェストは進みません。ディレクトリの外を指すシンボリックリンクはアップロード前に拒否します。",
      "deltarag doctor は設定ファイル、SQLite のバックアップ、資格情報ファイルが所有者だけ読めるかを報告します。キーチェーンへの書き込みに失敗すると、権限 0600 のファイルに保存します。",
      "deltarag eval は DeltaRAG のホームを評価ディレクトリに使えません。リリースノートには wheel とソースアーカイブのバイト数を記録します。",
    ],
  },
};

const current = { version: "v0.3.9", date: "2026-12-24", tag: "" };

export const previousReleaseNotes = {
  zh: {
    ...current,
    items: [
      "新建 Markdown 文档时可填写 `department` 等属性。编辑器支持修改属性、恢复草稿，在版本对比页可以核对字段变化。若其他人已提交新版，旧版提交会返回 HTTP 409，方便先核对再修改。",
      "在文档列表筛选多版本或含视觉内容的文档，直接进入单篇检索。最新和历史时点的文本检索支持按属性等值、集合和日期范围筛选。附图检索也会保留所选文档范围。",
      "固定一组结果作为对照，调整查询后查看共同、新增和移除的命中。可打开变更章节的新旧正文，或将两次请求与结果导出为 JSON。导出文件可能包含文档原文。",
    ],
  },
  en: {
    ...current,
    items: [
      "Add attributes such as `department` to a new Markdown document. Edit them in Studio, restore them from a draft, and inspect what changed between versions. A stale submission returns HTTP 409 so you can review the latest version.",
      "Filter documents by revision count or visual content, then search within a document. Latest and point-in-time text searches accept metadata filters for equality, lists and date ranges. Image searches retain the selected document.",
      "Pin a result, change the query and compare shared, added and removed hits. Open both versions of a changed section or export the requests and results as JSON. Exports may contain document text.",
    ],
  },
  ja: {
    ...current,
    items: [
      "新しい Markdown 文書に `department` などの属性を追加できます。編集、下書きの復元、版ごとの差分確認に対応しました。ほかの人が先に更新すると、古い版からの送信は HTTP 409 になります。",
      "複数の版や画像を含む文書を絞り込み、文書内を検索できます。最新と過去の時点のテキスト検索では属性の一致、リスト、日付範囲を指定できます。画像検索でも選択した文書を維持します。",
      "結果を固定し、次の検索で共通・追加・削除された項目を確認できます。変更した節の新旧の版を開くか、両方のリクエストと結果を JSON に出力できます。出力には文書の本文が含まれる場合があります。",
    ],
  },
};

const latest = { version: "v0.3.11", date: "2026-12-30", tag: "Current" };

export const rcReleaseNotes = {
  zh: {
    ...latest,
    items: [
      "部署脚本按版本标签自动选择官方 GHCR 镜像源（`v0.3.8` 及以前走旧库，`v0.3.9` 起走新库），修复跨仓库升级失败后的回滚与重试计数。",
      "对齐 PyPI、GitHub Release 与 Docker 安装说明：发布包内 Compose 要求显式 `DELTARAG_IMAGE` 避免静默回退 `latest`，单容器示例默认仅绑定本机回环地址。",
      "全面升级 `deltarag` CLI：对齐表格与检索卡片输出、`NO_COLOR` 支持、拼写纠错、常用别名与短参数、多 Shell 自动补全，以及一键安装 Agent Skill 的 `deltarag skill` 命令；同时接入 Windows 凭据 ACL 保护与 `windows-latest` CI 冒烟。",
    ],
  },
  en: {
    ...latest,
    items: [
      "Deployment scripts select the official GHCR namespace by tag (`v0.3.8` and earlier from the legacy path, `v0.3.9+` from the current path) and fix cross-registry rollback and retry accounting.",
      "PyPI, GitHub Release, and Docker install guides are aligned: release Compose bundles require `DELTARAG_IMAGE` instead of silently falling back to `latest`, and single-container examples bind to loopback.",
      "Modernized the `deltarag` CLI with aligned tables and search cards, `NO_COLOR` support, typo suggestions, aliases, shell completions, `deltarag skill` for one-command Agent Skill installs, plus Windows `icacls` ACL protection and `windows-latest` CI smoke tests.",
    ],
  },
  ja: {
    ...latest,
    items: [
      "デプロイスクリプトがバージョンタグに応じて公式 GHCR リポジトリを自動選択し（`v0.3.8` 以前は旧パス、`v0.3.9` 以降は新パス）、リポジトリ横断アップグレード失敗時のロールバックと再試行計測を修正しました。",
      "PyPI・GitHub Release・Docker の導入手順を統一しました。リリース用 Compose パッケージは `DELTARAG_IMAGE` を必須化して `latest` への暗黙フォールバックを防ぎ、単一コンテナ例はローカルループバックのみにバインドします。",
      "`deltarag` CLI を刷新し、整形テーブル・検索カード・`NO_COLOR` 対応・タイポ提案・シェル補完・Agent Skill を導入できる `deltarag skill` コマンドを追加しました。Windows の `icacls` ACL 保護と `windows-latest` CI スモークテストにも対応しています。",
    ],
  },
};

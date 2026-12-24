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

const latest = { version: "v0.3.10", date: "2026-12-24", tag: "Current" };

export const rcReleaseNotes = {
  zh: {
    ...latest,
    items: [
      "本地 BM25 对同分结果优先展示章节路径或正文中包含完整查询的片段，保留大小写和标点。例如，搜索 `AB-12` 时，同分的 `AB/12` 会排在后面。无需重建索引。",
      "在概览页筛选最近 100 条更新，直接预览历史正文。阅读器、版本对比和目录之间的链接会保留版本，刷新或后退后仍能查看原来的修订。",
      "恢复 DeltaRAG Studio 名称，更新概览页棱镜动画。请求失败时可重试，只读用户不会看到导入和优化操作。",
    ],
  },
  en: {
    ...latest,
    items: [
      "Local BM25 breaks score ties in favor of a literal query in the section path or body, preserving case and punctuation. For example, `AB-12` ranks ahead of an equally scored `AB/12` when you search for `AB-12`. No reindexing is required.",
      "Filter the latest 100 updates and preview older text from Overview. Links between the reader, version diff and outline keep your revision across refresh and back navigation.",
      "The DeltaRAG Studio name is restored. Overview has a new prism animation, retries for failed requests and read-only views that hide import and optimization actions.",
    ],
  },
  ja: {
    ...latest,
    items: [
      "ローカル BM25 では同点の場合、節のパスまたは本文に検索語がそのまま含まれる結果を優先します。大文字と小文字、記号を区別し、`AB-12` の検索では同点の `AB/12` より `AB-12` が先に表示されます。再索引は不要です。",
      "概要で直近 100 件の更新を絞り込み、過去の本文を確認できます。閲覧、版の比較、目次の間を移動しても、再読み込みや戻る操作をしても選択した版が保持されます。",
      "名称を DeltaRAG Studio に戻し、概要のプリズムアニメーションを更新しました。失敗したリクエストは再試行でき、読み取り専用の利用者にはインポートと最適化の操作が表示されません。",
    ],
  },
};

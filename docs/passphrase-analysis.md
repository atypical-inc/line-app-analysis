# LINE EDB パスフレーズ解析レポート

## 結論

**パスフレーズはサーバーから取得される値であり、ローカルのみでの導出は不可能。**
**ブルートフォース（128bit全探索）も計算量的に不可能。**

→ **唯一の現実的手段: ターゲットPCでLINE起動中にメモリダンプを取得すること。**

---

## 解析で判明した事実

### 1. パスフレーズの正体

| 項目 | 値 |
|---|---|
| パスフレーズ | `b7102de444c0bf031c005b73a2135741` |
| 形式 | 32桁hex (128bit, MD5ハッシュ長) |
| ネットワーク上の形式 | `b7102de444c0bf031c005b73a2135741mse` (末尾に`mse`) |
| 関連ユーザーMID | `u6e72c8a883982204df0bb36a895077b1` |
| メモリダンプ内出現回数 | 11回（ネットワーク通信バッファ、DB接続コンテキスト） |

### 2. 鍵導出フロー（メモリダンプのデバッグログから復元）

```
1. SessionManager::initializeRandomSeed()
   → "INIT RANDOM SEED OK"

2. GetEncryptedIdentityCommand
   → POST /S4 to legy-jp.line-apps.com (Thrift over HTTP/2)
   → サーバーから暗号化ID取得

3. SessionManager::onGetEncryptedIdentity()
   → 失敗時: "Failed to obtain the encrypted key."
   → 成功時: "temp hash : %s" ← これがパスフレーズ

4. StorageServiceImpl::openTalkDb()
   → StorageManager::openWithFilePath()
   → sqlite_open → sqlite3_key(passphrase)
   → PRAGMA journal_mode=WAL
   → PRAGMA cache_size=4000
   → PRAGMA synchronous=NORMAL
```

ソースパス（デバッグ情報から）:
- `D:\jenkins_agent\workspace\build_windows_LINE\line-biz-common\src\service\CommService\src\Session\SessionManagerImpl.cpp`
- `D:\jenkins_agent\workspace\build_windows_LINE\line-biz-common\src\service\StorageService\src\StorageManager\StorageManagerImpl.cpp`
- `D:\jenkins_agent\workspace\build_windows_LINE\line-biz-common\src\service\TalkBizService\src\Service\Storage\StorageServiceImpl.cpp`

### 3. 暗号化方式

- **wxSQLite3互換** (`HAS_CODEC` コンパイルオプション確認)
- **AES-128-CBC** (apsw + wxSQLite3 pragmaで復号成功済み)
- `sqlite3_key()` C APIで鍵設定
- `USER_AUTHENTICATION` 拡張も有効

### 4. バイナリ保護

- **Themida** (商用難読化ツール) でLINE.exeが保護されている
- `.themida` セクション確認 (VA=0x03e96000, Size=0x00ce4000)
- 静的逆解析は極めて困難（文字列、制御フロー等が難読化）

### 5. ブルートフォース不可能の根拠

| 探索空間 | 計算量 | 所要時間 (1000試行/秒) |
|---|---|---|
| 32桁hex全探索 | 3.4 × 10^38 | 1.08 × 10^28 年 |
| ローカル値からの導出 | 不明 | アルゴリズム不明 |
| メモリダンプ候補抽出 | ~7,500 | **数分（実証済み）** |

パスフレーズは以下のいずれでも**導出不可能**:
- MD5/SHA1/SHA256 of (lmah, luuid, lma, mid, db_name) 単体
- 上記の組み合わせ連結 + ハッシュ
- HMAC-MD5 (key/msg の全組み合わせ)
- XOR, double-MD5, raw bytes のハッシュ
- base64デコード後のハッシュ

---

## ターゲットアカウントの復号プラン

### Plan A: メモリダンプ取得（最優先・成功率最高）

ターゲットPCでLINEが起動中 → **今が唯一のチャンス**

```
手順:
1. タスクマネージャー → 詳細 → LINE.exe → 右クリック → 「ダンプファイルの作成」
2. DMP ファイルを USB にコピー
3. tools/extract_from_dump.py で候補抽出 + 復号試行
```

### Plan B: lrst フィールド復号（Plan A失敗時）

`LINE.ini` の `lrst` フィールドに認証情報が暗号化保存されている可能性がある。
Windows DPAPI で保護されている場合、同一ユーザーアカウントで復号可能。

### Plan C: 動的解析（最終手段）

Themida保護下でもデバッガ（x64dbg等）でブレークポイントを設置し、
`sqlite3_key()` 呼び出し時の引数を傍受する。
ただしThemidaのアンチデバッグ対策があるため高難度。

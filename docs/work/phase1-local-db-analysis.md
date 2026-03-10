# Phase 1: ローカル DB 解析 作業計画

## 現状調査の結果

### ファイル一覧（Data/db/）

| ファイル | サイズ | 形式 | 内容 |
|---------|--------|------|------|
| `qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb` | 13MB | **暗号化** | メインDB（友達・チャット等） |
| `qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb-wal` | 4MB | **暗号化** | WALファイル（未コミットの変更） |
| `qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb-shm` | 32KB | 共有メモリ | SHMファイル |
| `album_qw...edb` | 36KB | **暗号化** | アルバムDB |
| `chatStats_qw...edb` | 28KB | **暗号化** | チャット統計DB |
| `keep_qw...edb` | 48KB | **暗号化** | Keep DB |
| `AutoSuggest/qw...edb` | - | **暗号化** | オートサジェストDB |
| `f59c00309acd23908b1254ee081d8258` | 32KB | **SQLite（平文）** | スタンプメタデータのみ |

### LINE.ini から得られた情報

- `mid` (アカウント内部ID): `lv0RptUX8eiY37Gt4VteoS8nwAYeMYCfOUZPJNcIYv9JhNso6MHpX2UT/wQngMuU`
- `lma` (MAC アドレス): `BCFCE7B616E4`
- `luuid`: `4d9b2d6d-d9a2-4bc3-8df8-e1f5c61918f4`
- `lrst`: 暗号化されたトークン（Base64）
- `acf`: 暗号化されたクレデンシャル

---

## Step 1 結果: 暗号化方式の特定 ✅

### 暗号化方式

- **wxSQLite3 v4.9.1** + **SQLite 3.40.0** による暗号化
- **暗号アルゴリズム**: AES-128-CBC（wxSQLite3 レガシー暗号）
- **ヘッダ署名**: 全 .edb ファイルの先頭 8 バイトが `1c12da3b449f3ae0` で一致（wxSQLite3 のマジックバイト）

### 鍵導出プロセス

1. パスフレーズを中間値 (`inter_v`) と連結し、**MD5** でハッシュ
2. 結果をさらに **50回 MD5 反復** → 128ビットのベース鍵を生成
3. 各ページの暗号化鍵: `base_key + page_number + "sAlT"` を MD5 ハッシュ
4. IV（初期化ベクトル）はページ番号から導出

### パスフレーズの保存場所

- パスフレーズは **32文字の16進数文字列**
- **LINE サーバーからログイン時に受信** → ローカルファイルやレジストリには保存されない
- **LINE プロセスのメモリ上にのみ存在**（ログイン中〜ログアウトまで）

### 参考文献

- [Forensic Analysis of wxSQLite3-Encrypted Databases and Its Application (MDPI, 2024)](https://www.mdpi.com/2079-9292/13/7/1325)
- [wxSQLite3 AES-128-CBC 暗号ドキュメント](https://utelle.github.io/SQLite3MultipleCiphers/docs/ciphers/cipher_aes128cbc/)
- [wxSQLite3 GitHub](https://github.com/utelle/wxsqlite3)

---

## Step 2: 復号鍵の取得 — 分岐フロー

```
PC でタスクマネージャーを確認
         │
    LINE.exe がある？
       /        \
     YES         NO
      │           │
   Route A     Route B
```

---

### Route A: LINE.exe プロセスが生存している場合

**成功確率: 高**

パスフレーズはプロセスメモリ上に平文で存在する。抽出して復号可能。

#### A-1. メモリダンプの取得

**PC 上で実行する手順（ネット接続不要）:**

```
方法1: タスクマネージャー
  1. タスクマネージャーを開く
  2. 「詳細」タブで LINE.exe を右クリック
  3. 「ダンプ ファイルの作成」を選択
  4. 保存先: %TEMP%\LINE.exe.DMP → USB 等でこの Mac に転送

方法2: procdump（推奨・より確実）
  1. https://learn.microsoft.com/sysinternals/downloads/procdump から procdump を USB で持ち込む
  2. 管理者権限のコマンドプロンプトで:
     procdump -ma LINE.exe LINE_full.dmp
  3. LINE_full.dmp を USB でこの Mac に転送
```

**注意**: ネットに繋がずに実行すること。procdump は事前に別 PC でダウンロードして USB で持ち込む。

#### A-2. メモリダンプからパスフレーズを抽出

```python
# extract_passphrase.py（この Mac 上で実行）
# ダンプファイルから 32 文字の hex 文字列候補を抽出
import re

with open("LINE_full.dmp", "rb") as f:
    data = f.read()

# 32文字の hex 文字列パターンを探索
candidates = set(re.findall(rb'[0-9a-f]{32}', data))
# 大文字パターンも探索
candidates |= set(re.findall(rb'[0-9A-F]{32}', data))

print(f"候補数: {len(candidates)}")
for c in sorted(candidates):
    print(c.decode())
```

#### A-3. パスフレーズの検証と DB 復号

```python
# decrypt_edb.py（この Mac 上で実行）
# SQLite3MultipleCiphers を使って候補パスフレーズで復号を試行
import sqlite3  # SQLite3MultipleCiphers をビルド済みの前提

for passphrase in candidates:
    try:
        conn = sqlite3.connect("qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb")
        conn.execute(f"PRAGMA key='{passphrase}'")
        conn.execute(f"PRAGMA cipher='aes128cbc'")
        tables = conn.execute("SELECT name FROM sqlite_master").fetchall()
        if tables:
            print(f"成功! パスフレーズ: {passphrase}")
            print(f"テーブル: {tables}")
            break
    except:
        continue
```

#### A-4. 友達情報の抽出

復号成功後:
- [ ] テーブル構造の調査（`contacts`, `friends`, `users`, `chat_list` 等）
- [ ] 友達リスト: 表示名、LINE ID、内部 MID、プロフィール画像 URL
- [ ] グループ情報の抽出
- [ ] CSV / JSON でエクスポート

---

### Route B: LINE.exe プロセスが存在しない場合

**成功確率: 中〜低（複数の代替手段を組み合わせる）**

メモリ上のパスフレーズが失われているため、他の方法でアプローチする。

#### B-1. ページファイル / ハイバネーションファイルからの鍵探索

LINE.exe が終了しても、Windows のページファイルやハイバネーションファイルにメモリ内容が残存している可能性がある。

```
対象ファイル:
  C:\pagefile.sys        — 仮想メモリのスワップファイル
  C:\hiberfil.sys        — ハイバネーション（休止状態）ファイル
  C:\swapfile.sys        — UWP アプリ用スワップ

手順:
  1. PC を Linux Live USB で起動（Windows を起動せずにファイルを取得するため）
  2. 上記ファイルを外部ストレージにコピー
  3. この Mac 上で A-2 と同じパターン探索を実行
```

**注意**: PC を通常起動するとページファイルが上書きされる可能性がある。Linux Live USB での起動を推奨。

#### B-2. ローカルファイルの値で復号を試行

`LINE.ini` 内の値がパスフレーズである可能性を検証する（可能性は低いが試行コストも低い）。

```
鍵候補リスト:
  1. lmah: bbc0bdad056851ec3a3de823610122c5  ← 32文字 hex、最も有力
  2. DB ファイル名: 1c1f27b5dcb3745a89fa3bcfdae4f9  ← 30文字（不足）
  3. luuid: 4d9b2d6d-d9a2-4bc3-8df8-e1f5c61918f4  ← ハイフン除去で32文字 hex
  4. acf の一部をデコードした値
  5. lrst の一部をデコードした値
```

各候補で復号スクリプトを実行。

#### B-3. LINE.exe バイナリのリバースエンジニアリング

バイナリを逆アセンブルして、パスフレーズの取り扱いを解析する。

- [ ] LINE.exe から wxSQLite3 / QtCipherSQLite 関連のシンボルを特定
- [ ] `sqlite3_key` / `sqlite3_rekey` の呼び出し箇所を追跡
- [ ] パスフレーズがサーバーから受信後にどこに格納されるか特定
- [ ] ローカルに永続化されるパスがないか確認（レジストリ、Credential Manager 等）

ツール: Ghidra, IDA Free, x64dbg

#### B-4. ネットワーク通信の傍受（Phase 3 の前倒し）

別の正常なアカウントで LINE にログインし、通信を傍受してパスフレーズの受信タイミングと構造を特定する。

- [ ] Wireshark / mitmproxy でログイン時の TLS 通信をキャプチャ
- [ ] LINE の Thrift API レスポンスからパスフレーズのフィールドを特定
- [ ] この知見を使って、元のアカウントのローカルデータから鍵を逆算できないか検討

#### B-5. 既知平文攻撃（最終手段）

wxSQLite3 の AES-128-CBC は各ページが独立して暗号化される。SQLite のページヘッダには既知のパターンがあるため、理論上は既知平文攻撃が成立する可能性がある。

- [ ] SQLite ページ 1 のヘッダ構造（最初の 100 バイト）を既知平文として使用
- [ ] ただし AES-128 への既知平文攻撃は計算量的に非現実的 → 実質不可能
- [ ] 鍵導出の MD5 反復が 50 回と少ないため、パスフレーズ空間が限定的なら総当たりの可能性あり
  - 32 文字 hex = 128 ビット → 総当たりは不可能
  - ただしサーバーが生成する値に偏りがあれば空間を縮小できる可能性

---

## 再現性のための汎用ツール化計画

今回の復旧作業を通じて、**他の LINE アカウントでも使える汎用ツールキット**を構築する。

### ツールキット構成

```
line-app-analysis/
├── docs/                        # ドキュメント
│   ├── recovery-plan.md
│   └── work/
│       └── phase1-local-db-analysis.md
├── tools/                       # 汎用ツール群
│   ├── 01_extract_metadata.py   # LINE ローカルデータの構造解析・メタデータ抽出
│   ├── 02_dump_memory.ps1       # Windows 上でのメモリダンプ取得スクリプト
│   ├── 03_find_passphrase.py    # メモリダンプからパスフレーズ候補を抽出
│   ├── 04_decrypt_edb.py        # wxSQLite3 AES-128-CBC の復号
│   ├── 05_export_contacts.py    # 復号済み DB から友達リストを抽出・エクスポート
│   └── README.md                # 使い方ガイド
├── tests/                       # テスト用
│   └── test_with_known_key.py   # 既知のパスフレーズで動作検証
└── .gitignore
```

### 各ツールの入出力

| ツール | 入力 | 出力 |
|--------|------|------|
| `01_extract_metadata.py` | LINE ローカルディレクトリ | アカウント情報、DB一覧、鍵候補リスト |
| `02_dump_memory.ps1` | （PC 上で実行） | LINE.exe のメモリダンプ (.dmp) |
| `03_find_passphrase.py` | メモリダンプ (.dmp) | パスフレーズ候補リスト |
| `04_decrypt_edb.py` | .edb ファイル + パスフレーズ | 復号済み SQLite (.db) |
| `05_export_contacts.py` | 復号済み SQLite (.db) | 友達リスト (CSV / JSON) |

### 再現性の検証

- [ ] 別の LINE アカウント（テスト用）で一連のフローを実行して検証
- [ ] Route A / Route B の両方のパスを検証
- [ ] ツールの README に前提条件・制約・トラブルシューティングを記載

---

## 進捗ログ

| 日付 | 実施内容 | 結果 |
|------|---------|------|
| 2026-03-11 | Step 1: 暗号化方式の特定 | ✅ wxSQLite3 AES-128-CBC と判明 |
| 2026-03-11 | Route A: LINE.exe プロセス確認 | ❌ プロセスなし → Route B へ |
| 2026-03-11 | B-2: ローカル値で復号試行 | ❌ 全11候補×4パターン = 44通り全滅 |
| 2026-03-11 | B-1: pagefile.sys からの鍵探索 | ❌ 7,482候補×4パターン = 29,924通り全滅 |
| 2026-03-11 | LINE.DMP メモリダンプ解析 | ❌ ログイン前の状態のダンプ。5,248候補×4 = 20,992通り全滅 |
| 2026-03-11 | テストアカウントでログイン後の LINE.DMP 解析 | ✅ **パスフレーズ発見!** `b7102de444c0bf031c005b73a2135741` |
| 2026-03-11 | メイン DB 復号・データ抽出 | ✅ 806件の連絡先、99グループ、467人の友達を抽出 |
| 2026-03-11 | 友達追加用データ生成 | ✅ MID URL・プロフィール画像URL・グループ所属情報を含む CSV 出力 |

### LINE.DMP 解析の詳細（1回目 — 失敗）

- **ファイル**: LINE.DMP (491MB) — LINE.exe のプロセスメモリダンプ
- **判明した事実**: ダンプ時点で LINE は**未ログイン状態** (`autoLogin=0`)
  - `[AUTH] AuthManager initialize : ****` — 認証情報はマスク済み
  - `[AUTH] initialize : autoLogin=0` — 自動ログインも無効
- パスフレーズはログイン成功後にサーバーから受信されるため、**未ログイン状態のダンプには含まれない**
- `mid` (アカウントID) はメモリ上に存在確認済み（142箇所）
- `StorageManagerImpl.cpp` のログフォーマット文字列を確認（DB初期化・オープン処理の存在）

### LINE.DMP 解析の詳細（2回目 — 成功 🎉）

- **ファイル**: LINE.DMP (848MB) — テスト用アカウントでログイン後のメモリダンプ
- テスト用アカウントでログインし、ログイン状態で LINE.exe のダンプを取得
- `tools/extract_from_dump.py` でダンプから 32 文字 hex 候補を抽出し、全候補で復号試行
- **パスフレーズ発見**: `b7102de444c0bf031c005b73a2135741`
  - 方式: `key`（hexkey ではない）
  - レガシーモード: `non-legacy`
- 復号後に確認されたテーブル一覧: contacts, groups, chat_history, settings 等

### 復号データからの友達情報抽出

復号成功後、以下のデータを抽出して `output/` に CSV 出力:

| ファイル | 件数 | 内容 |
|---------|------|------|
| `output/contacts.csv` | 806件 | 全連絡先（MID, 表示名, 本名, ステータスメッセージ, タイプ, ステータス） |
| `output/groups.csv` | 99件 | 全グループ（グループMID, 名前, 作成日時, メンバー数） |
| `output/friends_with_urls.csv` | 467件 | 個人友達（表示名, 本名, MID, ステータスメッセージ, プロフィール画像URL, 友達追加URL, 所属グループ） |
| `output/group_members.csv` | - | グループ×メンバーのマッピング（グループ名, メンバー名, MID, 友達追加URL） |

- 自分のプロフィール: `道谷将成` (MID: `ue4a06479cf8fe63235a1499fe5971861`)
- 友達追加URL形式: `https://line.me/ti/p/{mid}`（非公式、動作未検証）
- プロフィール画像URL形式: `https://profile.line-scdn.net{picturePath}`

### B-1 実施の詳細記録

#### pagefile.sys の取得

- `C:\pagefile.sys` (14GB), `C:\hiberfil.sys` (12.5GB), `C:\swapfile.sys` (16MB) が存在を確認
- ファイルロックにより `copy`, `esentutl` では直接コピー不可
- **VSS（ボリュームシャドウコピー）**を使用して回避:
  1. `powershell -Command "(Get-WmiObject -List Win32_ShadowCopy).Create('C:\','ClientAccessible')"` でシャドウコピー作成
  2. ShadowID: `{F1752476-EEE1-47D9-B7EC-2BC39181CEFA}`
  3. `mklink /d C:\shadow <DeviceObject>` でシンボリックリンク作成
  4. `xcopy /h C:\shadow\pagefile.sys` でコピー成功
- `hiberfil.sys` はアクセス拒否でコピー不可

#### パスフレーズ候補の抽出

- pagefile.sys を 500MB チャンクで分割読み込み（PowerShell、Int64 型対応版）
- `[0-9a-f]{32}` パターンで探索
- **結果: 7,482 個のユニーク候補**を `C:\Users\Admin\Desktop\hex_candidates.txt` に保存

#### 復号環境

- Mac 側に `apsw-sqlite3mc` (v3.52.0.0) をインストール済み
- `tools/try_decrypt_edb.py` で復号試行スクリプト作成済み

---

## TODO（次のアクション）

### ✅ Phase 1 完了: DB 復号 & データ抽出

パスフレーズ `b7102de444c0bf031c005b73a2135741` でメイン DB の復号に成功。
806件の連絡先、99グループ、467人の友達データを CSV で抽出完了。

---

### 🟡 Phase 2: 友達再追加の実現

復元したデータを使って、実際に友達を再追加する方法を確立する。

| 優先度 | タスク | ステータス | 内容 |
|--------|--------|-----------|------|
| 1 | **MID URL の動作検証** | 未着手 | `https://line.me/ti/p/{mid}` をスマホで開いて友達追加できるか確認 |
| 2 | **`line://` URL スキームの調査** | 未着手 | `line://nv/addFriendByMid?mid={mid}` 等の内部URLスキームで友達追加できるか調査 |
| 3 | **友達一覧ビューア作成** | 未着手 | プロフィール画像・名前・グループ情報を一覧表示する HTML ページを生成。手動での友達特定・追加を支援 |
| 4 | **グループ経由の友達特定** | 未着手 | 共通グループの情報を使って、新アカウントで同じグループに参加→メンバーから友達追加 |

### 🟢 Phase 3: 汎用ツールキットの整備

| タスク | ステータス | 内容 |
|--------|-----------|------|
| ツール整理・番号付きリネーム | 未着手 | `tools/` 配下のスクリプトを `01_〜05_` の番号付きに統一 |
| `tools/README.md` 作成 | 未着手 | 使い方ガイド（前提条件、手順、トラブルシューティング） |
| 別アカウントでの再現性検証 | 未着手 | テスト用アカウントで一連のフローを再現 |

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

### 重要な発見

- `.edb` ファイルは **LINE 独自の暗号化フォーマット**。SQLiteヘッダがなく、`file` コマンドで `data` と判定される
- DB ファイル名 `qw1c1f27b5dcb3745a89fa3bcfdae4f9` はアカウント識別子（`LINE.ini` の `mid` にも同じハッシュが登場）
- 唯一の平文 SQLite は **スタンプメタデータのみ**で、友達情報は含まない
- Cache 内の画像も `.eimg` 形式で暗号化されている

### LINE.ini から得られた情報

- `mid` (アカウント内部ID): `lv0RptUX8eiY37Gt4VteoS8nwAYeMYCfOUZPJNcIYv9JhNso6MHpX2UT/wQngMuU`
- `lma` (MAC アドレス): `BCFCE7B616E4`
- `luuid`: `4d9b2d6d-d9a2-4bc3-8df8-e1f5c61918f4`
- `lrst`: 暗号化されたトークン（Base64）
- `acf`: 暗号化されたクレデンシャル
- チャットルーム識別子: Base64 エンコードされた複数のルームIDが `setting.ini` セクション内に存在

## 作業ステップ

### Step 1: EDB 暗号化方式の特定

EDB ファイルの暗号化方式を特定する。

- [ ] EDB ファイルのヘッダバイト列を分析し、暗号化パターンを特定
- [ ] LINE PC バイナリ (`LINE.exe`) のリバースエンジニアリング情報を Web で調査
- [ ] 既知の LINE DB 復号ツール・手法の調査（GitHub、セキュリティ研究等）
- [ ] 暗号化アルゴリズムの候補: AES-CBC, AES-CTR, ChaCha20 等

### Step 2: 復号鍵の探索

暗号化鍵がローカルに保存されているか調査する。

- [ ] `LINE.ini` 内の `lrst`、`acf` 等の暗号化トークンが鍵の素材か検証
- [ ] `lma`（MAC アドレス）や `luuid` が鍵派生に使われている可能性を検証
- [ ] Windows DPAPI（Data Protection API）で保護されている可能性の調査
- [ ] LINE.exe のバイナリ内にハードコードされた鍵やソルトがないか調査
- [ ] レジストリや Windows Credential Store に鍵が保存されていないか確認

### Step 3: DB 復号の試行

特定した暗号化方式と鍵で復号を試みる。

- [ ] 復号スクリプトの作成（Python）
- [ ] メインDB (`qw...edb`) の復号試行
- [ ] 復号後の SQLite バリデーション（ヘッダ確認、テーブル一覧取得）

### Step 4: 友達情報の抽出

復号成功後、友達リスト関連のデータを抽出する。

- [ ] テーブル構造の調査（contacts, friends, users 等のテーブル）
- [ ] 友達リストの抽出: 表示名、LINE ID、内部MID、プロフィール画像URL
- [ ] グループ情報の抽出
- [ ] チャット履歴からの相手情報の抽出（バックアップとして）

### Step 5: 代替アプローチ（DB 復号が困難な場合）

- [ ] WAL ファイル (`edb-wal`) の構造解析（未コミットデータに平文が含まれる可能性）
- [ ] `LINE.ini` / `setting.ini` のBase64値をデコードし、友達IDを復元
- [ ] Cache ディレクトリの `.eimg` ファイルから画像を復元し、プロフィール画像で友達を特定
- [ ] LINE.exe のメモリダンプ解析（PC がまだ起動中の場合）
- [ ] LINE PC のネットワーク通信を傍受し、同期データから友達リストを取得（Phase 3 へ）

## 優先度

1. **最優先**: Step 1（暗号化方式の特定）— これが全ての起点
2. **高**: Step 2（復号鍵の探索）— ローカルに鍵があれば復号可能
3. **中**: Step 5（代替アプローチ）— DB 復号が困難な場合の保険
4. **後続**: Step 3, 4 は復号成功後に実施

## 次のアクション

**Step 1 から開始**: LINE PC の EDB 暗号化方式について、既存の研究やツールを Web で調査する。

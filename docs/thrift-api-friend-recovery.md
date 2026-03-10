# LINE 非公式 Thrift API による友達復元手順

## 概要

LINE アプリは内部通信に Apache Thrift プロトコルを使用している。
この API を使えば、MID から友達のプロフィール取得・友達追加が可能。

> **注意**: この方法は LINE の利用規約に違反する可能性がある。アカウント BAN のリスクあり。

---

## 前提知識: LINE の3つの識別子

| 識別子 | 形式 | 例 | 用途 |
|--------|------|---|------|
| **MID** | `u` + 32桁hex（小文字） | `ue4a06479cf8fe63235a1499fe5971861` | 旧内部ID。DB に保存されているもの |
| **userId** | `U` + 32桁hex（大文字） | `U8189cf6745fc0d808977bdb0b9f22995` | Bot API用。プロバイダごとに異なる |
| **LINE ID** | ユーザー設定の文字列 | `masanari9256` | 検索用。ユーザーが任意に設定 |

MID・userId・LINE ID は全て別の値。2021年6月まで MID → userId 変換 API（dedisco API）が存在したが廃止済み。

---

## 1. authToken の取得

Thrift API の認証には `authToken`（32文字 hex）が必要。
LINE PC のプロセスメモリ上に存在する（DB 暗号化パスフレーズとは別の値）。

### 取得方法

#### 方法 A: メモリダンプから抽出

1. LINE PC にログインした状態で LINE.exe のメモリダンプを取得
2. ダンプから 32文字 hex 文字列を抽出
3. 各候補で Thrift API の `getProfile()` を呼び出し、成功するものが authToken

```
タスクマネージャー → 詳細タブ → LINE.exe 右クリック → ダンプファイルの作成
```

#### 方法 B: ネットワーク通信から傍受

1. mitmproxy / Fiddler で HTTPS 通信をプロキシ
2. LINE PC の通信先 `gd2.line.naver.jp` への POST リクエストを観察
3. `X-Line-Access` ヘッダーの値が authToken

#### 方法 C: 既存の認証情報を再利用

LINE PC の設定ファイル（`LINE.ini` 等）に保存された `lrst` トークンや、
Credential Manager に保存された認証情報から authToken を復元できる可能性がある（未検証）。

---

## 2. API エンドポイント

| ホスト | 用途 |
|--------|------|
| `https://gd2.line.naver.jp` | 主要 API ホスト（レガシー、広く使用） |
| `https://legy-jp.line.naver.jp` | 主要 API ホスト（新しいクライアント） |

| パス | 用途 |
|------|------|
| `/S4` | TalkService（認証済みリクエスト全般） |
| `/api/v4/TalkService.do` | ログイン処理 |
| `/P4` | ロングポーリング / fetchOperations |

---

## 3. 必須 HTTP ヘッダー

| ヘッダー | 値 | 備考 |
|----------|---|------|
| `X-Line-Application` | `DESKTOPWIN\t5.21.3\tWindows\t10` | タブ区切り。厳密にバリデーションされる |
| `X-Line-Access` | `<authToken>` | 32文字 hex の認証トークン |
| `User-Agent` | `Line/5.21.3` | `Line/{バージョン}` 形式 |
| `x-lal` | `ja_JP` | ロケール |

### X-Line-Application のプラットフォーム別値

| プラットフォーム | 値 |
|----------------|---|
| Windows デスクトップ | `DESKTOPWIN\t5.21.3\tWindows\t10` |
| Mac デスクトップ | `DESKTOPMAC\t5.21.3\tMAC\t10.15` |
| Android | `ANDROID\t10.6.2\tAndroid OS\t10` |
| iOS | `IOS\t10.1.1\tiPhone 8\t11.2.5` |

---

## 4. 主要 Thrift メソッド

### プロフィール・連絡先関連

```
getProfile()
  → 自分のプロフィール取得（MID, LINE ID, 表示名 等）

getAllContactIds()
  → 全友達の MID リストを取得

getContacts(ids: list<string>)
  → MID リストから連絡先情報を一括取得
  → 引数: MID の配列（例: ["ue4a06479cf8...", "u1234abcd..."]）
  → 戻り値: Contact オブジェクトのリスト

findAndAddContactsByMid(reqSeq: i32, mid: string)
  → MID を指定して友達追加
  → 引数: reqSeq=0, mid="u..."
  → 戻り値: 追加された Contact オブジェクト

findContactByUserid(userid: string)
  → LINE ID（ユーザー設定の検索用ID）で連絡先を検索

findContactsByPhone(phones: set<string>)
  → 電話番号で連絡先を検索

findContactsByEmail(emails: set<string>)
  → メールアドレスで連絡先を検索
```

### Contact オブジェクトの構造

```
Contact {
  mid:                    string   // MID（u + 32桁hex）
  createdTime:            i64      // 作成日時（Unix ms）
  type:                   i32      // 0=MID, 1=PHONE, 2=EMAIL, 3=USERID, ...
  status:                 i32      // 1=FRIEND, 2=BLOCKED, 3=RECOMMEND, 5=DELETED
  relation:               i32      // 0=片方向, 1=双方向, 2=未登録
  displayName:            string   // 表示名
  phoneticName:           string   // 読み仮名
  pictureStatus:          string   // プロフィール画像パス
  thumbnailUrl:           string   // サムネイル URL
  statusMessage:          string   // ステータスメッセージ
  displayNameOverridden:  string   // ユーザーが上書きした表示名
  picturePath:            string   // 画像パス
}
```

---

## 5. Python 実装例

### 環境構築

```bash
pip install thrift
# Thrift IDL ファイルから Python コードを生成する必要がある
# または既存ライブラリを利用
```

### 基本的な接続コード

```python
from thrift.transport import THttpClient
from thrift.protocol import TCompactProtocol
from line_thrift import TalkService  # Thrift IDL から生成

AUTH_TOKEN = '<ここに authToken を入れる>'

transport = THttpClient.THttpClient('https://gd2.line.naver.jp/S4')
transport.setCustomHeaders({
    'User-Agent': 'Line/5.21.3',
    'X-Line-Application': 'DESKTOPWIN\t5.21.3\tWindows\t10',
    'X-Line-Access': AUTH_TOKEN,
    'x-lal': 'ja_JP',
})
protocol = TCompactProtocol.TCompactProtocol(transport)
client = TalkService.Client(protocol)
```

### 自分のプロフィール取得（authToken の動作確認）

```python
profile = client.getProfile()
print(f"MID: {profile.mid}")
print(f"表示名: {profile.displayName}")
print(f"LINE ID: {profile.userid}")
```

### MID から連絡先情報を取得

```python
# 復元した友達リストの MID を使用
mids = [
    'ue4a06479cf8fe63235a1499fe5971861',
    # ... output/contacts.csv の MID 列から取得
]

# 一括取得（100件ずつ推奨）
for i in range(0, len(mids), 100):
    batch = mids[i:i+100]
    contacts = client.getContacts(batch)
    for c in contacts:
        print(f"{c.displayName} | {c.mid} | {c.statusMessage}")
```

### MID で友達追加

```python
# 1人ずつ友達追加
mid = 'u0123456789abcdef0123456789abcdef'
try:
    contact = client.findAndAddContactsByMid(0, mid)
    print(f"追加成功: {contact.displayName}")
except Exception as e:
    print(f"追加失敗: {e}")
```

### 全友達を一括追加するスクリプト

```python
import csv
import time

# output/friends_with_urls.csv から MID を読み込み
with open('output/friends_with_urls.csv', 'r') as f:
    reader = csv.DictReader(f)
    friends = [row for row in reader]

print(f"友達候補: {len(friends)}人")

success = 0
failed = 0

for i, friend in enumerate(friends):
    mid = friend['mid']
    name = friend['display_name']
    try:
        contact = client.findAndAddContactsByMid(0, mid)
        success += 1
        print(f"[{i+1}/{len(friends)}] ✓ {name} ({mid})")
    except Exception as e:
        failed += 1
        print(f"[{i+1}/{len(friends)}] ✗ {name}: {e}")

    # レート制限対策: 1秒間隔
    time.sleep(1)

print(f"\n完了: 成功 {success}, 失敗 {failed}")
```

---

## 6. 既存ライブラリ（参考）

| ライブラリ | リポジトリ | 状態 |
|-----------|-----------|------|
| LINE (carpedm20) | github.com/carpedm20/LINE | メンテ停止 |
| linepy | github.com/fadhiilrachman/line-py | メンテ停止 |
| linepy-modified | github.com/crash-override404/linepy-modified | メンテ停止 |
| LINE-instant-messenger-protocol | github.com/ruyaoyao/LINE-instant-messenger-protocol | プロトコル文書あり |
| python-line (Thrift IDL) | github.com/bshillingford/python-line | Thrift IDL ファイルあり |
| **LINELoginMid2Uid** | github.com/kamiokan/LINELoginMid2Uid | dedisco API の実装例（PHP） |

> これらのライブラリは古く、そのまま動作しない可能性が高い。
> ただし Thrift IDL ファイルや API 構造の参考にはなる。

### LINELoginMid2Uid（dedisco API 実装例）

[kamiokan/LINELoginMid2Uid](https://github.com/kamiokan/LINELoginMid2Uid) は、廃止された dedisco API を使って MID → userId 変換を行う PHP スクリプト。
API 自体は 2021年6月に廃止済みだが、**API の呼び出し構造**が参考になる。

#### 処理フロー

```
1. OAuth アクセストークンを取得
   POST https://api.line.me/v2/oauth/accessToken
   Body: grant_type=client_credentials&client_id=XXX&client_secret=XXX

2. MID → userId 変換
   GET https://api.line.me/v2/bot/dedisco/migration/userId?mid={MID}
   Header: Authorization: Bearer {access_token}
```

#### ソースコード（PHP）

```php
<?php
$mid = $_GET['mid'];

// Step 1: アクセストークン取得
$url = "https://api.line.me/v2/oauth/accessToken";
$data = array(
    "grant_type"    => "client_credentials",
    "client_id"     => YOUR_CLIENT_ID,
    "client_secret" => YOUR_CLIENT_SECRET,
);
$data = http_build_query($data, "", "&");
$header = array(
    "Content-Type: application/x-www-form-urlencoded",
    "Content-Length: " . strlen($data),
);
$context = array(
    "http" => array(
        "method"  => "POST",
        "header"  => implode("\r\n", $header),
        "content" => $data,
    ),
);
$res = file_get_contents($url, false, stream_context_create($context));
$token = json_decode($res, true);
$access_token = $token['access_token'];

// Step 2: MID → userId 変換
$base_url = "https://api.line.me/v2/bot/dedisco/migration/userId";
$data = http_build_query(array('mid' => $mid));
$header = Array(
    "Content-Type: application/x-www-form-urlencoded",
    "Authorization: Bearer " . $access_token,
);
$options = array(
    'http' => array(
        'method' => 'GET',
        'header' => implode("\r\n", $header),
    ),
);
$contents = file_get_contents($base_url . '?' . $data, false, stream_context_create($options));
echo "変換後のUIDは→ " . $contents;
```

#### 一括変換エンドポイント（bulk）

```
POST https://api.line.me/v2/bot/dedisco/migration/userId/getbulk
Content-Type: text/plain
Authorization: Bearer {access_token}

Body（改行区切りで MID を列挙）:
u0123456789abcdef0123456789abcdef
uabcdef0123456789abcdef0123456789

レスポンス（スペース区切りで mid userId のペア）:
u0123456789abcdef0123456789abcdef U9876543210fedcba9876543210fedcba
```

> **注意**: dedisco API は 2021年6月に廃止済み。現在は 403 エラーが返る。
> ただし LINE Developers で Channel を作成し、client_id / client_secret を取得する手順や、
> OAuth の認証フローは他の LINE API 利用時にも共通するため参考になる。

---

## 7. 実行手順まとめ

```
Step 1: LINE PC に新しいアカウントでログイン
         ↓
Step 2: authToken をメモリダンプまたはネットワーク傍受で取得
         ↓
Step 3: authToken で getProfile() を呼び出して動作確認
         ↓
Step 4: output/friends_with_urls.csv から MID リストを読み込み
         ↓
Step 5: getContacts(mids) で現在のプロフィール情報を確認
         （アカウントが生存しているか、表示名が変わっていないか等）
         ↓
Step 6: findAndAddContactsByMid(0, mid) で友達追加を実行
         ↓
Step 7: 結果を CSV に記録
```

---

## 8. リスクと注意事項

| リスク | 詳細 |
|--------|------|
| **アカウント BAN** | 非公式 API の使用は利用規約違反。アカウント停止の可能性あり |
| **レート制限** | 短時間に大量リクエストを送ると制限される。1秒以上の間隔を推奨 |
| **API 変更** | エンドポイント・プロトコルは予告なく変更される |
| **認証失敗** | authToken の有効期限切れ、バージョン不一致等で失敗する場合がある |

### リスク軽減策

- 捨てアカウント（テスト用）で先に動作検証する
- 本番実行時はレート制限を守る（1リクエスト/秒以上の間隔）
- X-Line-Application のバージョンは実際にインストールされている LINE のバージョンに合わせる
- 一度に全員を追加せず、重要な友達から優先的に実行する

---

## 9. 参考情報

- [LINE-instant-messenger-protocol（プロトコル文書）](https://github.com/ruyaoyao/LINE-instant-messenger-protocol/blob/master/line-protocol.md)
- [carpedm20/LINE（Python クライアント実装）](https://github.com/carpedm20/LINE)
- [python-line（Thrift IDL ファイル）](https://github.com/bshillingford/python-line/blob/master/python-line/line.thrift)
- [Extract-Protocol-From-LINE（リバースエンジニアリング手順）](https://github.com/lutwidse/Extract-Protocol-From-LINE-Write-up)
- [Forensic Analysis of wxSQLite3 (MDPI 2024)](https://www.mdpi.com/2079-9292/13/7/1325)
- [dedisco API 廃止告知](https://developers.line.biz/ja/news/2021/06/15/dedisco-api-deprecation/)
- [LINELoginMid2Uid（dedisco API 実装例）](https://github.com/kamiokan/LINELoginMid2Uid)

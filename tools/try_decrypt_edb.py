"""
LINE PC .edb 復号試行スクリプト
候補パスフレーズを順番に試して wxSQLite3 AES-128-CBC の復号を試みる
"""
import apsw
import sys
import os

EDB_PATH = os.path.join(
    os.path.dirname(__file__), "..",
    "LINE", "Data", "db", "qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb"
)

# LINE.ini / setting.ini から抽出した鍵候補
CANDIDATES = [
    # lmah (MAC address hash) - 32文字 hex、最有力
    ("lmah", "bbc0bdad056851ec3a3de823610122c5"),
    # luuid (ハイフン除去)
    ("luuid", "4d9b2d6dd9a24bc38df8e1f5c61918f4"),
    # DB ファイル名の一部
    ("dbname_full", "1c1f27b5dcb3745a89fa3bcfdae4f9"),
    ("dbname_with_0", "01c1f27b5dcb3745a89fa3bcfdae4f9"),
    ("dbname_with_02", "021c1f27b5dcb3745a89fa3bcfdae4f9"),
    # qw prefix 付き DB ファイル名
    ("dbname_qw", "qw1c1f27b5dcb3745a89fa3bcfdae4f9"),
    # lma (MAC address) を小文字で
    ("lma_lower", "bcfce7b616e4"),
    # lma を md5 風に拡張（ゼロパディング）
    ("lma_padded", "bcfce7b616e400000000000000000000"),
    # sticker DB のファイル名
    ("sticker_db", "f59c00309acd23908b1254ee081d8258"),
    # AutoSuggest DB 名
    ("autosuggest", "3162d4c2788c9519731b670db2c852"),
    ("autosuggest_qw", "qw3162d4c2788c9519731b670db2c852"),
]


def try_passphrase(edb_path, passphrase, label, use_hexkey=False, legacy=True):
    """1つのパスフレーズで復号を試みる"""
    try:
        con = apsw.Connection(edb_path, flags=apsw.SQLITE_OPEN_READONLY)
        con.pragma("cipher", "aes128cbc")
        if legacy:
            con.pragma("legacy", "1")
        if use_hexkey:
            con.pragma("hexkey", passphrase)
        else:
            con.pragma("key", passphrase)

        cursor = con.cursor()
        tables = list(cursor.execute("SELECT name FROM sqlite_master WHERE type='table'"))
        con.close()

        if tables:
            return True, tables
        return False, []
    except Exception as e:
        try:
            con.close()
        except:
            pass
        return False, str(e)


def main():
    edb_path = sys.argv[1] if len(sys.argv) > 1 else EDB_PATH

    if not os.path.exists(edb_path):
        print(f"Error: {edb_path} が見つかりません")
        sys.exit(1)

    print(f"対象: {edb_path}")
    print(f"候補数: {len(CANDIDATES)}")
    print("=" * 60)

    for label, passphrase in CANDIDATES:
        # 各候補を key / hexkey × legacy / non-legacy の4パターンで試行
        for use_hexkey in [False, True]:
            for legacy in [True, False]:
                key_type = "hexkey" if use_hexkey else "key"
                legacy_str = "legacy" if legacy else "non-legacy"
                desc = f"{label} ({key_type}, {legacy_str})"

                success, result = try_passphrase(edb_path, passphrase, label, use_hexkey, legacy)

                if success:
                    print(f"\n{'=' * 60}")
                    print(f"  SUCCESS: {desc}")
                    print(f"  パスフレーズ: {passphrase}")
                    print(f"  テーブル: {result}")
                    print(f"{'=' * 60}")
                    return
                else:
                    print(f"  x {desc}: {passphrase[:16]}...")

    print("\n" + "=" * 60)
    print("全候補で復号に失敗しました")
    print("メモリダンプからのパスフレーズ抽出が必要です")


if __name__ == "__main__":
    main()

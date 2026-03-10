"""
hex_candidates.txt の全候補で LINE .edb の復号を試行する
"""
import apsw
import sys
import os
import time

EDB_PATH = os.path.join(
    os.path.dirname(__file__), "..",
    "LINE", "Data", "db", "qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb"
)

CANDIDATES_PATH = os.path.join(
    os.path.dirname(__file__), "..", "hex_candidates.txt"
)


def try_passphrase(edb_path, passphrase, use_hexkey=False, legacy=True):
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
        return False, None
    except Exception as e:
        try:
            con.close()
        except:
            pass
        return False, None


def main():
    edb_path = sys.argv[1] if len(sys.argv) > 1 else EDB_PATH
    candidates_path = sys.argv[2] if len(sys.argv) > 2 else CANDIDATES_PATH

    if not os.path.exists(edb_path):
        print(f"Error: {edb_path} が見つかりません")
        sys.exit(1)

    with open(candidates_path, "r", encoding="utf-8") as f:
        candidates = [line.strip() for line in f if line.strip()]

    # 32文字のhex文字列のみフィルタ
    candidates = [c for c in candidates if len(c) == 32 and all(ch in '0123456789abcdef' for ch in c.lower())]

    print(f"対象DB: {edb_path}")
    print(f"候補数: {len(candidates)}")
    print(f"試行パターン: 各候補 × 4 (key/hexkey × legacy/non-legacy)")
    print(f"最大試行数: {len(candidates) * 4}")
    print("=" * 60)

    start = time.time()
    tried = 0

    for i, passphrase in enumerate(candidates):
        for use_hexkey in [False, True]:
            for legacy in [True, False]:
                tried += 1
                success, tables = try_passphrase(edb_path, passphrase, use_hexkey, legacy)

                if success:
                    elapsed = time.time() - start
                    key_type = "hexkey" if use_hexkey else "key"
                    legacy_str = "legacy" if legacy else "non-legacy"
                    print(f"\n{'=' * 60}")
                    print(f"  SUCCESS!")
                    print(f"  パスフレーズ: {passphrase}")
                    print(f"  方式: {key_type}, {legacy_str}")
                    print(f"  テーブル: {tables}")
                    print(f"  試行数: {tried} / {len(candidates) * 4}")
                    print(f"  所要時間: {elapsed:.1f}秒")
                    print(f"{'=' * 60}")

                    # 成功したパスフレーズをファイルに保存
                    result_path = os.path.join(os.path.dirname(candidates_path), "found_passphrase.txt")
                    with open(result_path, "w") as rf:
                        rf.write(f"passphrase={passphrase}\n")
                        rf.write(f"method={key_type}\n")
                        rf.write(f"legacy={legacy}\n")
                    print(f"  保存先: {result_path}")
                    return

        if (i + 1) % 500 == 0:
            elapsed = time.time() - start
            rate = tried / elapsed
            remaining = (len(candidates) * 4 - tried) / rate
            print(f"  進捗: {i+1}/{len(candidates)} ({tried}試行, {elapsed:.0f}秒経過, 残り約{remaining:.0f}秒)")

    elapsed = time.time() - start
    print(f"\n{'=' * 60}")
    print(f"全候補で復号に失敗しました")
    print(f"試行数: {tried}, 所要時間: {elapsed:.1f}秒")


if __name__ == "__main__":
    main()

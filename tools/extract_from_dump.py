"""
LINE.exe メモリダンプからパスフレーズ候補を抽出し、EDB復号を試行する
"""
import apsw
import re
import sys
import os
import time

EDB_PATH = os.path.join(
    os.path.dirname(__file__), "..",
    "LINE", "Data", "db", "qw1c1f27b5dcb3745a89fa3bcfdae4f9.edb"
)

DUMP_PATH = os.path.join(
    os.path.dirname(__file__), "..", "LINE.DMP"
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
    except Exception:
        try:
            con.close()
        except:
            pass
        return False, None


def extract_candidates(dump_path):
    print(f"ダンプファイル読み込み中: {dump_path}")
    with open(dump_path, "rb") as f:
        data = f.read()
    print(f"サイズ: {len(data) / 1024 / 1024:.0f} MB")

    candidates = set()

    # パターン1: 小文字hex 32文字
    lower = set(re.findall(rb'[0-9a-f]{32}', data))
    print(f"小文字hex候補: {len(lower)}")
    candidates.update(lower)

    # パターン2: 大文字hex 32文字
    upper = set(re.findall(rb'[0-9A-F]{32}', data))
    print(f"大文字hex候補: {len(upper)}")
    candidates.update(upper)

    # パターン3: 混合ケースhex 32文字
    mixed = set(re.findall(rb'[0-9a-fA-F]{32}', data))
    print(f"混合hex候補: {len(mixed)}")
    candidates.update(mixed)

    # 重複排除（大文字小文字を区別）
    decoded = set()
    for c in candidates:
        decoded.add(c.decode('ascii', errors='ignore'))

    print(f"合計ユニーク候補: {len(decoded)}")
    return decoded


def main():
    dump_path = sys.argv[1] if len(sys.argv) > 1 else DUMP_PATH
    edb_path = sys.argv[2] if len(sys.argv) > 2 else EDB_PATH

    if not os.path.exists(dump_path):
        print(f"Error: {dump_path} が見つかりません")
        sys.exit(1)

    candidates = extract_candidates(dump_path)

    print(f"\n対象DB: {edb_path}")
    print(f"試行パターン: 各候補 × 4 (key/hexkey × legacy/non-legacy)")
    print(f"最大試行数: {len(candidates) * 4}")
    print("=" * 60)

    start = time.time()
    tried = 0

    for i, passphrase in enumerate(sorted(candidates)):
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

                    result_path = os.path.join(os.path.dirname(dump_path), "found_passphrase.txt")
                    with open(result_path, "w") as rf:
                        rf.write(f"passphrase={passphrase}\n")
                        rf.write(f"method={key_type}\n")
                        rf.write(f"legacy={legacy}\n")
                    print(f"  保存先: {result_path}")
                    return

        if (i + 1) % 1000 == 0:
            elapsed = time.time() - start
            rate = tried / elapsed if elapsed > 0 else 0
            remaining = (len(candidates) * 4 - tried) / rate if rate > 0 else 0
            print(f"  進捗: {i+1}/{len(candidates)} ({tried}試行, {elapsed:.0f}秒経過, 残り約{remaining:.0f}秒)")

    elapsed = time.time() - start
    print(f"\n{'=' * 60}")
    print(f"全候補で復号に失敗しました")
    print(f"試行数: {tried}, 所要時間: {elapsed:.1f}秒")


if __name__ == "__main__":
    main()

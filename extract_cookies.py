#!/usr/bin/env python3
"""从 Chrome Cookies DB 提取超星 cookie, 输出 cookies.txt 格式。

macOS Chrome: key = PBKDF2-SHA1(pw, 'saltysalt', 1003, 16)
              AES-128-CBC, IV = b' '*16
Chrome 127+ 明文前 32 字节为 domain hash 前缀, 需剥离。
"""
import hashlib
import sqlite3
import subprocess
import sys
import shutil
import os

DB = '/tmp/ck.db'
PW = subprocess.check_output(
    ['security', 'find-generic-password', '-w', '-s', 'Chrome Safe Storage', '-a', 'Chrome']
).strip()

KEY = hashlib.pbkdf2_hmac('sha1', PW, b'saltysalt', 1003, 16).hex()
IV = (b' ' * 16).hex()


def decrypt(blob):
    if not blob:
        return ''
    if blob[:3] not in (b'v10', b'v11'):
        return blob.decode('utf-8', 'replace')
    ct = blob[3:]
    try:
        out = subprocess.run(
            ['openssl', 'enc', '-aes-128-cbc', '-d', '-K', KEY, '-iv', IV, '-nopad'],
            input=ct, capture_output=True, check=True
        ).stdout
    except subprocess.CalledProcessError:
        return ''
    # 去 PKCS7 padding
    if out and 1 <= out[-1] <= 16:
        out = out[:-out[-1]]
    # Chrome 127+ 32 字节 domain hash 前缀
    if len(out) > 32:
        try:
            out[32:].decode('utf-8')
            cand = out[32:]
            if cand and all(32 <= b < 127 for b in cand[:1]):
                out = cand
        except UnicodeDecodeError:
            pass
    return out.decode('utf-8', 'replace')


def main():
    if not os.path.exists(DB):
        print('no db', file=sys.stderr)
        sys.exit(1)
    db = sqlite3.connect(DB)
    rows = db.execute(
        "select host_key,name,encrypted_value,value from cookies "
        "where host_key like '%chaoxing%' order by host_key,name"
    ).fetchall()

    want_hosts = {'.chaoxing.com'}
    pairs = {}
    detail = []
    for host, name, enc, val in rows:
        v = decrypt(enc) or val
        if not v:
            continue
        detail.append((host, name, v))
        if host in want_hosts:
            pairs[name] = v

    print('=== KEY COOKIES ===')
    for host, name, v in detail:
        if host == '.chaoxing.com':
            print(f'{name} = {v[:80]}')

    cookie_str = ';'.join(f'{k}={v}' for k, v in pairs.items())
    out = sys.argv[1] if len(sys.argv) > 1 else 'cookies.new.txt'
    with open(out, 'w') as f:
        f.write(cookie_str)
    print(f'\nwrote {out} ({len(pairs)} pairs, {len(cookie_str)} bytes)')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""화면 판 번호(2026-12-14): docs/index.html의 `const GK_B = "…";` 자리에 판 번호를 넣고 docs/version.txt에 같이 씀.
판 번호 = 그 자리를 비운 index.html 내용의 md5 앞 8자리 → 다시 돌려도 같은 값(내용이 바뀔 때만 바뀜).
열린 화면은 version.txt가 자기 판과 다르면 새로 받아 새로고침(폰이 예전 index.html을 복원하던 문제 대비).
docs/index.html을 고치면 push 전에: python3 tools/stamp_version.py   (잊어도 화면은 그대로 동작, 그 변경만 열린 탭에 자동으로 안 퍼짐)"""
import hashlib, os, re
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
page = os.path.join(root, 'docs', 'index.html')
s = open(page, encoding='utf-8').read()
pat = re.compile(r'const GK_B = "(?:[0-9a-f]{8})?";')
assert len(pat.findall(s)) == 1, 'docs/index.html에 const GK_B = "…"; 가 한 번 있어야 함'
ver = hashlib.md5(pat.sub('const GK_B = "";', s).encode('utf-8')).hexdigest()[:8]
out = pat.sub('const GK_B = "%s";' % ver, s)
if out != s:
    open(page, 'w', encoding='utf-8').write(out)
# 페이지를 먼저 쓰고 판 번호를 뒤에(판 번호만 새것이고 페이지는 옛것인 때가 없게)
open(os.path.join(root, 'docs', 'version.txt'), 'w', encoding='utf-8').write(ver + '\n')
print('판', ver, '(바뀜)' if out != s else '(그대로)')

#!/usr/bin/env python3
"""Validate distributable content without importing or starting the workbench."""
import ast
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    files=sorted(p for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.parts)
    forbidden={'data','recordings','.venv','node_modules','__pycache__'}
    personal=(str(Path.home())+'/',)
    for path in files:
        rel=path.relative_to(ROOT)
        assert not forbidden.intersection(rel.parts),str(rel)
        assert not path.is_symlink(),str(rel)
        assert path.suffix not in ('.sqlite3','.sqlite','.db','.log','.pyc','.mp4','.flv','.jpg','.png'),str(rel)
        body=path.read_text()
        assert not any(value in body for value in personal), '个人示例或绝对路径：'+str(rel)
        assert not re.search(r'(?:ghp_|github_pat_|sk-proj-)[A-Za-z0-9_]{16,}',body), '疑似凭据：'+str(rel)
        if path.suffix=='.py':ast.parse(body,filename=str(rel))
    skill=(ROOT/'SKILL.md').read_text()
    assert skill.startswith('---\nname: live-monitor-workbench\ndescription: ')
    for target in re.findall(r'\]\((references/[^)]+)\)',skill):
        assert (ROOT/target).is_file(),target
    manifest=ROOT/'MANIFEST.json'
    if manifest.exists():
        expected=json.loads(manifest.read_text())['sha256']
        actual={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p!=manifest}
        assert actual==expected,'文件清单或哈希发生变化；打包前重新生成 MANIFEST.json'
    print('发布包检查通过：'+str(len(files))+' 个文件；未包含运行数据、个人示例或已知凭据格式。')


if __name__=='__main__':main()

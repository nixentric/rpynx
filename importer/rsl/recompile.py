"""--recompile and --decompile: Python 2 games for the Ren'Py 8.5.3 runtime."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

from .common import examples, read_text, Refused
from .rpa import rpa_index
from .tools import find_tool, run


# --decompile: third_party/unrpyc/fetch.sh puts unrpyc here; it runs on the importer's Python.
UNRPYC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                      "build", "unrpyc", "unrpyc", "unrpyc.py")
DECOMPILERS = ("unrpyc", "rpycdec")   # --decompiler; the first is the default (docs/IMPORTER.md compares them)
DECOMPILE_TIMEOUT = 600           # seconds for all of a game's sourceless scripts


def bundled_tool(name):
    """The path of a decompiler embedded in the packaged program (build_app.py adds
    unrpyc/rpycdec as binaries), or None. PyInstaller's --onefile extracts them beside
    the program at start (sys._MEIPASS); a --onedir app has them in its MacOS folder."""
    if not getattr(sys, "frozen", False):
        return None
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(sys.executable)
    for exe in (name, name + ".exe"):
        path = os.path.join(base, exe)
        if os.path.isfile(path):
            return path
    return None


def rpa_with_scripts(gamedir, files):
    """The first .rpa that holds compiled scripts (.rpyc/.rpymc), or that cannot be
    checked, as a reason string. Ren'Py 8 loads .rpyc from inside an archive, and a
    Python 2 script there cannot be loaded or rewritten, so recompiling such a game
    would crash it; a media-only archive is fine. The index is read as plain data
    (rpa.rpa_index), never unpickled."""
    for rel, _ in sorted(f for f in files if f[0].lower().endswith(".rpa")):
        try:
            index = rpa_index(os.path.join(gamedir, rel))
        except (ValueError, zlib.error, OSError, KeyError, IndexError, TypeError) as e:
            return "%s (its index cannot be read: %s)" % (rel, e)
        if index is None:
            return "%s (custom format; its index cannot be read)" % rel
        scripts = sorted(name for name in index if name.lower().endswith((".rpyc", ".rpymc")))
        if scripts:
            return "%s holds %d compiled script(s) (%s)" % (rel, len(scripts), examples(scripts, 3))
    return None


def recompile_files(files, warnings, decompile=False, gamedir=None):
    """--recompile: drop the Python 2 .rpyc so Ren'Py 8.5.3 compiles the .rpy sources
    with Python 3. Refuses when scripts could be missing their source, unless they are to
    be decompiled, and when an .rpa holds compiled scripts or cannot be checked (see
    rpa_with_scripts). Returns (files to export, compiled scripts to decompile)."""
    names = {r for r, _ in files}
    if gamedir is not None:
        why = rpa_with_scripts(gamedir, files)
        if why:
            raise Refused("--recompile: %s；反编译器无法处理压缩包内部 - "
                          "请加 --unrpa 解开压缩包（解开到导出暂存区，源目录不变）" % why)
    compiled = [r for r in names if r.lower().endswith((".rpyc", ".rpymc"))]
    orphans = sorted(r for r in compiled if r[:-1] not in names)
    outside = [r for r in orphans if not r.startswith("tl/")]
    if outside and not decompile:
        raise Refused("--recompile: %d compiled scripts have no .rpy source (%s); add --decompile to "
                      "rebuild them with unrpyc" % (len(outside), examples(outside)))
    if orphans and not decompile:
        warnings.append("--recompile left out %d compiled translation files with no source (%s); "
                        "those translations may be missing" % (len(orphans), examples(orphans)))
    warnings.append("recompiled: Ren'Py 8.5.3 compiles the .rpy sources with Python 3 on the first "
                    "launch (slow once). Python 2 code can behave differently under Python 3 without "
                    "any error (for example, / on integers gives a float), so check the game's logic; "
                    "saves from the original game will not load")
    return recompiled(files), orphans if decompile else []


def recompiled(files):
    """What --recompile exports: no compiled scripts, no cache/."""
    return [(r, s) for r, s in files if not r.lower().endswith((".rpyc", ".rpymc")) and not r.startswith("cache/")]


def find_unrpyc():
    """How to run unrpyc: the exe embedded in the packaged program, or its source from
    fetch.sh run on the importer's own Python (3.9+); None when neither is there."""
    return bundled_tool("unrpyc") or (UNRPYC if os.path.isfile(UNRPYC) else None)


def decompile_scripts(gamedir, compiled, tool, workdir, warnings, rpycdec_python=None):
    """--decompile: rebuild the .rpy of compiled scripts with tool, "unrpyc" or "rpycdec"
    (DECOMPILERS). Both unpickle them, so they run in their own process on copies in
    workdir, never in the importer. A script the tool cannot decompile is refused, or under
    tl/ left out with a warning, as recompile_files() does with sourceless ones.
    rpycdec_python: an interpreter that has rpycdec, else rpycdec on PATH; the packaged
    program runs the rpycdec exe embedded in it (build_app.py).
    Returns {decompiled .rpy: path}."""
    work = tempfile.mkdtemp(prefix="decompile-", dir=workdir)
    copies = os.path.join(work, "game")
    env = None
    if tool == "unrpyc":
        unrpyc = find_unrpyc()
        if not unrpyc:
            raise Refused("--decompile：未找到 unrpyc；打包程序应自带它（重新构建时请先运行 "
                          "third_party/unrpyc/fetch.sh），从源码运行时同样需要 fetch.sh "
                          "获取，并用 Python 3.9+ 运行导入器")
        # --no-init-offset: its init offset guess is only safe for Ren'Py 8 (the output is the same game).
        # The embedded exe runs directly; the source runs on the importer's Python.
        cmd = [unrpyc, "--no-init-offset", copies] if unrpyc.endswith(".exe") \
            else [sys.executable, unrpyc, "--no-init-offset", copies]
    else:
        bundled = bundled_tool("rpycdec")
        # The embedded exe runs directly; from source it is `-m rpycdec` on its Python.
        cmd = [rpycdec_python, "-m", "rpycdec"] if rpycdec_python \
            else ([bundled, "decompile", copies] if bundled else [find_tool(("rpycdec",)), "decompile", copies])
        if not cmd[0]:
            raise Refused("--decompile：未找到 rpycdec；打包程序应自带它（重新构建时请 "
                          "`pip install rpycdec`），从源码运行时也请安装它（需要 Python 3.10+），"
                          "或用 --rpycdec-python 指定其解释器")
        env = dict(os.environ, RPYCDEC_NO_WARNING="1")
    for rel in compiled:
        target = os.path.join(copies, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(gamedir, *rel.split("/")), target)
    try:
        # cwd holds only the copies: `python -m` puts it on sys.path.
        r = run(cmd, cwd=work, timeout=DECOMPILE_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        raise Refused("--decompile: %s did not finish in %d s" % (tool, DECOMPILE_TIMEOUT))
    except OSError as e:
        raise Refused("--decompile: cannot run %s: %s" % (cmd[0], e))
    if r.returncode:   # rpycdec stops at the first script it cannot read; unrpyc exits 0 then
        err = [l for l in r.stderr.splitlines() if l.strip()] or ["exit %d" % r.returncode]
        # rpycdec prints the path with either separator (it reports cwd-relative ones as
        # …/game\tl\…); normalize first, then strip the work folder.
        why = next((l for l in err if l.startswith("ERROR:")), err[-1])
        why = why.replace("\\", "/").replace(copies.replace("\\", "/") + "/", "")
        raise Refused("--decompile：%s 失败：%s" % (tool, why[:300]))
    # unrpyc goes on, logging each failure as "Error while decompiling <resolved path>:" and a traceback.
    errors = {os.path.normcase(p) for p in re.findall(r"^Error while decompiling (.+):$", r.stdout, re.M)}
    out, failed = {}, []
    for rel in compiled:
        src = os.path.join(copies, *rel.split("/"))
        if os.path.normcase(os.path.realpath(src)) in errors or not os.path.isfile(src[:-1]):
            failed.append(rel)
        else:
            out[rel[:-1]] = src[:-1]
    cause = re.search(r"^Traceback \(most recent call last\):\n(?:[ \t].*\n)*(.+)$", r.stdout, re.M)
    cause = " (first error: %s)" % cause.group(1)[:200] if cause else ""
    outside = [rel for rel in failed if not rel.startswith("tl/")]
    if outside:
        raise Refused("--decompile: %s could not decompile %d of %d scripts (%s)%s; the game needs "
                      "them" % (tool, len(outside), len(compiled), examples(outside), cause))
    if failed:
        warnings.append("%s could not decompile %d translation files (%s)%s; they are left out, so "
                        "those translations may be missing" % (tool, len(failed), examples(failed), cause))
    mark = {"unrpyc": "<<<COULD NOT DECOMPILE", "rpycdec": "# <unrecognized:"}[tool]
    partial = [rel for rel, p in out.items() if mark in read_text(p)]
    fixed = fix_empty_atl_blocks(out)
    if out:
        warnings.append("用 %s 反编译了 %d 个没有 .rpy 源文件的脚本（%s）。反编译结果可能与原文件不同："
                        "注释和格式会丢失，语句也可能被误读，请通玩整个游戏以确认"
                        % (tool, len(out), examples(out)))
    if fixed:
        warnings.append("%d 个反编译脚本的空 ATL 块已修复为 Ren'Py 8 语法（%s）；原游戏在 Ren'Py 6.x "
                        "接受空块" % (len(fixed), examples(fixed)))
    if partial:
        warnings.append("%s could not decompile some statements in %s; they are left as comments "
                        "(search for %r) and the game may break there" % (tool, examples(partial), mark))
    return out


EMPTY_ATL = re.compile(r"^(\s*(?:scene|show|hide|window|with|play|stop|queue|pause)\b[^:\n]*):$")


def fix_empty_atl_blocks(out):
    """Ren'Py 6.x allowed an ATL block with no clauses (`scene bg:` and nothing in it);
    8.5.3 refuses the file with "expects a non-empty block" (katawa-shoujo's decompiled
    scripts). A decompiled line that ends in ':' but is followed by nothing indented
    under it loses its colon, turning the empty block into the plain statement."""
    fixed = []
    for rel, path in out.items():
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            lines = f.read().splitlines()
        changed = False
        for i, line in enumerate(lines):
            if not EMPTY_ATL.match(line):
                continue
            nxt = next((l for l in lines[i + 1:] if l.strip()), "")
            if nxt.strip().startswith("#") :
                nxt = next((l for l in lines[i + 1:] if l.strip() and not l.strip().startswith("#")), "")
            indent = len(line) - len(line.lstrip())
            if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= indent:
                lines[i] = line[:-1]
                changed = True
        if changed:
            with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                f.write("\n".join(lines) + "\n")
            fixed.append(rel)
    return fixed

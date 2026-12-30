"""CouponGuard 官方 CLI 只读桥接骨架（v0.64）。

定位：嘉立创 EDA 桌面端 V4.1.70+ 内置 lceda-pro CLI/MCP
（官方 CLI 文档 https://prodocs.lceda.cn/cn/api/guide/cli.html ）。
接通后可只读拿官方 DRC/工程数据，绕过离线解析 .epro 的
低提取率；但命令细节（子命令名、参数、输出形态、会话/无头
行为）尚未经 dot 实机核对，本模块不编造、不假装联调过。

本版只做骨架，全部只读、绝不假绿：
- find_lceda_pro()：先查环境变量 COUPONGUARD_LCEDA_PRO
  显式指定，再查 PATH，最后查常见安装路径候选
  （UNVERIFIED_CANDIDATE_PATHS，未经实机核对，仅作探测
  候选，命中也如实标注来源）。
- probe_official_cli()：对找到的可执行文件跑 --version
  （带超时，纯标准库 subprocess、不用 shell），解析
  版本号；不存在/超时/非零退出/输出解析不了，一律
  结构化返回失败原因，永不抛异常。
- check_official_cli()：无论探测成功与否都只返回一条
  ⚪ 灰灯 finding（OFFICIAL-CLI-001）——探测到版本只
  说明 CLI 在场，官方 DRC 并未运行，命令模板仍是
  UNVERIFIED 占位，绝不给绿灯洗白未验证的结论。

命令模板见 COMMAND_TEMPLATES：除 --version 探测外，
drc/project 等条目全部标 UNVERIFIED 且本版不执行；
等 dot 实机核对命令细节后，再逐条换成实证命令并
补真机回归，在此之前引用本模块不得宣称已联调。
"""
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

# 候选命令名（官方 CLI 文档称 lceda-pro；其余为容错候选，
# 探测到哪个用哪个，不代表官方命名，与 drc_bridge 同口径）
CANDIDATE_NAMES = ("lceda-pro", "lceda_pro", "lcedapro",
                   "lceda-pro.exe", "lceda_pro.exe")

ENV_OVERRIDE = "COUPONGUARD_LCEDA_PRO"

# 常见安装路径候选（UNVERIFIED：未经 dot 实机核对的推测
# 路径，仅在 PATH 找不到时逐个探测文件是否存在；命中时
# finding 里如实标注「候选路径命中，待实机核对」，
# 不得当作官方安装位置引用）
UNVERIFIED_CANDIDATE_PATHS = (
    # Windows（嘉立创 EDA 桌面端常见安装形态，待核对）
    r"C:\Program Files\LCEDA-Pro\lceda-pro.exe",
    r"C:\Program Files (x86)\LCEDA-Pro\lceda-pro.exe",
    r"C:\Program Files\JLCEDA\lceda-pro.exe",
    # macOS（待核对）
    "/Applications/LCEDA-Pro.app/Contents/MacOS/lceda-pro",
    "/Applications/JLCEDA.app/Contents/MacOS/lceda-pro",
    # Linux（待核对）
    "/opt/lceda-pro/lceda-pro",
    "/usr/local/bin/lceda-pro",
    "~/.local/bin/lceda-pro",
)

# 命令模板：version 为本版实际执行的只读探测；
# 其余全部 UNVERIFIED 占位、本版不执行，等 dot 实机
# 核对子命令/参数/输出形态后再填实证命令。
COMMAND_TEMPLATES = {
    "version": {
        "argv": ("{exe}", "--version"),
        "status": "probe_only",
        "note": "只读版本探测；输出形态未经实机核对，"
                "解析不了即灰灯",
    },
    "drc": {
        "argv": None,
        "status": "UNVERIFIED",
        "note": "官方 DRC 子命令/参数/输出形态待 dot 实机"
                "核对，本版不执行、不编造命令名",
    },
    "project_info": {
        "argv": None,
        "status": "UNVERIFIED",
        "note": "工程数据只读导出命令待 dot 实机核对，"
                "本版不执行",
    },
}

_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
DEFAULT_TIMEOUT = 5.0
_MAX_OUTPUT_CHARS = 2000


def _clean(text):
    """输出摘要清洗：去控制字符、截断，防终端转义伪造。"""
    s = "" if text is None else str(text)
    s = s.encode("utf-8", "replace").decode("utf-8")
    s = "".join(" " if ch in "\t\r\n" else
                "�" if ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                else ch for ch in s)
    s = " ".join(s.split())
    return s[:_MAX_OUTPUT_CHARS]


def find_lceda_pro(candidates=None, search_paths=None, environ=None):
    """定位 lceda-pro 可执行文件。永不抛异常，返回：
    {"path": str|None, "source": "env"|"path"|"candidate"|None,
     "reason": str}
    顺序：环境变量显式指定 > PATH > UNVERIFIED 候选路径。
    环境变量指定但文件不存在时如实报错，不回退猜测。
    """
    # v0.70 对抗：畸形入参（candidates/search_paths/environ
    # 非预期形态）曾直接崩溃，与「永不抛异常」承诺矛盾；
    # 字符串按单个候选、非字符串条目跳过、environ 非 dict
    # 按空处理、环境变量值非字符串如实报错不回退。
    env = os.environ if environ is None else environ
    if not isinstance(env, dict):
        env = {}
    if isinstance(candidates, str):
        candidates = [candidates]
    names = tuple(c for c in candidates
                  if isinstance(c, str) and c.strip()) \
        if candidates else CANDIDATE_NAMES
    if isinstance(search_paths, str):
        search_paths = [search_paths]
    paths = (tuple(c for c in search_paths
                   if isinstance(c, (str, os.PathLike)))
             if search_paths is not None
             else UNVERIFIED_CANDIDATE_PATHS)
    raw_override = env.get(ENV_OVERRIDE)
    if raw_override is not None \
            and not isinstance(raw_override, str):
        return {"path": None, "source": None,
                "reason": f"环境变量 {ENV_OVERRIDE} 值形态非法"
                          "（须为路径字符串），待确认"}
    override = (raw_override or "").strip()
    if override:
        p = Path(override).expanduser()
        if p.is_file():
            return {"path": str(p), "source": "env",
                    "reason": f"环境变量 {ENV_OVERRIDE} 指定"}
        return {"path": None, "source": None,
                "reason": f"环境变量 {ENV_OVERRIDE} 指向 "
                          f"{_clean(override)}，但文件不存在"}
    for name in names:
        found = shutil.which(name)
        if found:
            return {"path": found, "source": "path",
                    "reason": f"PATH 中找到 {_clean(name)}"}
    for cand in paths:
        try:
            p = Path(cand).expanduser()
            if p.is_file():
                return {"path": str(p), "source": "candidate",
                        "reason": "常见安装路径候选命中"
                                  "（UNVERIFIED，待实机核对）"}
        except OSError:
            continue
    return {"path": None, "source": None,
            "reason": f"PATH 中未找到 "
                      f"{'/'.join(names) or '（候选名形态非法）'}，"
                      "常见安装路径候选亦无命中"
                      "（候选路径未经实机核对；需安装嘉立创 "
                      "EDA 桌面端 V4.1.70+ 并把 lceda-pro "
                      f"加入 PATH，或用 {ENV_OVERRIDE} 指定）"}


def probe_official_cli(candidates=None, search_paths=None,
                       environ=None, timeout=DEFAULT_TIMEOUT):
    """探测官方 CLI 并跑 --version。永不抛异常，返回：
    {"available": bool, "path": str|None, "source": str|None,
     "version": str|None, "returncode": int|None,
     "output_summary": str, "reason": str}
    available=True 只表示 --version 正常返回且版本号可
    解析，不表示官方 DRC 已运行或命令接口已联调。
    """
    result = {"available": False, "path": None, "source": None,
              "version": None, "returncode": None,
              "output_summary": "", "reason": ""}
    if isinstance(timeout, bool) \
            or not isinstance(timeout, (int, float)) \
            or not math.isfinite(timeout) or timeout <= 0:
        result["reason"] = (f"探测超时参数非法：{timeout!r}"
                            "（须为正有限秒数），视为不可用")
        return result
    found = find_lceda_pro(candidates=candidates,
                           search_paths=search_paths,
                           environ=environ)
    result["path"], result["source"] = found["path"], found["source"]
    if not found["path"]:
        result["reason"] = found["reason"]
        return result
    try:
        proc = subprocess.run([found["path"], "--version"],
                              capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        result["reason"] = (f"{_clean(found['path'])} --version 超时"
                            f"（>{timeout:g}s），视为不可用")
        return result
    except OSError as exc:
        result["reason"] = f"{_clean(found['path'])} 无法执行：{_clean(exc)}"
        return result
    result["returncode"] = proc.returncode
    output = (proc.stdout or "") + (proc.stderr or "")
    result["output_summary"] = _clean(output)
    if proc.returncode != 0:
        result["reason"] = (f"--version 非零退出"
                            f"（{proc.returncode}），视为不可用")
        return result
    m = _VERSION_RE.search(output)
    if not m:
        result["reason"] = ("--version 输出解析不出版本号"
                            "（输出形态未经实机核对），待确认")
        return result
    result["version"] = ".".join(g for g in m.groups() if g)
    result["available"] = True
    result["reason"] = (f"已探测到 lceda-pro "
                        f"{result['version']}（{_clean(found['path'])}，"
                        f"{found['reason']}）")
    return result


def check_official_cli(candidates=None, search_paths=None,
                       environ=None, timeout=DEFAULT_TIMEOUT):
    """官方 CLI 桥接检查：恒返回一条 ⚪ 灰灯 finding。

    探测成功也灰灯——本版只确认 CLI 在场与版本，官方
    DRC 命令模板仍 UNVERIFIED、并未运行，不能据此给
    板子任何绿灯结论。等 dot 实机核对后另行接通。
    """
    probe = probe_official_cli(candidates=candidates,
                               search_paths=search_paths,
                               environ=environ, timeout=timeout)
    if probe["available"]:
        detail = (f"{probe['reason']}；但官方 DRC/工程数据"
                  "命令细节待 dot 实机核对（模板 UNVERIFIED），"
                  "本版未运行官方检查，结论待确认")
        advice = ("等命令接口实机核对后接通只读 DRC；"
                  "在此之前以离线解析+自有规则结论为准，"
                  "灰灯不得当通过")
    else:
        detail = f"官方 CLI 未接通：{probe['reason']}，结论待确认"
        advice = ("安装嘉立创 EDA 桌面端 V4.1.70+ 并把 "
                  "lceda-pro 加入 PATH，或用 "
                  f"{ENV_OVERRIDE} 指定路径后复检；"
                  "未接通前不影响离线检查")
    return [{
        "level": "unknown",
        "rule_id": "OFFICIAL-CLI-001",
        "item": "官方 CLI 桥接",
        "detail": detail,
        "advice": advice,
        "coupon_impact": "unknown",
        "source": "official-cli",
        "cli_path": probe["path"],
        "cli_source": probe["source"],
        "cli_version": probe["version"],
        "cli_available": probe["available"],
    }]

#!/bin/sh
# CouponGuard 一键安装（macOS / Linux，v0.63）
#
# 用法：
#   curl -fsSL https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.sh | sh
#
# 做什么：从 GitHub raw 下载单文件 couponguard.pyz 到用户目录
# （默认 ~/.local/share/couponguard/），同名 .sha256 校验文件
# 可得时校验完整性，跑 --demo 四色灯自检通过后才替换旧版，
# 并在 ~/.local/bin/ 生成 couponguard 启动脚本。
# 无需管理员权限，不改系统 PATH、不改 shell 配置文件；
# 前提是本机已有 Python 3.11+（脚本只检查、不代装）。
# 可用环境变量覆盖：COUPONGUARD_PYZ_URL / COUPONGUARD_SHA256_URL /
# COUPONGUARD_HOME（安装目录）/ COUPONGUARD_BIN（启动脚本目录）。
# 卸载：删掉安装目录与启动脚本即可。
set -eu

PYZ_URL="${COUPONGUARD_PYZ_URL:-https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/dist/couponguard.pyz}"
SHA_URL="${COUPONGUARD_SHA256_URL:-$PYZ_URL.sha256}"
INSTALL_DIR="${COUPONGUARD_HOME:-$HOME/.local/share/couponguard}"
BIN_DIR="${COUPONGUARD_BIN:-$HOME/.local/bin}"
TARGET="$INSTALL_DIR/couponguard.pyz"
LAUNCHER="$BIN_DIR/couponguard"

fail() {
    echo "❌ $1" >&2
    exit 1
}

# 1) 找 Python 3.11+
PYTHON=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && \
       "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PYTHON="$cand"
        break
    fi
done
[ -n "$PYTHON" ] || fail "没找到 Python 3.11+。CouponGuard 零第三方依赖，但需要 Python 3.11 或更新版本，请先到 https://www.python.org/downloads/ 安装后重跑本脚本。"

# 2) 下载到临时文件（不直接覆盖旧版，自检过了才替换）
mkdir -p "$INSTALL_DIR" "$BIN_DIR"
TMP="$INSTALL_DIR/.couponguard.tmp.$$.pyz"
trap 'rm -f "$TMP"' EXIT INT TERM

download() {
    # $1=URL $2=输出文件；成功返回 0
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$1" -o "$2" 2>/dev/null
    elif command -v wget >/dev/null 2>&1; then
        wget -q "$1" -O "$2" 2>/dev/null
    else
        fail "本机没有 curl 也没有 wget，无法下载。请改用克隆方式：git clone https://github.com/zfh278217606-spec/CouponGuard.git"
    fi
}

echo "⬇️  下载 CouponGuard：$PYZ_URL"
if ! download "$PYZ_URL" "$TMP"; then
    fail "下载失败（网络问题，或该版本的 dist/couponguard.pyz 尚未发布到仓库）。没有装上任何东西，旧版（如有）未被动过。可改用克隆方式：git clone https://github.com/zfh278217606-spec/CouponGuard.git && cd CouponGuard && python3 couponguard.py --version"
fi
[ -s "$TMP" ] || fail "下载到的文件是空的，已放弃安装，旧版（如有）未被动过。"

# 3) sha256 校验（校验文件可得时；拿不到则明说未校验，不假装验过）
SHA_TMP="$INSTALL_DIR/.couponguard.sha256.tmp.$$"
trap 'rm -f "$TMP" "$SHA_TMP"' EXIT INT TERM
if download "$SHA_URL" "$SHA_TMP" && [ -s "$SHA_TMP" ]; then
    EXPECTED="$(awk '{print $1}' "$SHA_TMP" | head -n 1)"
    case "$EXPECTED" in
        *[!0-9a-fA-F]*|"")
            fail "校验文件内容不像 sha256（$SHA_URL），已放弃安装，旧版（如有）未被动过。" ;;
    esac
    if command -v sha256sum >/dev/null 2>&1; then
        ACTUAL="$(sha256sum "$TMP" | awk '{print $1}')"
    elif command -v shasum >/dev/null 2>&1; then
        ACTUAL="$(shasum -a 256 "$TMP" | awk '{print $1}')"
    else
        ACTUAL=""
        echo "⚠️  本机没有 sha256sum/shasum，本次未做 sha256 校验，请确认下载来源可信。"
    fi
    if [ -n "$ACTUAL" ]; then
        # 大小写不敏感比较
        EXP_LC="$(printf '%s' "$EXPECTED" | tr 'A-F' 'a-f')"
        ACT_LC="$(printf '%s' "$ACTUAL" | tr 'A-F' 'a-f')"
        [ "$EXP_LC" = "$ACT_LC" ] || fail "sha256 校验不通过：下载文件与校验文件不一致（可能下载损坏或被篡改），已放弃安装，旧版（如有）未被动过。"
        echo "✅ sha256 校验通过"
    fi
else
    echo "⚠️  没能获取 sha256 校验文件（$SHA_URL），本次未校验完整性，请确认下载来源可信。"
fi
rm -f "$SHA_TMP"

# 4) --demo 自检（四色灯合成样本，退出码 0 才算装得上）
echo "🧪 自检：跑 --demo 四色灯冒烟…"
if ! "$PYTHON" "$TMP" --demo; then
    fail "自检未通过（--demo 退出码非 0），已放弃安装，旧版（如有）未被动过。请把上面的输出发到仓库 Issue。"
fi

# 5) 替换旧版 + 生成启动脚本
mv "$TMP" "$TARGET"
trap - EXIT INT TERM
{
    echo '#!/bin/sh'
    echo '# CouponGuard 启动脚本（install.sh 生成）'
    printf 'exec %s "%s" "$@"\n' "$PYTHON" "$TARGET"
} > "$LAUNCHER"
chmod +x "$LAUNCHER"

echo ""
echo "✅ 安装完成：$TARGET"
"$PYTHON" "$TARGET" --version || true
case ":$PATH:" in
    *":$BIN_DIR:"*)
        echo "直接运行：couponguard 你的工程.epro" ;;
    *)
        echo "⚠️  $BIN_DIR 不在 PATH 里，本脚本不改你的 shell 配置。"
        echo "   要么用全路径运行：$LAUNCHER 你的工程.epro"
        echo "   要么自己把这一行加进 ~/.zshrc 或 ~/.bashrc：export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
echo "卸载：rm -rf \"$INSTALL_DIR\" \"$LAUNCHER\""

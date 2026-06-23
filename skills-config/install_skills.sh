#!/bin/bash
# =====================================================
# PSW opencode skill 一键安装脚本
# =====================================================
#
# 作用：把 skills-config/ 下的 3 个 .md 文件按标准 opencode skill
#       目录结构复制到 ~/.config/opencode/skills/psw-mcp/。
#       安装完成后，opencode 才能识别关键词 "psw模式" 并触发 skill。
#
# 适用：所有 5 种部署方案（方案 1/2/3/4/5）完成基础配置后的最后一步。
#
# 用法：
#   bash skills-config/install_skills.sh
#
# 幂等：重复执行只会覆盖旧文件，不会残留垃圾。
# =====================================================

set -e

# ---------- 变量 ----------
SKILLS_SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
OPENCODE_SKILLS_DIR="${HOME}/.config/opencode/skills"
PSW_SKILL_DIR="${OPENCODE_SKILLS_DIR}/psw-mcp"

# ---------- 校验源文件 ----------
if [ ! -f "${SKILLS_SRC_DIR}/psw-mcp-coding-guidelines.md" ]; then
    echo "❌ 找不到源文件: ${SKILLS_SRC_DIR}/psw-mcp-coding-guidelines.md"
    echo "   请在 PSW 仓库根目录执行此脚本"
    exit 1
fi

# ---------- 创建目录结构 ----------
echo "=== PSW skill 安装 ==="
echo "源目录:   ${SKILLS_SRC_DIR}"
echo "目标目录: ${PSW_SKILL_DIR}"
echo ""

mkdir -p "${PSW_SKILL_DIR}/remote"
mkdir -p "${PSW_SKILL_DIR}/local"

# ---------- 复制 3 个 skill 文件 ----------
# 目录结构映射（INSTALL.md §0.6 有完整说明）：
#   psw-mcp-coding-guidelines.md → psw-mcp/SKILL.md         (根：触发关键词 + A/B/C 编排规范)
#   psw-mcp-remote-setup.md      → psw-mcp/remote/SKILL.md  (远程 HTTP 模式)
#   psw-mcp-local-setup.md       → psw-mcp/local/SKILL.md   (本地 stdio 模式)

cp "${SKILLS_SRC_DIR}/psw-mcp-coding-guidelines.md" "${PSW_SKILL_DIR}/SKILL.md"
cp "${SKILLS_SRC_DIR}/psw-mcp-remote-setup.md"      "${PSW_SKILL_DIR}/remote/SKILL.md"
cp "${SKILLS_SRC_DIR}/psw-mcp-local-setup.md"       "${PSW_SKILL_DIR}/local/SKILL.md"

echo "✅ 3 个 skill 文件已安装："
echo "   ${PSW_SKILL_DIR}/SKILL.md         (psw-mcp-coding-guidelines)"
echo "   ${PSW_SKILL_DIR}/remote/SKILL.md  (psw-mcp-remote-setup)"
echo "   ${PSW_SKILL_DIR}/local/SKILL.md   (psw-mcp-local-setup)"
echo ""

# ---------- 验证安装 ----------
echo "=== 验证安装 ==="
EXPECTED_FILES=(
    "${PSW_SKILL_DIR}/SKILL.md"
    "${PSW_SKILL_DIR}/remote/SKILL.md"
    "${PSW_SKILL_DIR}/local/SKILL.md"
)
ALL_OK=true
for f in "${EXPECTED_FILES[@]}"; do
    if [ -f "$f" ]; then
        # 校验 frontmatter（skill 必须以 --- 开头才能被 opencode 识别）
        if head -1 "$f" | grep -q "^---$"; then
            echo "  ✅ $f"
        else
            echo "  ⚠️  $f （警告：缺少 frontmatter，opencode 可能无法识别）"
            ALL_OK=false
        fi
    else
        echo "  ❌ $f （缺失）"
        ALL_OK=false
    fi
done

if [ "$ALL_OK" = true ]; then
    echo ""
    echo "=== 安装完成 ==="
    echo ""
    echo "下一步："
    echo "  1. 重启 opencode（让新 skill 被加载）"
    echo "  2. 在对话框输入 \"psw模式\" 验证触发"
    echo "  3. 触发成功后，整个会话会进入 PSW 编排模式（A/B/C 三类流程）"
    echo ""
    echo "如需卸载：rm -rf ${PSW_SKILL_DIR}"
else
    echo ""
    echo "❌ 部分文件异常，请检查上方警告"
    exit 1
fi

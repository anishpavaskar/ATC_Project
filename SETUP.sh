#!/bin/bash
# ATC Radar — One-time project setup
# Run from wherever you want ATC_Project to live, e.g. ~/Documents/
# Usage: bash SETUP.sh

set -e  # stop on any error

echo "🛫  Setting up ATC_Project..."

# ── 1. Create directory tree ──────────────────────────────────────────
mkdir -p ATC_Project/{core,data,ui,tests,.claude/hooks}
cd ATC_Project
echo "✅ Directory tree created"

# ── 2. Copy project docs ──────────────────────────────────────────────
# Run this from the folder where CLAUDE.md / ARCHITECTURE.md / PROMPTS.md live
DOCS_DIR="$(dirname "$0")"
cp "$DOCS_DIR/CLAUDE.md"       ./CLAUDE.md
cp "$DOCS_DIR/ARCHITECTURE.md" ./ARCHITECTURE.md
cp "$DOCS_DIR/PROMPTS.md"      ./PROMPTS.md
echo "✅ Project docs copied (CLAUDE.md, ARCHITECTURE.md, PROMPTS.md)"

# ── 3. Git init ───────────────────────────────────────────────────────
git init -q
echo "*.pyc"         >> .gitignore
echo "__pycache__/"  >> .gitignore
echo ".env"          >> .gitignore
echo "*.json.bak"    >> .gitignore
git add .gitignore CLAUDE.md ARCHITECTURE.md PROMPTS.md
git commit -q -m "init: project docs and structure"
echo "✅ Git initialized + first commit"

# ── 4. Claude Flow ────────────────────────────────────────────────────
echo ""
echo "📦 Installing Claude Flow..."
npm install -g claude-flow@alpha 2>/dev/null
npx claude-flow@alpha init --verify
claude mcp add claude-flow npx claude-flow@alpha mcp start
echo "✅ Claude Flow installed and MCP registered"

# ── 5. Recommended MCPs ───────────────────────────────────────────────
echo ""
echo "🔌 Adding recommended MCPs..."
claude mcp add filesystem npx @modelcontextprotocol/server-filesystem "$(pwd)"
claude mcp add git        npx @modelcontextprotocol/server-git
echo "✅ Filesystem + Git MCPs added"

# ── 6. Copy hooks from template (safe — skips CLAUDE.md) ─────────────
TEMPLATE=~/Anish_Personal_Projects/template_project
if [ -d "$TEMPLATE" ]; then
  cp "$TEMPLATE/.claude/hooks/block-prod-direct.sh" .claude/hooks/
  cp "$TEMPLATE/.claude/hooks/format-on-write.sh"   .claude/hooks/
  cp "$TEMPLATE/.claude/settings.json"               .claude/settings.json
  echo "✅ Hooks + settings copied from template"
else
  echo "⚠️  Template project not found at $TEMPLATE — skipping hooks"
  echo "    Add hooks manually later if needed"
fi

# ── 7. Python deps ────────────────────────────────────────────────────
cat > requirements.txt << 'EOF'
streamlit>=1.32
folium>=0.16
streamlit-folium>=0.20
python-dateutil>=2.9
regex>=2024.0
pytest>=8.0
EOF
echo "✅ requirements.txt written"

# ── 8. Verify ─────────────────────────────────────────────────────────
echo ""
echo "🔍 Verification..."
python3 -c "import json; json.load(open('.claude/settings.json')); print('✅ settings.json valid')" 2>/dev/null || echo "⚠️  settings.json not found (hooks skipped)"
claude mcp list
echo ""
echo "📁 Final structure:"
find . -not -path './.git/*' -not -path './node_modules/*' | sort

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ ATC_Project ready."
echo "Next step: open this folder in VS Code"
echo "  code ."
echo "Then paste CHECKPOINT 1 from PROMPTS.md"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

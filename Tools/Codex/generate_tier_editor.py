#!/usr/bin/env python3
"""Generate the offline interactive HTML tier editor for AyameICCT Codex."""

from __future__ import annotations

import argparse
import glob
import html
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFS_DIR = REPO_ROOT / "Defs"
ZH_THINGDEF_DIR = REPO_ROOT / "Languages" / "ChineseSimplified" / "DefInjected" / "ThingDef"
RATINGS_XML = DEFS_DIR / "CodexDefs" / "AyameICCT_CodexRatings.xml"
OUTPUT_HTML = REPO_ROOT / "Tools" / "codex_tier_editor.html"

CATEGORY_META = [
    ("Weapon", "武器", 1),
    ("Apparel", "装备", 2),
    ("Mechanoid", "机械体", 3),
    ("Building", "建筑", 4),
    ("Item", "物品", 5),
]
CATEGORY_ORDER = {key: order for key, _, order in CATEGORY_META}
CATEGORY_ZH = {key: label for key, label, _ in CATEGORY_META}

PARENT_CATEGORY_MAP = {
    "BaseBullet": "Projectile",
    "BaseMechanoid": "Pawn",
    "BasePawn": "Pawn",
    "BuildingBase": "Building",
    "BenchBase": "Building",
    "BaseGun": "Item",
    "BaseGunWithQuality": "Item",
    "BaseHumanMakeableGun": "Item",
    "BaseMeleeWeapon": "Item",
    "ApparelBase": "Item",
    "ApparelMakeableBase": "Item",
    "ResourceBase": "Item",
    "MealBase": "Item",
    "MealBaseIngredientless": "Item",
    "MechSerumBase": "Item",
}

WEAPON_PARENTS = {
    "BaseGun",
    "BaseGunWithQuality",
    "BaseHumanMakeableGun",
    "BaseMeleeWeapon",
}

ALLOWED_CATEGORIES = {"Item", "Building", "Pawn", "Plant"}
VALID_TIERS = {"S+", "S", "A", "B", "C", "D", "N/A"}


def load_zh_translations() -> dict[str, str]:
    zh: dict[str, str] = {}
    for path in sorted(glob.glob(str(ZH_THINGDEF_DIR / "*.xml"))):
        tree = ET.parse(path)
        for elem in tree.getroot():
            if elem.tag and elem.text is not None:
                zh[elem.tag] = elem.text.strip().replace("\\n", "\n")
    return zh


def load_existing_ratings_and_exclusions() -> tuple[dict[str, str], set[str]]:
    ratings: dict[str, str] = {}
    excluded: set[str] = set()
    if not RATINGS_XML.exists():
        return ratings, excluded
    tree = ET.parse(RATINGS_XML)
    for cfg in tree.getroot():
        if cfg.tag != "AyameICCT.CodexRatingConfigDef":
            continue
        ex_node = cfg.find("excludedDefNames")
        if ex_node is not None:
            for li in ex_node:
                if li.text and li.text.strip():
                    excluded.add(li.text.strip())
        r_node = cfg.find("ratings")
        if r_node is not None:
            for child in r_node:
                if child.tag == "li":
                    dn = (child.findtext("defName") or "").strip()
                    tier = (child.findtext("tier") or "").strip().upper()
                else:
                    dn = child.tag.strip()
                    tier = (child.text or "").strip().upper()
                if dn and tier in VALID_TIERS:
                    ratings[dn] = tier
    return ratings, excluded


def infer_category(elem: ET.Element) -> str:
    explicit = (elem.findtext("category") or "").strip()
    if explicit:
        return explicit
    parent = elem.attrib.get("ParentName", "").strip()
    if parent in PARENT_CATEGORY_MAP:
        return PARENT_CATEGORY_MAP[parent]
    if elem.find("projectile") is not None:
        return "Projectile"
    if elem.find("race") is not None:
        return "Pawn"
    if elem.find("building") is not None:
        return "Building"
    return "Item"


def is_excluded_by_extension(elem: ET.Element) -> bool:
    ext_list = elem.find("modExtensions")
    if ext_list is None:
        return False
    for li in ext_list:
        cls = li.attrib.get("Class", "")
        if cls.endswith("DefModExtension_CodexExcluded"):
            return True
    return False


def classify_thing(elem: ET.Element, thing_category: str) -> str:
    if thing_category == "Pawn" or elem.find("race") is not None:
        return "Mechanoid"
    if thing_category == "Building":
        return "Building"
    parent = elem.attrib.get("ParentName", "").strip()
    if parent in WEAPON_PARENTS or elem.find("weaponTags") is not None or elem.find("verbs") is not None:
        return "Weapon"
    if elem.find("apparel") is not None or parent in ("ApparelBase", "ApparelMakeableBase"):
        return "Apparel"
    return "Item"


def collect_codex_entries() -> list[dict[str, str]]:
    zh = load_zh_translations()
    ratings, excluded = load_existing_ratings_and_exclusions()
    entries: list[dict[str, str]] = []

    for path in sorted(glob.glob(str(DEFS_DIR / "**" / "*.xml"), recursive=True)):
        tree = ET.parse(path)
        rel_source = os.path.relpath(path, REPO_ROOT).replace("\\", "/")
        for elem in tree.getroot():
            if elem.tag != "ThingDef":
                continue
            if elem.attrib.get("Abstract", "").lower() == "true":
                continue
            def_name = (elem.findtext("defName") or "").strip()
            en_label = (elem.findtext("label") or "").strip()
            if not def_name or not en_label:
                continue
            if def_name in excluded or is_excluded_by_extension(elem):
                continue

            thing_category = infer_category(elem)
            if thing_category not in ALLOWED_CATEGORIES:
                continue
            if (
                elem.find("projectile") is not None
                or elem.find("mote") is not None
                or elem.find("filth") is not None
                or elem.find("skyfaller") is not None
            ):
                continue
            if (elem.findtext("isUnfinishedThing") or "").strip().lower() == "true":
                continue
            thing_class = (elem.findtext("thingClass") or "").strip()
            if thing_class in ("MinifiedThing", "Corpse") or def_name.startswith(
                ("Blueprint_", "Frame_", "Corpse_", "Unfinished")
            ):
                continue

            codex_cat = classify_thing(elem, thing_category)
            en_desc = (elem.findtext("description") or "").strip().replace("\\n", "\n")
            zh_label = zh.get(f"{def_name}.label", en_label)
            zh_desc = zh.get(f"{def_name}.description", en_desc)
            may_require = elem.attrib.get("MayRequire", "")

            entries.append(
                {
                    "defName": def_name,
                    "category": codex_cat,
                    "categoryZh": CATEGORY_ZH[codex_cat],
                    "zhLabel": zh_label,
                    "enLabel": en_label,
                    "description": zh_desc,
                    "tier": ratings.get(def_name, ""),
                    "source": rel_source,
                    "mayRequire": may_require,
                }
            )

    entries.sort(key=lambda e: (CATEGORY_ORDER[e["category"]], e["zhLabel"].lower(), e["defName"]))
    return entries


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>星际茶餐厅图鉴 · 超模等级填写表</title>
<style>
  :root {
    --bg: #111418;
    --panel: #181d23;
    --panel-2: #1f252e;
    --border: #2e3642;
    --text: #e6ebf0;
    --muted: #93a0b0;
    --accent: #6cb4ee;
    --tier-splus: #ff73d9;
    --tier-s: #ffc73d;
    --tier-a: #f5735c;
    --tier-b: #73c2fa;
    --tier-c: #cbd5e1;
    --tier-d: #94a3b8;
    --tier-na: #8c99a8;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", system-ui, -apple-system, sans-serif;
    font-size: 14px;
    line-height: 1.5;
  }
  .wrap {
    max-width: 1380px;
    margin: 0 auto;
    padding: 20px 24px 48px;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 0.3px;
  }
  .subtitle {
    color: var(--muted);
    font-size: 13px;
    margin-top: 2px;
  }
  .stats-pill {
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 6px 14px;
    font-size: 13px;
    color: var(--text);
  }
  .rubric {
    margin-top: 14px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 16px;
  }
  .rubric-head {
    font-weight: 600;
    margin-bottom: 8px;
    color: #dbe4ee;
  }
  .rubric-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 8px 14px;
    font-size: 13px;
  }
  .rubric-item {
    display: flex;
    align-items: flex-start;
    gap: 8px;
  }
  .tier-tag {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 24px;
    height: 22px;
    border-radius: 4px;
    font-weight: 700;
    font-size: 12px;
    border: 1px solid currentColor;
    background: rgba(255,255,255,0.04);
    flex-shrink: 0;
  }
  .t-SPlus { color: var(--tier-splus); }
  .t-S { color: var(--tier-s); }
  .t-A { color: var(--tier-a); }
  .t-B { color: var(--tier-b); }
  .t-C { color: var(--tier-c); }
  .t-D { color: var(--tier-d); }
  .t-NA { color: var(--tier-na); }
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin: 16px 0 12px;
  }
  .cat-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .btn {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    cursor: pointer;
    transition: background 0.12s, border-color 0.12s;
  }
  .btn:hover { background: #28303b; border-color: #465366; }
  .btn.active {
    background: #2b3c50;
    border-color: var(--accent);
    color: #fff;
  }
  .btn.primary {
    background: #2563eb;
    border-color: #3b82f6;
    color: #fff;
    font-weight: 600;
  }
  .btn.primary:hover { background: #1d4ed8; }
  .btn.danger { color: #fca5a5; border-color: #5b2c2c; }
  .btn.danger:hover { background: #3b1e1e; }
  .search-wrap {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  input[type="search"], select {
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
    outline: none;
  }
  input[type="search"]:focus, select:focus { border-color: var(--accent); }
  .main-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 400px;
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 1120px) {
    .main-grid { grid-template-columns: 1fr; }
  }
  .table-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  thead th {
    background: var(--panel-2);
    color: var(--muted);
    font-weight: 600;
    text-align: left;
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    font-size: 12px;
  }
  tbody td {
    padding: 10px 12px;
    border-bottom: 1px solid #232932;
    vertical-align: top;
  }
  tbody tr:last-child td { border-bottom: none; }
  tbody tr:hover { background: rgba(255,255,255,0.025); }
  .cat-badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 12px;
    background: #232a34;
    border: 1px solid #354050;
    color: #cbd5e1;
    white-space: nowrap;
  }
  .item-name {
    font-weight: 600;
    color: #f1f5f9;
  }
  .item-meta {
    margin-top: 2px;
    font-size: 12px;
    color: var(--muted);
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    word-break: break-all;
  }
  .item-en {
    font-size: 12px;
    color: #7d8a9a;
  }
  .desc-text {
    font-size: 12.5px;
    color: #b8c4d0;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    cursor: pointer;
    white-space: pre-line;
  }
  .desc-text.expanded {
    display: block;
    -webkit-line-clamp: unset;
  }
  .tier-group {
    display: inline-flex;
    gap: 4px;
    flex-wrap: nowrap;
  }
  .tier-btn {
    min-width: 30px;
    height: 28px;
    padding: 0 7px;
    border-radius: 5px;
    border: 1px solid var(--border);
    background: #14181e;
    color: var(--muted);
    font-weight: 700;
    font-size: 12px;
    cursor: pointer;
    transition: all 0.1s;
  }
  .tier-btn:hover { border-color: #5b697c; color: var(--text); }
  .tier-btn.clear-btn { font-weight: 500; min-width: 42px; }
  .tier-btn.selected-SPlus { background: rgba(255, 115, 217, 0.2); border-color: var(--tier-splus); color: var(--tier-splus); }
  .tier-btn.selected-S { background: rgba(255, 199, 61, 0.2); border-color: var(--tier-s); color: var(--tier-s); }
  .tier-btn.selected-A { background: rgba(245, 115, 92, 0.2); border-color: var(--tier-a); color: var(--tier-a); }
  .tier-btn.selected-B { background: rgba(115, 194, 250, 0.2); border-color: var(--tier-b); color: var(--tier-b); }
  .tier-btn.selected-C { background: rgba(203, 213, 225, 0.2); border-color: var(--tier-c); color: var(--tier-c); }
  .tier-btn.selected-D { background: rgba(148, 163, 184, 0.2); border-color: var(--tier-d); color: var(--tier-d); }
  .tier-btn.selected-NA { background: rgba(140, 153, 168, 0.2); border-color: var(--tier-na); color: var(--tier-na); }
  .tier-btn.selected-empty { background: #262e38; border-color: #64748b; color: #e2e8f0; }
  .export-card {
    position: sticky;
    top: 16px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
  }
  .export-card h2 {
    margin: 0 0 6px;
    font-size: 15px;
  }
  .export-hint {
    font-size: 12px;
    color: var(--muted);
    margin: 0 0 10px;
  }
  .export-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 10px;
  }
  pre.xml-out {
    margin: 0;
    background: #0d1014;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 12px;
    color: #d1e3f8;
    max-height: 460px;
    overflow: auto;
    white-space: pre;
  }
  .toast {
    position: fixed;
    right: 20px;
    bottom: 20px;
    background: #1e293b;
    border: 1px solid var(--accent);
    color: #fff;
    padding: 9px 14px;
    border-radius: 6px;
    font-size: 13px;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s;
  }
  .toast.show { opacity: 1; }
  .import-box {
    margin-top: 10px;
    display: none;
  }
  .import-box.open { display: block; }
  .import-box textarea {
    width: 100%;
    height: 110px;
    background: #0d1014;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 12px;
    resize: vertical;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>星际茶餐厅图鉴 · 超模等级填写表</h1>
      <div class="subtitle">与 C# 图鉴自动收集逻辑（<code>CodexRegistry</code>）保持一致 · 离线可用 · 自动暂存浏览器本地</div>
    </div>
    <div class="stats-pill" id="statsPill">已评级 0 / __TOTAL__</div>
  </header>

  <section class="rubric">
    <div class="rubric-head">评级说明：从 S、A、B、C、D 分别是从夯到拉。</div>
    <div class="rubric-grid">
      <div class="rubric-item"><span class="tier-tag t-SPlus">S+</span><span>特评超规格，远超常规 S 级的离谱存在。</span></div>
      <div class="rubric-item"><span class="tier-tag t-S">S</span><span>夯，远远强于环世界原版/甚至强于其他mod。</span></div>
      <div class="rubric-item"><span class="tier-tag t-A">A</span><span>顶级，明显强于原版数值模型/在和其他mod的数值对比中也可圈可点；</span></div>
      <div class="rubric-item"><span class="tier-tag t-B">B</span><span>人上人，稍微超出原版数值模型。</span></div>
      <div class="rubric-item"><span class="tier-tag t-C">C</span><span>NPC，和原版差不多。</span></div>
      <div class="rubric-item"><span class="tier-tag t-D">D</span><span>低于原版数值模型。</span></div>
      <div class="rubric-item"><span class="tier-tag t-NA">N/A</span><span>不适用，不参与数值超模评级。</span></div>
    </div>
  </section>

  <div class="toolbar">
    <div class="cat-bar" id="catBar"></div>
    <div class="search-wrap">
      <select id="statusFilter" aria-label="评级状态筛选">
        <option value="all">全部状态</option>
        <option value="unrated">仅未评级</option>
        <option value="rated">仅已评级</option>
      </select>
      <input type="search" id="searchInput" placeholder="搜索中文名 / defName / 简介…" />
    </div>
  </div>

  <div class="main-grid">
    <div class="table-card">
      <table>
        <thead>
          <tr>
            <th style="width:76px;">分组</th>
            <th style="width:240px;">名称 / defName</th>
            <th>简介摘要（点击展开全文）</th>
            <th style="width:310px;">超模等级</th>
          </tr>
        </thead>
        <tbody id="tableBody"></tbody>
      </table>
    </div>

    <aside class="export-card">
      <h2>XML 导出预览</h2>
      <p class="export-hint">目标文件：<code>Defs/CodexDefs/AyameICCT_CodexRatings.xml</code>（留空条目不输出，游戏内自动隐藏裁定行）</p>
      <div class="export-actions">
        <button class="btn primary" id="copySnippetBtn">复制 &lt;ratings&gt; 片段</button>
        <button class="btn" id="copyFullBtn">复制完整 XML</button>
        <button class="btn" id="downloadBtn">下载 XML 文件</button>
        <button class="btn" id="toggleImportBtn">导入 XML</button>
        <button class="btn danger" id="clearAllBtn">清空全部</button>
      </div>
      <div class="import-box" id="importBox">
        <textarea id="importArea" placeholder="粘贴现有的 &lt;ratings&gt; XML 片段或完整 AyameICCT_CodexRatings.xml…"></textarea>
        <div style="margin-top:6px;display:flex;gap:8px;">
          <button class="btn primary" id="applyImportBtn">应用导入</button>
          <button class="btn" id="cancelImportBtn">取消</button>
        </div>
      </div>
      <pre class="xml-out" id="xmlOut"></pre>
    </aside>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const CODEX_ENTRIES = __ENTRIES_JSON__;
const STORAGE_KEY = "ayame_icct_codex_tiers_v1";
const CATEGORIES = [
  { key: "All", label: "全部" },
  { key: "Weapon", label: "武器" },
  { key: "Apparel", label: "装备" },
  { key: "Mechanoid", label: "机械体" },
  { key: "Building", label: "建筑" },
  { key: "Item", label: "物品" }
];
const TIERS = ["S+", "S", "A", "B", "C", "D", "N/A"];
const TIER_CLASS = { "S+": "SPlus", "S": "S", "A": "A", "B": "B", "C": "C", "D": "D", "N/A": "NA" };

let state = {};
let activeCategory = "All";
let statusFilter = "all";
let searchQuery = "";

function initState() {
  const initial = {};
  for (const e of CODEX_ENTRIES) {
    if (e.tier) initial[e.defName] = e.tier;
  }
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (parsed && typeof parsed === "object") {
        for (const [k, v] of Object.entries(parsed)) {
          if (TIERS.includes(v)) initial[k] = v;
        }
      }
    }
  } catch (_) {}
  state = initial;
}

function persistState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (_) {}
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 2000);
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function buildRatingsSnippet() {
  const lines = ["    <ratings>"];
  let any = false;
  for (const cat of CATEGORIES.slice(1)) {
    const group = CODEX_ENTRIES.filter(e => e.category === cat.key && state[e.defName]);
    if (group.length === 0) continue;
    any = true;
    lines.push(`      <!-- ${cat.label} -->`);
    for (const e of group) {
      lines.push(`      <${e.defName}>${state[e.defName]}</${e.defName}> <!-- ${e.zhLabel} -->`);
    }
  }
  if (!any) {
    lines.push("      <!-- 尚未选择任何等级 -->");
  }
  lines.push("    </ratings>");
  return lines.join("\\n");
}

function buildFullXml() {
  return [
    '<?xml version="1.0" encoding="utf-8"?>',
    "<Defs>",
    "  <AyameICCT.CodexRatingConfigDef>",
    "    <defName>AyameICCT_CodexRatings</defName>",
    buildRatingsSnippet(),
    "  </AyameICCT.CodexRatingConfigDef>",
    "</Defs>",
    ""
  ].join("\\n");
}

function renderCatBar() {
  const bar = document.getElementById("catBar");
  bar.innerHTML = "";
  for (const cat of CATEGORIES) {
    const count = cat.key === "All"
      ? CODEX_ENTRIES.length
      : CODEX_ENTRIES.filter(e => e.category === cat.key).length;
    if (cat.key !== "All" && count === 0) continue;
    const btn = document.createElement("button");
    btn.className = "btn" + (activeCategory === cat.key ? " active" : "");
    btn.textContent = `${cat.label} (${count})`;
    btn.onclick = () => {
      activeCategory = cat.key;
      renderCatBar();
      renderTable();
    };
    bar.appendChild(btn);
  }
}

function updateStatsAndXml() {
  const ratedCount = CODEX_ENTRIES.filter(e => Boolean(state[e.defName])).length;
  document.getElementById("statsPill").textContent = `已评级 ${ratedCount} / ${CODEX_ENTRIES.length}`;
  document.getElementById("xmlOut").textContent = buildRatingsSnippet();
}

function renderTable() {
  const tbody = document.getElementById("tableBody");
  const q = searchQuery.trim().toLowerCase();
  const rows = CODEX_ENTRIES.filter(e => {
    if (activeCategory !== "All" && e.category !== activeCategory) return false;
    const rated = Boolean(state[e.defName]);
    if (statusFilter === "rated" && !rated) return false;
    if (statusFilter === "unrated" && rated) return false;
    if (q) {
      const hay = `${e.zhLabel} ${e.enLabel} ${e.defName} ${e.description}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (rows.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:28px;">没有匹配的图鉴条目。</td></tr>';
    return;
  }

  tbody.innerHTML = rows.map(e => {
    const cur = state[e.defName] || "";
    const tierBtns = TIERS.map(t => {
      const cls = cur === t ? `tier-btn selected-${TIER_CLASS[t]}` : "tier-btn";
      return `<button type="button" class="${cls}" data-def="${escapeHtml(e.defName)}" data-tier="${t}">${t}</button>`;
    }).join("") + `<button type="button" class="tier-btn clear-btn${cur === "" ? " selected-empty" : ""}" data-def="${escapeHtml(e.defName)}" data-tier="">留空</button>`;
    const reqNote = e.mayRequire ? ` · ${escapeHtml(e.mayRequire)}` : "";
    return `
      <tr>
        <td><span class="cat-badge">${escapeHtml(e.categoryZh)}</span></td>
        <td title="${escapeHtml(e.source)}${reqNote}">
          <div class="item-name">${escapeHtml(e.zhLabel)}</div>
          <div class="item-en">${escapeHtml(e.enLabel)}</div>
          <div class="item-meta">${escapeHtml(e.defName)}</div>
        </td>
        <td><div class="desc-text" title="点击展开/收起全文">${escapeHtml(e.description || "—")}</div></td>
        <td><div class="tier-group">${tierBtns}</div></td>
      </tr>`;
  }).join("");

  tbody.querySelectorAll(".tier-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const def = btn.dataset.def;
      const tier = btn.dataset.tier;
      if (tier) state[def] = tier;
      else delete state[def];
      persistState();
      updateStatsAndXml();
      const group = btn.parentElement;
      group.querySelectorAll(".tier-btn").forEach(b => {
        const bt = b.dataset.tier;
        b.className = "tier-btn" + (bt === "" ? " clear-btn" : "");
        if (bt === tier) {
          b.classList.add(tier ? `selected-${TIER_CLASS[tier]}` : "selected-empty");
        }
      });
    });
  });

  tbody.querySelectorAll(".desc-text").forEach(el => {
    el.addEventListener("click", () => el.classList.toggle("expanded"));
  });
}

async function copyText(text, okMsg) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      showToast(okMsg);
      return;
    }
  } catch (_) {}
  const ta = document.createElement("textarea");
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand("copy");
  document.body.removeChild(ta);
  showToast(okMsg);
}

document.getElementById("copySnippetBtn").onclick = () => copyText(buildRatingsSnippet(), "已复制 <ratings> XML 片段");
document.getElementById("copyFullBtn").onclick = () => copyText(buildFullXml(), "已复制完整 AyameICCT_CodexRatings.xml");
document.getElementById("downloadBtn").onclick = () => {
  const blob = new Blob([buildFullXml()], { type: "application/xml;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "AyameICCT_CodexRatings.xml";
  a.click();
  URL.revokeObjectURL(a.href);
  showToast("已开始下载 AyameICCT_CodexRatings.xml");
};
document.getElementById("clearAllBtn").onclick = () => {
  if (!confirm("确定清空所有已选择的超模等级吗？")) return;
  state = {};
  persistState();
  updateStatsAndXml();
  renderTable();
  showToast("已清空全部评级");
};
document.getElementById("toggleImportBtn").onclick = () => {
  document.getElementById("importBox").classList.toggle("open");
};
document.getElementById("cancelImportBtn").onclick = () => {
  document.getElementById("importBox").classList.remove("open");
};
document.getElementById("applyImportBtn").onclick = () => {
  const raw = document.getElementById("importArea").value || "";
  const validDefs = new Set(CODEX_ENTRIES.map(e => e.defName));
  const next = {};
  const tagRe = /<([A-Za-z0-9_]+)\\s*>\\s*(S\\+|[SABCDsabcd]|N\\/A|NA)\\s*<\\/\\1>/gi;
  let m;
  let count = 0;
  while ((m = tagRe.exec(raw)) !== null) {
    if (validDefs.has(m[1])) {
      const rawTier = m[2].toUpperCase();
      next[m[1]] = rawTier === "NA" ? "N/A" : rawTier;
      count++;
    }
  }
  state = next;
  persistState();
  updateStatsAndXml();
  renderTable();
  document.getElementById("importBox").classList.remove("open");
  showToast(`已导入 ${count} 条评级`);
};
document.getElementById("searchInput").addEventListener("input", e => {
  searchQuery = e.target.value;
  renderTable();
});
document.getElementById("statusFilter").addEventListener("change", e => {
  statusFilter = e.target.value;
  renderTable();
});

initState();
renderCatBar();
updateStatsAndXml();
renderTable();
</script>
</body>
</html>
"""


def render_html(entries: list[dict[str, str]]) -> str:
    entries_json = json.dumps(entries, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return (
        HTML_TEMPLATE
        .replace("__TOTAL__", str(len(entries)))
        .replace("__ENTRIES_JSON__", entries_json)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate StarCCT Codex tier editor HTML.")
    parser.add_argument("--check", action="store_true", help="Verify generated HTML matches disk without rewriting.")
    parser.add_argument("--json", action="store_true", help="Print collected entries as JSON.")
    args = parser.parse_args()

    entries = collect_codex_entries()
    if args.json:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
        return 0

    rendered = render_html(entries)
    if args.check:
        if not OUTPUT_HTML.exists():
            print(f"MISSING: {OUTPUT_HTML}", file=sys.stderr)
            return 1
        current = OUTPUT_HTML.read_text(encoding="utf-8")
        if current != rendered:
            print(f"OUT OF DATE: {OUTPUT_HTML}", file=sys.stderr)
            return 1
        print(f"OK: {OUTPUT_HTML} is up to date ({len(entries)} entries).")
        return 0

    OUTPUT_HTML.write_text(rendered, encoding="utf-8")
    print(f"Generated {OUTPUT_HTML} with {len(entries)} entries.")
    for cat_key, cat_zh, _ in CATEGORY_META:
        cnt = sum(1 for e in entries if e["category"] == cat_key)
        print(f"  {cat_zh} ({cat_key}): {cnt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

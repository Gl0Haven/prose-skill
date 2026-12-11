#!/usr/bin/env python
"""profile.py: the per-writer learning store for the prose skill.

The profile lives outside the skill (default ~/.prose-profile; an existing
~/.claude/prose-profile is used if present; override with PROSE_PROFILE_DIR) so each writer keeps their own rules, glossary, venue cards and
exemplar cards. Files are plain Markdown that the writer can read and edit.

Commands:
    init                                  create the profile, or add files missing from an older profile
    context --genre G [--venue V] [--section S] [--lang zh|en] [--all]
                                          print what applies before drafting
    observe --scope G/V/S --lang L --src SRC --pref TEXT --doc DOC
            [--example TEXT] [--reason TEXT] [--except TEXT] [--rejected TEXT] [--promote]
    observe --same O7 --doc DOC [--src SRC] [--example TEXT] [--reason TEXT] [--rejected TEXT] [--promote]
                                          record one more piece of evidence for an observation
    promote O7 [--pref TEXT] [--supersedes R2] [--force]
                                          turn an observation into a rule
    retire R3 --reason TEXT               stop applying a rule, keep it for history
    diff DRAFT FINAL                      sentence and paragraph changes the writer made
    stats FILE [FILE ...]                 measurable habits of the writer's own text
    list                                  counts and pending promotions

Scope is genre/venue/section; use * for "any context". A query field left empty means
"unknown", which matches only rules whose field is *; pass --all to browse everything.
SRC is one of user-edit, explicit, advisor, reviewer, exemplar.

Storage: rules.md (rules), observations.md (one line per observation, never deleted;
status open / promoted:R# / dropped), evidence.md (append-only events, one per piece of
evidence, with the document it came from). IDs are never reused.
"""
import argparse
import datetime
import difflib
import os
import re
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "profile-template"


def default_root():
    """A tool-neutral default; keep using a profile created by an earlier version."""
    legacy = Path.home() / ".claude" / "prose-profile"
    return legacy if (legacy / "rules.md").is_file() else Path.home() / ".prose-profile"


ROOT = Path(os.environ.get("PROSE_PROFILE_DIR") or default_root())
RULE_RX = re.compile(r"^- \[(R\d+)\] scope=(\S+) lang=(\S+) \| (.+?) \| 依据 (.+?) \| (\d{4}-\d{2}-\d{2})\s*$")
OBS_RX = re.compile(r"^- \[(O\d+)\] scope=(\S+) lang=(\S+) docs=(\d+) n=(\d+) src=(\S+) status=(\S+) \| (.+?) \| "
                    r"理由：(.*?) \| 例外：(.*?) \| (\d{4}-\d{2}-\d{2})\s*$")
OBS_LEGACY_RX = re.compile(r"^- \[(O\d+)\] scope=(\S+) lang=(\S+) n=(\d+) src=(\S+) \| (.+?) \| 例：(.*?) \| (\d{4}-\d{2}-\d{2})\s*$")
EV_RX = re.compile(r"^- \[(E\d+)\] (O\d+) doc=(\S+) src=(\S+) \| 例：(.*?) \| 理由：(.*?) \| 拒绝：(.*?) \| (\d{4}-\d{2}-\d{2})\s*$")
SOURCES = ("user-edit", "explicit", "advisor", "reviewer", "exemplar")
PROMOTE_AT_DOCS = 2
KEEP_BACKUPS = 20
NO_DOC = "?"


def today():
    return datetime.date.today().isoformat()


def need_root():
    if not (ROOT / "rules.md").is_file():
        sys.exit(f"档案不存在：{ROOT}。先运行 `python {Path(__file__).name} init`。")
    for name in ("observations.md", "evidence.md"):
        if not (ROOT / name).is_file():
            shutil.copyfile(TEMPLATE / name, ROOT / name)
    migrate()


def migrate():
    """Convert old-format observation lines once: their example becomes an evidence event
    with an unknown manuscript, so the old repeat count no longer passes for a document count."""
    lines, objs, legacy = load_obs()
    if not legacy:
        return
    # The old version deleted an observation when promoting it and could then hand its ID to a
    # new observation. A legacy observation whose ID a rule still cites is therefore a different
    # preference: give it a fresh ID and mark the rule's citation as unresolvable.
    rules = read_lines("rules.md")
    cited = set()
    for l in rules:
        m = RULE_RX.match(strip_retired(l))
        if m:
            cited.update(re.findall(r"（(O\d+)）", m.group(5)))
    legacy_ids = {oid for oid, *_ in legacy}
    renamed, top = {}, max(all_ids("O"), default=0)
    for o in objs.values():
        if o.oid in legacy_ids and o.oid in cited:
            top += 1
            renamed[o.oid] = f"O{top}"
            o.reason = one_line(f"{o.reason} 迁移时由 {o.oid} 改号：旧规则的依据也写作 {o.oid}，那是另一条已删除的观察")
            o.oid = renamed[o.oid]
    if renamed:
        rules = [re.sub(r"（(O\d+)）", lambda m: f"（{m.group(1)}，旧版证据已丢失）" if m.group(1) in renamed else m.group(0), l)
                 if l.startswith("- [R") else l for l in rules]
        write_lines("rules.md", rules)
    for oid, src, ex, _ in legacy:
        add_event(renamed.get(oid, oid), NO_DOC, src, ex, "（从旧格式迁移）", "")
    events = load_events()
    for i, o in objs.items():
        if o.oid in legacy_ids or o.oid in renamed.values():
            o.docs, o.n = recount(o.oid, events)
            lines[i] = o.line()
    write_lines("observations.md", lines)
    print(f"已把 {len(legacy)} 条旧格式观察迁移到新格式（证据见 evidence.md）。")
    for old, new in renamed.items():
        print(f"  {old} 与旧规则引用的编号冲突，已改为 {new}；规则里的 {old} 已标注\"旧版证据已丢失\"。")


def strip_retired(line):
    return re.sub(r"\s+〔停用.*〕\s*$", "", line)


def read_lines(name):
    path = ROOT / name
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def write_lines(name, lines):
    """Write a profile file, keeping the last KEEP_BACKUPS versions in .backup/."""
    path = ROOT / name
    if path.is_file():
        bdir = ROOT / ".backup"
        bdir.mkdir(exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        shutil.copyfile(path, bdir / f"{path.stem}.{stamp}.md")
        old = sorted(bdir.glob(f"{path.stem}.*.md"))
        for p in old[:-KEEP_BACKUPS]:
            p.unlink()
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def all_ids(prefix):
    """Every number ever used with this prefix in any profile file, retired and promoted entries included."""
    rx = re.compile(rf"(?<![A-Za-z0-9]){prefix}(\d+)(?!\d)")
    nums = []
    for name in ("rules.md", "observations.md", "evidence.md"):
        for line in read_lines(name):
            if line.startswith("- ["):
                nums += [int(n) for n in rx.findall(line)]
    return nums


def next_id(prefix):
    return f"{prefix}{max(all_ids(prefix), default=0) + 1}"


def norm_scope(scope):
    parts = (scope.split("/") + ["*", "*", "*"])[:3]
    return "/".join(p.strip() or "*" for p in parts)


def matches(scope, genre, venue, section, browse=False):
    """A rule field of * applies everywhere. An empty query field means 'unknown':
    it matches only * unless browsing."""
    have = norm_scope(scope).split("/")
    for h, w in zip(have, (genre, venue, section)):
        if h == "*":
            continue
        if not w:
            if browse:
                continue
            return False
        if h.lower() != w.lower():
            return False
    return True


def lang_ok(rule_lang, want, browse=False):
    if rule_lang == "*":
        return True
    if not want:
        return browse
    return rule_lang == want


def specificity(scope):
    return sum(p != "*" for p in norm_scope(scope).split("/"))


def one_line(text):
    return re.sub(r"\s+", " ", (text or "").replace("|", "／")).strip()


def norm_text(text):
    return re.sub(r"[\s，。,.；;：:]+", "", one_line(text)).lower()


# ---------- observations and evidence ----------

class Obs:
    def __init__(self, oid, scope, lang, docs, n, src, status, pref, reason, exc, date):
        self.oid, self.scope, self.lang, self.src, self.status = oid, scope, lang, src, status
        self.docs, self.n = int(docs), int(n)
        self.pref, self.reason, self.exc, self.date = pref, reason, exc, date

    def line(self):
        return (f"- [{self.oid}] scope={self.scope} lang={self.lang} docs={self.docs} n={self.n} src={self.src} "
                f"status={self.status} | {self.pref} | 理由：{self.reason} | 例外：{self.exc} | {self.date}")

    def ready(self):
        return self.status == "open" and (self.docs >= PROMOTE_AT_DOCS or self.src == "explicit")


def load_obs():
    """Return (lines, {index: Obs}, legacy_events). Legacy lines are converted in memory;
    their example becomes an evidence event with an unknown document."""
    lines = read_lines("observations.md")
    objs, legacy = {}, []
    for i, l in enumerate(lines):
        m = OBS_RX.match(l)
        if m:
            objs[i] = Obs(*m.groups())
            continue
        m = OBS_LEGACY_RX.match(l)
        if m:
            oid, scope, lang, n, src, pref, ex, date = m.groups()
            objs[i] = Obs(oid, scope, lang, 1 if src != "explicit" else 0, n, src, "open", pref, "", "", date)
            legacy.append((oid, src, ex, date))
    return lines, objs, legacy


def load_events():
    return [m.groups() for m in (EV_RX.match(l) for l in read_lines("evidence.md")) if m]


def recount(oid, events):
    """Distinct manuscripts and total events. Evidence without a --doc counts as one unknown
    manuscript only while no named manuscript exists, so retries never inflate the count."""
    evs = [e for e in events if e[1] == oid]
    docs = {e[2] for e in evs if e[2] != NO_DOC}
    unknown = any(e[2] == NO_DOC for e in evs)
    return len(docs) + (1 if unknown and not docs else 0), len(evs)


def add_event(oid, doc, src, example, reason, rejected):
    """Append one evidence event; identical replays are ignored. Returns the event id or None."""
    events = load_events()
    key = (oid, doc, src, one_line(example), one_line(reason), one_line(rejected))
    for e in events:
        if (e[1], e[2], e[3], e[4], e[5], e[6]) == key:
            return None
    eid = next_id("E")
    lines = read_lines("evidence.md")
    lines.append(f"- [{eid}] {oid} doc={doc} src={src} | 例：{key[3]} | 理由：{key[4]} | 拒绝：{key[5]} | {today()}")
    write_lines("evidence.md", lines)
    return eid


def save_obs(lines, objs, _legacy=None):
    for i, o in objs.items():
        lines[i] = o.line()
    write_lines("observations.md", lines)


def doc_id(a):
    doc = one_line(a.doc).replace(" ", "_") if a.doc else NO_DOC
    if doc == NO_DOC:
        print("提示：未给 --doc，这条证据不计入跨文稿数（docs）。")
    return doc


def cmd_init(_):
    if (ROOT / "rules.md").is_file():
        added = []
        for p in TEMPLATE.rglob("*"):
            dst = ROOT / p.relative_to(TEMPLATE)
            if p.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dst)
                added.append(str(p.relative_to(TEMPLATE)))
        print(f"档案已存在：{ROOT}" + (f"；补上了缺少的文件：{', '.join(added)}" if added else "（未改动）"))
        return
    shutil.copytree(TEMPLATE, ROOT, dirs_exist_ok=True)
    print(f"已创建档案：{ROOT}")


def cmd_context(a):
    need_root()
    browse = a.all
    active = []
    for line in read_lines("rules.md"):
        if line.startswith("## 已停用"):
            break
        m = RULE_RX.match(line)
        if m and matches(m.group(2), a.genre, a.venue, a.section, browse) and lang_ok(m.group(3), a.lang, browse):
            active.append((specificity(m.group(2)), m.group(6), int(m.group(1)[1:]), line))
    print(f"# 写作档案：{ROOT}\n")
    unknown = [k for k, v in (("genre", a.genre), ("venue", a.venue), ("section", a.section), ("lang", a.lang)) if not v]
    if unknown and not browse:
        print(f"（未给 {', '.join(unknown)}：这些字段只取通用规则 `*`；要浏览全部加 --all）\n")
    print("## 适用规则（越具体越优先；同等具体时日期新的优先，同一天编号大的优先）")
    for *_, line in sorted(active, key=lambda x: (x[0], x[1], x[2]), reverse=True):
        print(line)
    if not active:
        print("（无）")
    _, objs, _ = load_obs()
    pending = [o for o in objs.values()
               if o.ready() and matches(o.scope, a.genre, a.venue, a.section, browse) and lang_ok(o.lang, a.lang, browse)]
    if pending:
        print("\n## 待确认（在两篇以上文稿出现，或作者明确要求过；问作者是否升为规则）")
        print("\n".join(o.line() for o in pending))
    if a.venue:
        card = ROOT / "venues" / f"{a.venue}.md"
        print(f"\n## 期刊卡片：{card if card.is_file() else '（尚无，可按 learning.md 第 4 节建立）'}")
    cards = []
    if a.genre:
        d = ROOT / "exemplars" / a.genre
        cards = sorted(d.glob("*.md")) if d.is_dir() else []
        if a.venue:
            cards = [p for p in cards if a.venue.lower() in p.read_text(encoding="utf-8").lower()] or cards
    print("\n## 范文结构卡片")
    print("\n".join(f"- {p}" for p in cards[:5]) or "（无）")
    sdir = ROOT / "samples"
    samples = sorted(p for p in sdir.glob(f"{a.genre}_*") if p.is_file()) if (sdir.is_dir() and a.genre) else []
    print("\n## 作者样稿（起草时取 2–3 段作风格样本）")
    print("\n".join(f"- {p}" for p in samples[:5]) or "（无）")
    print(f"\n## 术语表：{ROOT / 'glossary.md'}")


def cmd_observe(a):
    need_root()
    lines, objs, legacy = load_obs()
    if a.same:
        hit = next((o for o in objs.values() if o.oid == a.same), None)
        if not hit:
            sys.exit(f"找不到 {a.same}")
        src = a.src or hit.src
        if src not in SOURCES:
            sys.exit(f"--src 只能是 {', '.join(SOURCES)}")
        eid = add_event(hit.oid, doc_id(a), src, a.example, a.reason, a.rejected)
        events = load_events()
        explicit = any(e[1] == hit.oid and e[3] == "explicit" for e in events)
        if eid is None:
            print(f"同一条证据已记录过，未重复计数（{hit.oid}）。")
        else:
            hit.docs, hit.n = recount(hit.oid, events)
            hit.date = today()
            if explicit and hit.src != "explicit":
                hit.src = "explicit"   # the author has now asked for it; earlier sources stay in evidence.md
            save_obs(lines, objs, legacy)
            print(hit.line())
        if a.promote:
            if not explicit:
                print("--promote 只用于作者明确要求（--src explicit）的偏好；推断出的偏好先留在观察里。")
            elif hit.status == "open":
                promote(hit.oid, None, None, False)
            else:
                print(f"{hit.oid} 的状态是 {hit.status}，无需再升级。")
        elif hit.ready():
            why = "作者明确要求过" if hit.src == "explicit" else f"已在 {hit.docs} 篇文稿中出现"
            print(f"→ {why}，可升为规则（promote {hit.oid}）")
        return
    if not (a.scope and a.pref and a.src):
        sys.exit("新观察需要 --scope、--src 和 --pref（另外请给 --doc 标明来自哪篇文稿）")
    if a.src not in SOURCES:
        sys.exit(f"--src 只能是 {', '.join(SOURCES)}")
    scope, lang = norm_scope(a.scope), a.lang or "*"
    for o in objs.values():
        if o.scope == scope and o.lang == lang and norm_text(o.pref) == norm_text(a.pref) and o.status != "dropped":
            sys.exit(f"已有意思相同的观察 {o.oid}（status={o.status}）：用 observe --same {o.oid} 追加证据。")
    oid = next_id("O")
    add_event(oid, doc_id(a), a.src, a.example, a.reason, a.rejected)
    docs, n = recount(oid, load_events())
    o = Obs(oid, scope, lang, docs, n, a.src, "open", one_line(a.pref), one_line(a.reason),
            one_line(getattr(a, "except")), today())
    lines.append("")
    objs[len(lines) - 1] = o
    save_obs(lines, objs, legacy)
    print(o.line())
    if a.promote:
        if a.src != "explicit":
            print("--promote 只用于作者明确要求（--src explicit）的偏好；推断出的偏好先留在观察里。")
            return
        promote(oid, None, None, False)
    elif a.src == "explicit":
        print(f"→ 作者明确要求，可直接记为规则（promote {oid}，或下次用 --promote）")


def promote(oid, pref_override, supersedes, force):
    lines, objs, legacy = load_obs()
    o = next((x for x in objs.values() if x.oid == oid), None)
    if not o:
        sys.exit(f"找不到 {oid}")
    if o.status != "open":
        sys.exit(f"{oid} 的状态是 {o.status}，不能再升级。")
    pref = one_line(pref_override) if pref_override else o.pref
    if o.exc and "例外" not in pref:
        pref = f"{pref}（例外：{o.exc}）"
    rules = read_lines("rules.md")
    # Validate everything before writing anything, so a failed call leaves no half-applied state.
    if supersedes and active_rule_index(rules, supersedes) is None:
        sys.exit(f"找不到生效中的 {supersedes}，未做任何改动。")
    for line in rules:
        m = RULE_RX.match(strip_retired(line))
        if m and m.group(2) == o.scope and m.group(3) == o.lang and norm_text(m.group(4).split("（例外")[0]) == norm_text(pref.split("（例外")[0]):
            if not force:
                retired = "〔停用" in line
                sys.exit(f"已有同范围同内容的规则 {m.group(1)}{'（已停用）' if retired else ''}；确需重复记录加 --force。")
    rid = next_id("R")
    basis = f"{o.src}×{o.docs}篇/{o.n}次（{oid}）"
    rule = f"- [{rid}] scope={o.scope} lang={o.lang} | {pref} | 依据 {basis} | {today()}"
    cut = next((j for j, l in enumerate(rules) if l.startswith("## 已停用")), len(rules))
    while cut > 0 and not rules[cut - 1].strip():
        cut -= 1
    rules.insert(cut, rule)
    if supersedes:
        rules = retired_rules(rules, supersedes, f"被 {rid} 取代")
    write_lines("rules.md", rules)
    o.status = f"promoted:{rid}"
    save_obs(lines, objs, legacy)
    print(rule)
    if supersedes:
        print(f"已停用 {supersedes}（被 {rid} 取代）")


def cmd_promote(a):
    need_root()
    promote(a.oid, a.pref, a.supersedes, a.force)


def active_rule_index(rules, rid):
    for i, line in enumerate(rules):
        if line.startswith("## 已停用"):
            return None
        m = RULE_RX.match(line)
        if m and m.group(1) == rid:
            return i
    return None


def retired_rules(rules, rid, reason):
    """Return a new rules list with rid moved to the retired section; the caller writes it."""
    i = active_rule_index(rules, rid)
    if i is None:
        sys.exit(f"找不到生效中的 {rid}，未做任何改动。")
    rules = list(rules)
    line = rules.pop(i)
    if not any(l.startswith("## 已停用") for l in rules):
        rules += ["", "## 已停用"]
    rules.append(f"{line}  〔停用 {today()}：{one_line(reason)}〕")
    return rules


def retire(rid, reason):
    write_lines("rules.md", retired_rules(read_lines("rules.md"), rid, reason))
    print(f"已停用 {rid}")


def cmd_retire(a):
    need_root()
    retire(a.rid, a.reason)


# ---------- diff and stats ----------

ABBREV = r"\b(?:Figs?|Eqs?|Secs?|Tabs?|Refs?|Apps?|Ch|No|vs|cf|al|resp|approx|Prof|Dr|Mr|Ms|e\.g|i\.e)\."
PROTECT = "․"  # one dot leader stands in for a protected period


def protect(text):
    text = re.sub(ABBREV, lambda m: m.group(0).replace(".", PROTECT), text)
    return re.sub(r"(?<=\d)\.(?=\d)", PROTECT, text)


def split_sentences(text):
    text = re.sub(r"\s+", " ", protect(text))
    parts = re.split(r"(?<=[。！？；])\s*|(?<=[.!?;])\s+(?=[A-Z0-9\"'(\[\\$])", text)
    return [s.strip().replace(PROTECT, ".") for s in parts if len(s.strip()) > 1]


def read_doc(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    if str(path).lower().endswith(".tex"):
        text = re.sub(r"(?<!\\)%.*", "", text)
    return text


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def tokens(text):
    """Sentences with a paragraph marker between paragraphs."""
    out = []
    for k, p in enumerate(paragraphs(text)):
        if k:
            out.append("¶")
        out.extend(split_sentences(p))
    return out


def cmd_diff(a):
    old, new = tokens(read_doc(a.draft)), tokens(read_doc(a.final))
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
    deleted = {s for t, i1, i2, _, _ in ops for s in old[i1:i2] if s != "¶"}
    inserted = {s for t, _, _, j1, j2 in ops for s in new[j1:j2] if s != "¶"}
    moved = deleted & inserted
    k = 0
    for tag, i1, i2, j1, j2 in ops:
        a_s = [s for s in old[i1:i2] if s != "¶"]
        b_s = [s for s in new[j1:j2] if s != "¶"]
        a_p, b_p = old[i1:i2].count("¶"), new[j1:j2].count("¶")
        k += 1
        if not a_s and not b_s:
            kind = "段落合并" if a_p > b_p else "段落拆分"
            print(f"\n[{k}] {kind}（{abs(a_p - b_p)} 处段界）")
            ctx = old[i1 - 1] if i1 > 0 else ""
            if ctx:
                print(f"  位置：…{ctx[-60:]}")
            continue
        label = {"replace": "改写", "delete": "删除", "insert": "新增"}[tag]
        if a_s and set(a_s) <= moved or b_s and set(b_s) <= moved:
            label = "移动"
        if a_p != b_p:
            label += "，并" + ("合并段落" if a_p > b_p else "拆分段落")
        print(f"\n[{k}] {label}")
        for s in a_s:
            print(f"  - {s}")
        for s in b_s:
            print(f"  + {s}")
    kept = sum(1 for t, i1, i2, _, _ in sm.get_opcodes() if t == "equal" for s in old[i1:i2] if s != "¶")
    total = sum(1 for s in old if s != "¶")
    print(f"\n共 {k} 处改动；原稿 {total} 句中原样保留 {kept} 句，{len(paragraphs(read_doc(a.draft)))} 段 → {len(paragraphs(read_doc(a.final)))} 段。")
    print("逐处归纳作者为什么这样改（消除了什么误读、帮读者完成了哪一步），只记录在别处也会成立的那几条；"
          "本稿的事实修正和阶段约束不进档案。")


def zh_ratio(text):
    return len(re.findall(r"[一-鿿]", text)) >= len(re.findall(r"[A-Za-z]", text)) / 3


def cmd_stats(a):
    text = "\n\n".join(read_doc(f) for f in a.files)
    zh = zh_ratio(text)
    sents = split_sentences(text)
    lens = [len(re.findall(r"[一-鿿]", s)) if zh else len(s.split()) for s in sents]
    paras = paragraphs(text)
    unit = "字" if zh else "词"
    total = sum(lens) or 1
    print(f"样本：{len(a.files)} 个文件，{len(sents)} 句，{len(paras)} 段，约 {total} {unit}")
    if len(lens) >= 4:
        q = statistics.quantiles(lens, n=4)
        print(f"句长（{unit}）：中位 {statistics.median(lens):.0f}，四分位 {q[0]:.0f}–{q[2]:.0f}，最长 {max(lens)}")
    plen = [len(split_sentences(p)) for p in paras]
    if plen:
        print(f"段长（句）：中位 {statistics.median(plen):.0f}，最长 {max(plen)}")
    per_k = 1000 / total
    if zh:
        for label, rx in [("『的』", "的"), ("『进行』", "进行"), ("『被』", "被"), ("限定语（可能/或许/在一定程度上）", "可能|或许|也许|在一定程度上"),
                          ("第一人称（我们/本文/笔者）", "我们|本文|笔者"), ("破折号", "——")]:
            print(f"{label}：每千字 {len(re.findall(rx, text)) * per_k:.1f}")
    else:
        low = text.lower()
        for label, rx in [("we/our", r"\b(we|our|us)\b"), ("passive (be + -ed)", r"\b(is|are|was|were|be|been|being)\s+\w+ed\b"),
                          ("hedges", r"\b(may|might|could|suggests?|likely|possibly|appears?)\b"),
                          ("boosters", r"\b(clearly|significantly|demonstrates?|substantially|strongly)\b"),
                          ("em dash", "—"), ("semicolon", ";")]:
            print(f"{label}: {len(re.findall(rx, low)) * per_k:.1f} per 1000 words")
    print("这些数字描述作者本人的习惯，用来校准改写（别把作者的写法改成另一个人的），不是好坏标准。")


def cmd_list(_):
    need_root()
    rules = read_lines("rules.md")
    cut = next((j for j, l in enumerate(rules) if l.startswith("## 已停用")), len(rules))
    active = [l for l in rules[:cut] if RULE_RX.match(l)]
    retired = [l for l in rules[cut:] if l.startswith("- [R")]
    _, objs, legacy = load_obs()
    obs = list(objs.values())
    open_ = [o for o in obs if o.status == "open"]
    print(f"档案：{ROOT}")
    print(f"规则 {len(active)} 条生效、{len(retired)} 条停用；观察 {len(obs)} 条，其中待定 {len(open_)} 条、"
          f"可升级 {sum(o.ready() for o in obs)} 条；证据 {len(load_events())} 条")
    if legacy:
        print(f"有 {len(legacy)} 条旧格式观察，下次写入时自动迁移（旧的次数不代表跨文稿数，迁移后 docs 记为 1）。")
    for sub in ("venues", "exemplars", "samples"):
        d = ROOT / sub
        n = sum(1 for f in d.rglob("*.md") if not f.name.startswith("_") and f.name != "README.md") if d.is_dir() else 0
        print(f"{sub}: {n} 个")
    if len(active) > 40:
        print("规则超过 40 条：按 learning.md 第 6 节合并重复、停用过时的。")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    c = sub.add_parser("context")
    c.add_argument("--genre", default="")
    c.add_argument("--venue", default="")
    c.add_argument("--section", default="")
    c.add_argument("--lang", default="")
    c.add_argument("--all", action="store_true", help="treat unknown fields as any and list everything")
    o = sub.add_parser("observe")
    o.add_argument("--same")
    o.add_argument("--scope")
    o.add_argument("--lang", default="*")
    o.add_argument("--src")
    o.add_argument("--pref")
    o.add_argument("--doc", help="which manuscript this evidence comes from (short id)")
    o.add_argument("--example", default="")
    o.add_argument("--reason", default="", help="why the writer made the change: the misreading it removes")
    o.add_argument("--except", default="", help="where the preference should not apply")
    o.add_argument("--rejected", default="", help="a candidate edit the writer refused")
    o.add_argument("--promote", action="store_true", help="record an explicit preference as a rule at once")
    p = sub.add_parser("promote")
    p.add_argument("oid")
    p.add_argument("--pref")
    p.add_argument("--supersedes", help="retire this older rule in favour of the new one")
    p.add_argument("--force", action="store_true")
    r = sub.add_parser("retire")
    r.add_argument("rid")
    r.add_argument("--reason", required=True)
    d = sub.add_parser("diff")
    d.add_argument("draft")
    d.add_argument("final")
    s = sub.add_parser("stats")
    s.add_argument("files", nargs="+")
    sub.add_parser("list")
    a = ap.parse_args()
    {"init": cmd_init, "context": cmd_context, "observe": cmd_observe, "promote": cmd_promote,
     "retire": cmd_retire, "diff": cmd_diff, "stats": cmd_stats, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    main()

"""사이트 만들기: briefs/*.html(시황)과 지금 뉴스를 모아 _site/에 정적 파일로 쓴다.

    python3 scripts/build.py                     # 뉴스까지 새로 받기
    python3 scripts/build.py --prev <사이트 주소>  # 뉴스를 못 받은 부분은 지금 사이트의 것을 그대로
"""
import argparse
import html
import json
import os
import re
import shutil
import sys

import news

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.html$")
# 공개 사이트라 개인 내용으로 보이는 말이 있는 시황은 싣지 않는다
PRIVATE = re.compile(r"내 종목|내 계좌|내 보유|관심\s?종목|평단|매입가|순자산|[\w.+-]+@[\w-]+\.\w+")


def js_array(js, name):
    """`const name=[ ... ];`의 배열 원문 (문자열 안의 괄호는 건너뜀)"""
    m = re.search(r"const\s+%s\s*=\s*\[" % re.escape(name), js)
    if not m:
        return ""
    start = i = m.end() - 1
    depth, quote, esc = 0, None, False
    for i in range(start, len(js)):
        c = js[i]
        if quote:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if not depth:
                return js[start:i + 1]
    return ""


def text(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or ""))).strip()


def parse(day, doc):
    def first(pat):
        m = re.search(pat, doc, re.S | re.I)
        return text(m.group(1)) if m else ""

    js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", doc, re.S | re.I))
    cards = []
    for block in re.findall(r'\{((?:[^{}"]|"(?:[^"\\]|\\.)*")*)\}', js_array(js, "cards")):
        c = {k: json.loads('"' + v + '"') for k, v in re.findall(r'(\w+)\s*:\s*"((?:[^"\\]|\\.)*)"', block)}
        if c.get("h"):
            cards.append({k: c.get(k, "") for k in ("tag", "stat", "dir", "h", "p", "so")})
    try:
        watch = [x[:2] for x in json.loads(js_array(js, "watch") or "[]")]
    except ValueError:
        watch = []
    return {"date": day, "headline": first(r"<h1[^>]*>(.*?)</h1>"),
            "lede": first(r'<p[^>]*class="lede"[^>]*>(.*?)</p>'), "cards": cards, "watch": watch}


def write(rel, obj):
    with open(os.path.join(OUT, rel), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def build_briefs():
    rows = []
    for name in sorted(os.listdir(os.path.join(ROOT, "briefs")), reverse=True):
        if not NAME_RE.match(name):
            continue
        with open(os.path.join(ROOT, "briefs", name), encoding="utf-8") as f:
            doc = f.read()
        bad = PRIVATE.search(doc)
        if bad:
            print("::warning::%s 시황은 개인 내용일 수 있어 뺐어요 (%s)" % (name, bad.group(0)))
            continue
        try:
            row = parse(name[:10], doc)
        except ValueError:
            row = {"headline": ""}
        if not row["headline"]:
            print("::warning::%s 시황을 읽지 못해 뺐어요" % name)
            continue
        rows.append(row)
        with open(os.path.join(OUT, "briefs", name), "w", encoding="utf-8") as f:
            f.write(doc.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1))
    if not rows:
        sys.exit("실을 시황이 하나도 없어요")
    write("data/brief.json", {"latest": rows[0], "days": [{"date": r["date"], "headline": r["headline"]} for r in rows]})
    return rows


def build_news(prev_url):
    now = news.collect()
    prev = {}
    if prev_url:
        try:
            prev = json.loads(news.curl(prev_url.rstrip("/") + "/data/news.json"))
        except Exception as e:  # noqa: BLE001  첫 배포에는 없다
            print("지난 뉴스 없음: %s" % e)
    if not now["front"] and prev.get("front"):
        now["front"], now["built_at"] = prev["front"], prev["built_at"]
    old = {s["key"]: s for s in prev.get("sections") or []}
    now["sections"] = [s if s["items"] else old.get(s["key"], s) for s in now["sections"]]
    have = {x["cat"] for x in now["market"]}
    now["market"] += [x for x in prev.get("market") or [] if x["cat"] not in have]
    now["trends"] = now["trends"] or prev.get("trends") or []
    if not now["front"]:
        sys.exit("뉴스를 받지 못했어요: " + "; ".join(now["errors"]))
    for e in now.pop("errors"):
        print("::warning::" + e)
    write("data/news.json", now)
    return now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prev", default="")
    a = ap.parse_args()
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "web"), OUT)
    os.makedirs(os.path.join(OUT, "data"))
    os.makedirs(os.path.join(OUT, "briefs"))
    b = build_briefs()
    n = build_news(a.prev)
    print("시황 %d일 (최근 %s, 소식 %d) · 1면 %d · 증시 %d · 화제 %d" % (
        len(b), b[0]["date"], len(b[0]["cards"]), len(n["front"]), len(n["market"]), len(n["trends"])))


if __name__ == "__main__":
    main()

"""뉴스 모으기: Google 뉴스 한국판 RSS와 Google 트렌드. 키도 개인 설정도 쓰지 않는다.

데일리 갤러리 맥 앱의 뉴스 스탠드(scripts/newsstand.py)와 투자 탭 뉴스 검색어를 옮겨 온 것.
관심종목 뉴스는 일부러 뺐다. 이 저장소와 사이트는 누구나 볼 수 있기 때문이다.
"""
import html
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
GN = "https://news.google.com/rss"
GN_TAIL = "hl=ko&gl=KR&ceid=KR:ko"
SECTIONS = [  # [키, 면 이름, Google 뉴스 토픽(없으면 검색만), 검색어(토픽이 없거나 막힐 때)]
    ["ai", "AI", None, "AI OR 인공지능 OR 생성형 OR 챗GPT OR 오픈AI OR LLM OR 에이전트"],
    ["biz", "경제", "BUSINESS", "경제 OR 산업 OR 기업 OR 금리 OR 부동산"],
    ["mkt", "증시·투자", None, "증시 OR 코스피 OR 나스닥 OR 주가 OR 투자 OR 환율 OR 비트코인"],
    ["tech", "테크", "TECHNOLOGY", "반도체 OR 스마트폰 OR 빅테크 OR 스타트업 OR IT"],
    ["gbiz", "세계 경제", None, "연준 OR 월가 OR 미국 경제 OR 중국 경제 OR 글로벌 기업 OR 관세"],
    ["sns", "SNS 화제", None, "누리꾼 OR SNS OR 온라인 커뮤니티 OR 화제 OR 밈 OR 스레드 OR 틱톡 OR 인스타그램 OR 숏폼"]]
# 정치 기사는 싣지 않음: 제목(또는 화제 검색어)에 이런 말이 있으면 뺀다
POLITICS = re.compile(r"국회|대통령|대통령실|청와대|여당|야당|여야|민주당|국민의힘|국힘|조국혁신당|개혁신당|진보당|정의당|의원|정당|당대표|원내대표|"
                      r"최고위|선거|총선|대선|지선|경선|공천|탄핵|특검|국정|청문회|정치|정권|내각|총리|장관|차관|비서실장|대변인|대표회담|"
                      r"윤석열|이재명|한동훈|김건희|조국|이준석|우원식|오세훈|홍준표|김동연|진중권|천대엽|국정감사|국감|계엄|헌재|헌법재판소|"
                      r"대법원장|법관|사법부|검찰|북한|김정은|외교부|통일부|국방|안보|군사|모병제|징병|정상회담|상원|하원|의회|시위")


def political(*texts):
    return any(POLITICS.search(t or "") for t in texts)
TRENDS = "https://trends.google.com/trending/rss?geo=KR"



MARKET_QUERIES = [["kr", "코스피 OR 코스닥 증시"], ["us", "뉴욕증시 OR 나스닥 OR 월가"], ["fx", "국채 금리 OR 환율 OR 유가 OR 금값"],
                ["cr", "비트코인 OR 이더리움 OR 가상자산"]]


def curl(url, timeout=15):
    r = subprocess.run(["curl", "-sSL", "--compressed", "--max-time", str(timeout), "-A", UA,
                        "-H", "Accept-Language: ko-KR,ko;q=0.9", "-w", "\n%{http_code}", url], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("curl 실패(%s): %s" % (r.returncode, r.stderr.decode("utf-8", "ignore").strip()[:140]))
    body, _, code = r.stdout.decode("utf-8", "ignore").rpartition("\n")
    if not code.startswith("2"):
        raise RuntimeError("HTTP %s" % code)
    return body


TR_URL = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=ko&dt=t&q="
_HANGUL = re.compile(r"[가-힣]")
_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)


def foreign(text):
    """한글이 하나도 없고 글자가 3개 이상이면 외국어로 봄 (예: 'premier league', 베트남어·태국어 화제)"""
    text = text or ""
    return not _HANGUL.search(text) and len(_LETTER.findall(text)) >= 3


class Translator:
    """외국어 제목을 한국어로. 실패하면 원문 그대로 둔다."""

    def __init__(self, errors):
        self.errors, self.failed, self.cache = errors, 0, {}

    def item(self, x, key="title"):
        text = (x.get(key) or "").strip()
        if not foreign(text) or self.failed >= 3:
            return
        if text not in self.cache:
            try:
                data = json.loads(curl(TR_URL + quote(text[:400]), timeout=8))
                self.cache[text] = "".join(s[0] for s in (data[0] or []) if s and s[0]).strip() or text
            except Exception as e:  # noqa: BLE001
                self.failed += 1
                if self.failed == 3:
                    self.errors.append("번역: %s" % str(e)[:80])
                return
        x[key] = self.cache[text]


def _t(s):
    try:
        return parsedate_to_datetime(s or "").astimezone(KST).isoformat(timespec="minutes")
    except (TypeError, ValueError, IndexError):
        return None


def _key(title):
    return re.sub(r"\W+", "", title or "")[:36]


def _related(desc):
    """Google 뉴스 항목 설명의 <ol><li><a>제목</a> <font>매체</font></li>… → 같은 사건의 다른 기사들"""
    out = []
    for m in re.finditer(r'<a href="([^"]+)"[^>]*>(.*?)</a>(?:&nbsp;|\s)*<font[^>]*>(.*?)</font>', desc or "", re.S):
        out.append({"url": html.unescape(m.group(1)), "title": html.unescape(re.sub("<[^>]+>", "", m.group(2))).strip(),
                    "source": html.unescape(re.sub("<[^>]+>", "", m.group(3))).strip()})
    return out


def google_news(path, limit, all_topics=False):
    root = ET.fromstring(curl(GN + path + ("&" if "?" in path else "?") + GN_TAIL))
    out = []
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None and src_el.text else ""
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)]
        if not title:
            continue
        if political(title) and not all_topics:
            continue
        rel = [r for r in _related(it.findtext("description")) if _key(r["title"]) != _key(title) and not political(r["title"])][:4]
        out.append({"title": title, "source": source, "url": (it.findtext("link") or "").strip(), "t": _t(it.findtext("pubDate")), "related": rel})
        if len(out) >= limit:
            break
    return out


def google_trends(limit=20):
    root = ET.fromstring(curl(TRENDS))
    out = []
    for it in root.iter("item"):
        g = lambda el, n: (el.findtext("{*}" + n) or "").strip()  # noqa: E731
        news = []
        for n in it.findall("{*}news_item"):
            news.append({"title": html.unescape(g(n, "news_item_title")), "url": g(n, "news_item_url"),
                         "source": html.unescape(g(n, "news_item_source")), "picture": g(n, "news_item_picture")})
        term = html.unescape((it.findtext("title") or "").strip())
        npol = sum(1 for n in news if political(n["title"]))
        if political(term) or (news and npol * 2 >= len(news)):  # 정치 화제는 뺌 (관련 기사 절반 이상이 정치)
            continue
        news = [n for n in news if not political(n["title"])]
        out.append({"term": term, "traffic": g(it, "approx_traffic"),
                    "t": _t(it.findtext("pubDate")), "picture": g(it, "picture"), "picture_source": g(it, "picture_source"),
                    "news": [n for n in news if n["title"] and n["url"]]})
        if len(out) >= limit:
            break
    return out


def collect():
    """지금 뉴스 한 벌. 한 분류가 막혀도 나머지는 싣는다."""
    errors, sections, trends, pool = [], [], [], {}
    for i, (key, name, topic, q) in enumerate(SECTIONS):
        if i:
            time.sleep(0.8)  # 한꺼번에 부르면 429를 받기 쉬움
        try:
            got = None
            if topic:
                try:
                    got = google_news("/headlines/section/topic/" + topic, 20)
                except Exception:  # noqa: BLE001  토픽 피드가 막히면 검색 피드로
                    time.sleep(0.8)
            if got is None:
                got = google_news("/search?q=" + quote(q + " when:1d"), 20)
            pool[key] = got
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (name, str(e)[:100]))
            pool[key] = []
    # 1면: SNS 화제를 뺀 면들 기사 가운데 여러 매체가 다룬(같은 소식 기사가 많은) 것부터, 같으면 최신
    cand, seen = [], set()
    for key, name, _t, _q in SECTIONS:
        if key == "sns":
            continue
        for rank, x in enumerate(pool.get(key) or []):
            k = _key(x["title"])
            if k not in seen:
                seen.add(k)
                cand.append((len(x.get("related") or []), -rank, x.get("t") or "", dict(x, sec=name)))
    cand.sort(key=lambda c: (c[0], c[1], c[2]), reverse=True)
    front = [c[3] for c in cand[:17]]
    ai = [dict(x, sec="AI") for x in (pool.get("ai") or [])[:1]]
    if ai and _key(ai[0]["title"]) not in set(_key(x["title"]) for x in front[:5]):  # AI 머리기사는 1면 위쪽에
        front = [x for x in front if _key(x["title"]) != _key(ai[0]["title"])]
        front.insert(1, ai[0])
        front = front[:17]
    seen = set(_key(x["title"]) for x in front)
    for key, name, _t, _q in SECTIONS:
        items = [x for x in (pool.get(key) or []) if _key(x["title"]) not in seen][:9]
        seen.update(_key(x["title"]) for x in items)
        sections.append({"key": key, "name": name, "items": items})
    market = []
    for cat, q in MARKET_QUERIES:
        time.sleep(0.8)
        try:
            market += [dict(x, cat=cat, related=[]) for x in google_news("/search?q=" + quote(q + " when:1d"), 15, all_topics=True)]
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (cat, str(e)[:100]))
    try:
        trends = google_trends(20)
    except Exception as e:  # noqa: BLE001
        errors.append("오늘의 화제: %s" % str(e)[:100])
    # 외국어 제목·화제는 한국어로 옮김 (원문은 *_orig). 화제의 관련 기사는 한국어 기사를 앞으로
    tr = Translator(errors)
    for x in front + [i for s in sections for i in s["items"]] + market:
        tr.item(x)
        for r in x.get("related") or []:
            tr.item(r)
    for t in trends:
        t["news"].sort(key=lambda n: 0 if _HANGUL.search(n["title"]) else 1)
        tr.item(t, "term")
        for n in t["news"][:3]:
            tr.item(n)
    return {"built_at": datetime.now(KST).isoformat(timespec="seconds"), "front": front, "sections": sections,
            "market": market, "trends": trends, "errors": errors}

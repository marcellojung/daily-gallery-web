/* 데일리 갤러리 웹: 시황과 뉴스만. 주소의 # 뒤가 화면 이름이라 뒤로 가기가 그대로 된다 */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var view = $("view"), data = {}, saved = {}, route = "", scroll = {}, loadedAt = 0;

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function out(u) { return ' href="' + (/^https?:\/\//i.test(u || "") ? esc(u) : "#") + '" target="_blank" rel="noopener noreferrer"'; }
  function dayName(s) { return new Date(s + "T00:00:00").toLocaleDateString("ko-KR", { month: "long", day: "numeric", weekday: "short" }); }
  function ago(iso) {
    var d = new Date(iso), m = Math.round((Date.now() - d) / 60000);
    if (!iso || isNaN(m)) return ""; if (m < 1) return "방금"; if (m < 60) return m + "분 전"; if (m < 1440) return Math.floor(m / 60) + "시간 전";
    return d.toLocaleDateString("ko-KR", { month: "long", day: "numeric" });
  }

  function load(name) {
    return fetch("data/" + name + ".json", { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      saved[name] = r.headers.get("X-Saved-Copy") === "1";
      return r.json();
    }).then(function (j) { data[name] = j; });
  }
  function need(name, draw) {
    var here = route;
    if (data[name]) { draw(); status(name); return; }
    view.innerHTML = '<p class="empty">불러오는 중…</p>';
    load(name).then(function () { if (route === here) { draw(); status(name); } })
      .catch(function () { if (route === here) view.innerHTML = '<p class="empty">불러오지 못했어요. 인터넷 연결을 확인하고 위쪽 새로고침을 눌러 주세요.</p>'; });
  }
  function status(name) {
    $("stamp").textContent = name === "news" ? ago(data.news.built_at) + " 수집" : "";
    var late = name === "brief" && !/^brief/.test(route) && (Date.now() - new Date(data.brief.latest.date + "T00:00:00")) > 36 * 3600e3;
    var msg = saved[name] ? "인터넷에 연결되지 않아 마지막으로 받은 내용을 보여 주고 있어요." : late ? "오늘 시황이 아직 올라오지 않아 " + dayName(data.brief.latest.date) + " 것을 보여 주고 있어요." : "";
    $("notice").textContent = msg; $("notice").hidden = !msg;
  }

  function today() {
    var b = data.brief.latest, lines = b.headline.split(" · ").filter(Boolean);
    var h = '<div class="lead"><span class="meta">' + esc(dayName(b.date)) + " 시황</span><b>" + esc(lines[0]) + "</b>" +
      (lines.length > 1 ? "<ul>" + lines.slice(1).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") + "</div>";
    h += '<a class="more" href="#brief/' + esc(b.date) + '">인포그래픽 보기</a>';
    if (b.cards.length) h += '<h2>핵심 소식</h2><div class="box">' + b.cards.map(function (c) {
      return '<details><summary><span class="meta">' + esc(c.tag) + "</span><b>" + esc(c.h) + '</b><span class="stat num ' + (c.dir === "up" ? "up" : c.dir === "down" ? "dn" : "") + '">' + esc(c.stat) + "</span></summary><p>" + esc(c.p) + "</p>" + (c.so ? '<p class="so">' + esc(c.so) + "</p>" : "") + "</details>";
    }).join("") + "</div>";
    if (b.lede) h += '<h2>한눈에 정리</h2><p class="lede">' + esc(b.lede) + "</p>";
    if (b.watch.length) h += '<h2>오늘·이번 주 볼 것</h2><dl class="agenda box">' + b.watch.map(function (w) {
      return "<div><dt>" + esc(w[0]) + "</dt><dd>" + esc(w[1]) + "</dd></div>";
    }).join("") + "</dl>";
    var old = data.brief.days.slice(1);
    if (old.length) h += '<h2>지난 시황</h2><div class="box">' + old.map(function (d) {
      return '<a class="art" href="#brief/' + esc(d.date) + '"><span class="meta">' + esc(dayName(d.date)) + "</span><b>" + esc(d.headline.split(" · ")[0]) + "</b></a>";
    }).join("") + "</div>";
    view.innerHTML = h;
  }

  function brief(day) {
    if (!data.brief.days.some(function (d) { return d.date === day; })) day = data.brief.latest.date;
    $("title").textContent = dayName(day) + " 시황";
    view.innerHTML = '<iframe class="frame" title="' + esc(dayName(day)) + ' 시황 인포그래픽" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" src="briefs/' + esc(day) + '.html"></iframe>';
  }

  function article(a, first) {
    var rel = a.related || [];
    return '<a class="art' + (first ? " first" : "") + '"' + out(a.url) + "><b>" + esc(a.title) + '</b><span class="meta">' + esc([a.source, ago(a.t)].filter(Boolean).join(" · ")) + "</span></a>" +
      (rel.length ? '<details class="rel"><summary>관련 기사 ' + rel.length + "개</summary>" + rel.map(function (r) { return "<a" + out(r.url) + ">" + esc(r.title) + ' <span class="meta">' + esc(r.source) + "</span></a>"; }).join("") + "</details>" : "");
  }
  function list(items, lead) { return items.length ? '<div class="box">' + items.map(function (a, i) { return article(a, lead && !i); }).join("") + "</div>" : '<p class="empty">지금은 기사가 없어요</p>'; }
  var MARKET = [["kr", "국내 증시"], ["us", "해외 증시"], ["fx", "금리·환율·원자재"], ["cr", "가상자산"]];
  function news(sub) {
    var n = data.news, subs = [["", "주요 뉴스"], ["market", "증시 속보"]].concat(n.sections.map(function (s) { return [s.key, s.name]; }), [["trend", "오늘의 화제"]]);
    var h = '<div class="chips">' + subs.map(function (s) { return '<a href="#news' + (s[0] ? "/" + s[0] : "") + '"' + (s[0] === sub ? ' aria-current="page"' : "") + ">" + esc(s[1]) + "</a>"; }).join("") + "</div>";
    if (!sub) h += list(n.front, true);
    else if (sub === "market") MARKET.forEach(function (g) {
      h += "<h2>" + g[1] + "</h2>" + list(n.market.filter(function (x) { return x.cat === g[0]; }).sort(function (a, b) { return new Date(b.t) - new Date(a.t); }));
    });
    else if (sub === "trend") h += n.trends.length ? n.trends.map(function (t) {
      return "<h2>" + esc(t.term) + "<small>" + esc(t.traffic ? "검색 " + t.traffic : "") + "</small></h2>" + list(t.news.slice(0, 3));
    }).join("") : list([]);
    else h += list((n.sections.filter(function (s) { return s.key === sub; })[0] || { items: [] }).items, true);
    var bar = view.querySelector(".chips"), x = bar ? bar.scrollLeft : 0;
    view.innerHTML = h;
    bar = view.querySelector(".chips"); bar.scrollLeft = x;
    var on = bar.querySelector("[aria-current]");
    if (on && (on.offsetLeft < bar.scrollLeft || on.offsetLeft + on.offsetWidth > bar.scrollLeft + bar.clientWidth)) bar.scrollLeft = on.offsetLeft - 60;
  }

  function paint() {
    var r = route.split("/"), isNews = r[0] === "news", isBrief = r[0] === "brief";
    $("title").textContent = isNews ? "뉴스" : "시황"; $("stamp").textContent = ""; $("notice").hidden = true;
    $("back").hidden = !isBrief; document.body.classList.toggle("full", isBrief);
    [].forEach.call(document.querySelectorAll("#tabs a"), function (a) {
      if ((a.hash === "#news") === isNews) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    need(isNews ? "news" : "brief", function () { isNews ? news(r[1] || "") : isBrief ? brief(r[1]) : today(); });
  }
  function go() {
    scroll[route] = window.scrollY; route = location.hash.slice(1) || "today";
    paint(); window.scrollTo(0, scroll[route] || 0);
  }
  function refresh() {
    $("reload").classList.add("busy"); loadedAt = Date.now();
    return Promise.all([load("brief"), load("news")]).then(function () { if (!/^brief/.test(route)) { var y = window.scrollY; paint(); window.scrollTo(0, y); } })
      .catch(function () { $("notice").textContent = "새로 불러오지 못했어요. 인터넷 연결을 확인해 주세요."; $("notice").hidden = false; })
      .then(function () { $("reload").classList.remove("busy"); });
  }
  $("back").onclick = function () { location.hash = "#today"; };
  $("reload").onclick = refresh;
  window.addEventListener("hashchange", go);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - loadedAt > 10 * 60000) refresh(); });
  loadedAt = Date.now(); go();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(function () {});
})();

/* The metro map's behaviour: hover or focus a line, open a station, move by keyboard, switch map / list.
   No framework, no request, no storage. The panel is filled from the list on the same page (the list is the
   source of truth, so nothing is sent to the browser twice and a reader without scripts has all of it). */
(function () {
  var root = document.querySelector("[data-mt]");
  if (!root) return;
  var svg = root.querySelector(".mt-svg");
  var panel = root.querySelector(".mt-panel");
  var views = root.querySelector(".mt-views");
  var stations = svg ? Array.prototype.slice.call(svg.querySelectorAll(".mt-st, .mt-ic")) : [];
  var selected = null;

  function clearHl() {
    root.removeAttribute("data-hl");
    var on = root.querySelectorAll(".mt-on");
    for (var i = 0; i < on.length; i++) on[i].classList.remove("mt-on");
  }
  function hl(id, id2) {
    clearHl();
    if (!id) return;
    root.setAttribute("data-hl", id);
    var all = svg.querySelectorAll("[data-l]");
    for (var i = 0; i < all.length; i++) {
      var l = all[i].getAttribute("data-l"), l2 = all[i].getAttribute("data-l2");
      if (l === id || l === id2 || l2 === id) {
        var g = all[i].closest(".mt-g, .mt-sg, .mt-tag, .mt-ic");
        if (g) g.classList.add("mt-on");
      }
    }
  }
  var lineOf = function (el) { var n = el.closest("[data-l]"); return n ? n.getAttribute("data-l") : null; };

  if (svg) {
    svg.addEventListener("mouseover", function (e) {
      if (selected) return;
      var id = lineOf(e.target); if (id && e.target.closest(".mt-g, .mt-st, .mt-tag, .mt-ic")) hl(id);
    });
    svg.addEventListener("mouseleave", function () { if (!selected) clearHl(); });
    svg.addEventListener("focusin", function (e) {
      var s = e.target.closest(".mt-st, .mt-ic"); if (s && !selected) hl(s.getAttribute("data-l"), s.getAttribute("data-l2"));
    });
    svg.addEventListener("focusout", function () { if (!selected) clearHl(); });
    svg.addEventListener("click", function (e) {
      var s = e.target.closest(".mt-st, .mt-ic");
      if (s) { open(s); return; }
      var g = e.target.closest(".mt-g, .mt-tag");
      if (g) { select(null); hl(g.getAttribute("data-l")); selected = null; }
      else { close(); }
    });
    svg.addEventListener("keydown", function (e) {
      var s = e.target.closest(".mt-st, .mt-ic"); if (!s) return;
      var k = e.key;
      if (k === "Enter" || k === " ") { e.preventDefault(); open(s); return; }
      if (k === "Escape") { close(); return; }
      var i = stations.indexOf(s), id = s.getAttribute("data-l"), nxt = null, j;
      if (k === "ArrowRight" || k === "ArrowLeft") {
        var same = stations.filter(function (x) { return x.getAttribute("data-l") === id; });
        same.sort(function (a, b) { return pos(a).x - pos(b).x; });
        var at = same.indexOf(s); nxt = same[at + (k === "ArrowRight" ? 1 : -1)];
      } else if (k === "ArrowDown" || k === "ArrowUp") {
        var lines = []; stations.forEach(function (x) { var l = x.getAttribute("data-l"); if (lines.indexOf(l) < 0) lines.push(l); });
        var li = lines.indexOf(id) + (k === "ArrowDown" ? 1 : -1);
        if (li >= 0 && li < lines.length) {
          var cand = stations.filter(function (x) { return x.getAttribute("data-l") === lines[li]; });
          var px = pos(s).x; cand.sort(function (a, b) { return Math.abs(pos(a).x - px) - Math.abs(pos(b).x - px); }); nxt = cand[0];
        }
      } else if (k === "Home") nxt = stations[0]; else if (k === "End") nxt = stations[stations.length - 1];
      else return;
      if (nxt) { e.preventDefault(); focusSt(nxt); }
    });
  }
  function pos(el) { var m = /translate\(([-\d.]+) ([-\d.]+)\)/.exec(el.getAttribute("transform") || ""); if (m) return { x: +m[1], y: +m[2] }; var r = el.querySelector("rect"); return { x: r ? +r.getAttribute("x") : 0, y: r ? +r.getAttribute("y") : 0 }; }
  function focusSt(el) { stations.forEach(function (x) { x.setAttribute("tabindex", "-1"); }); el.setAttribute("tabindex", "0"); el.focus({ preventScroll: false }); }
  for (var q = 0; q < stations.length; q++) stations[q].setAttribute("tabindex", "-1");
  var firstSt = svg ? svg.querySelector(".mt-st") : null;
  if (firstSt) firstSt.setAttribute("tabindex", "0"); else if (stations.length) stations[0].setAttribute("tabindex", "0");
  if (svg) svg.setAttribute("tabindex", "-1");

  function select(el) { stations.forEach(function (x) { x.removeAttribute("aria-expanded"); }); if (el) el.setAttribute("aria-expanded", "true"); }
  function open(el) {
    var id = el.getAttribute("data-s");
    var li = document.getElementById("mt-s-" + id);
    if (!li || !panel) return;
    select(el); selected = el; hl(el.getAttribute("data-l"), el.getAttribute("data-l2"));
    var art = li.closest(".mt-li");
    var lineName = art ? art.querySelector("h3").firstChild && art.querySelector("h3").textContent.replace(/\s+/g, " ").trim() : "";
    var head = li.querySelector(".mt-sh");
    panel.innerHTML = "";
    var h = document.createElement("h3"); h.textContent = head ? head.textContent.replace(/\s+/g, " ").trim() : id; panel.appendChild(h);
    if (lineName) { var p = document.createElement("p"); p.className = "mt-sm"; p.textContent = "Line: " + lineName; panel.appendChild(p); }
    var kids = li.children;
    for (var i = 0; i < kids.length; i++) { if (kids[i] === head) continue; var c = kids[i].cloneNode(true); if (c.tagName === "DETAILS") c.setAttribute("open", ""); panel.appendChild(c); }
    var b = document.createElement("button"); b.type = "button"; b.textContent = "Close"; b.className = "mt-close"; b.addEventListener("click", close); panel.appendChild(b);
    panel.setAttribute("data-open", "1");
  }
  function close() {
    selected = null; select(null); clearHl();
    if (panel) { panel.innerHTML = '<p class="mt-empty">Choose a station on the map (or press Enter on one) to see the place, the dates, the evidence and the people.</p>'; panel.removeAttribute("data-open"); }
  }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && selected) close(); });

  /* map / list */
  var btns = root.querySelectorAll("[data-view-btn]");
  function setView(v) {
    if (views) views.setAttribute("data-view", v);
    for (var i = 0; i < btns.length; i++) btns[i].setAttribute("aria-pressed", btns[i].getAttribute("data-view-btn") === v ? "true" : "false");
  }
  for (var i = 0; i < btns.length; i++) btns[i].addEventListener("click", function () { setView(this.getAttribute("data-view-btn")); });
  var narrow = window.matchMedia && window.matchMedia("(max-width: 44em)").matches;
  var pressed = narrow ? "list" : "map";
  for (var j = 0; j < btns.length; j++) btns[j].setAttribute("aria-pressed", btns[j].getAttribute("data-view-btn") === pressed ? "true" : "false");
  close();
})();

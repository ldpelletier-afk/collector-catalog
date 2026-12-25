"""The page served to the phone.

Kept as one self-contained string: no CDN, no build step, and nothing extra
for PyInstaller to bundle into the .app.  Plain HTML/CSS/JS so it loads
instantly over the home network and works whether or not the Wi-Fi has
internet.
"""

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Catalog">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="color-scheme" content="light dark">
<title>Collector Catalog</title>
<style>
:root{
  --bg:#ffffff; --fg:#0f172a; --sub:#475569; --line:#cdd5dd; --card:#f5f7fa;
  --primary:#1d4ed8; --on-primary:#ffffff; --ok:#166534; --warn:#92400e;
  --bad:#b91c1c; --bar:#eef2f6;
}
@media (prefers-color-scheme:dark){
  :root{
    --bg:#0f141b; --fg:#e5e9f0; --sub:#9aa7b8; --line:#2a3440; --card:#161d26;
    --primary:#3b82f6; --on-primary:#ffffff; --ok:#4ade80; --warn:#fbbf24;
    --bad:#f87171; --bar:#151c24;
  }
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%}
body{
  background:var(--bg); color:var(--fg); font:16px/1.4 -apple-system,
  BlinkMacSystemFont,"SF Pro Text",system-ui,sans-serif;
  display:flex; flex-direction:column;
  padding-top:env(safe-area-inset-top);
}
header{
  padding:10px 16px; background:var(--bar); border-bottom:1px solid var(--line);
  display:flex; align-items:center; gap:10px; position:sticky; top:0; z-index:5;
}
header h1{font-size:17px;margin:0;font-weight:600;flex:1}
#count{font-size:13px;color:var(--sub)}
main{flex:1;overflow-y:auto;-webkit-overflow-scrolling:touch}
.view{display:none;padding:12px 16px 24px}
.view.on{display:block}
input,select,textarea,button{font:inherit;font-size:16px;color:var(--fg)}
input,select,textarea{
  width:100%; padding:12px; background:var(--bg); border:1px solid var(--line);
  border-radius:10px; -webkit-appearance:none; appearance:none;
}
input:focus,select:focus,textarea:focus{outline:2px solid var(--primary);outline-offset:-1px}
label{display:block;font-size:13px;color:var(--sub);margin:14px 0 4px;font-weight:600}
button{
  border:0; border-radius:12px; padding:14px 16px; background:var(--primary);
  color:var(--on-primary); font-weight:600; width:100%; cursor:pointer;
}
button.ghost{background:var(--card);color:var(--fg);border:1px solid var(--line)}
button:active{opacity:.75}
.row{display:flex;gap:10px}
.row>*{flex:1}
ul.items{list-style:none;margin:0;padding:0}
ul.items li{
  padding:13px 4px; border-bottom:1px solid var(--line); cursor:pointer;
}
ul.items .t{font-weight:600}
ul.items .m{font-size:13px;color:var(--sub);margin-top:2px}
.log{list-style:none;margin:14px 0 0;padding:0}
.log li{
  padding:10px 12px; border-radius:10px; background:var(--card);
  margin-bottom:8px; font-size:14px; border-left:4px solid var(--line);
}
.log .added{border-left-color:var(--ok)}
.log .duplicate{border-left-color:var(--warn)}
.log .notfound,.log .invalid{border-left-color:var(--bad)}
.log b{display:block}
.log small{color:var(--sub)}
.log button{width:auto;padding:8px 12px;margin-top:8px;font-size:14px}
nav{
  display:flex; border-top:1px solid var(--line); background:var(--bar);
  padding-bottom:env(safe-area-inset-bottom);
}
nav button{
  background:none; color:var(--sub); border-radius:0; padding:12px 4px;
  font-size:13px; font-weight:600;
}
nav button.on{color:var(--primary);box-shadow:inset 0 2px 0 var(--primary)}
.hint{font-size:13px;color:var(--sub);margin:10px 0}
.err{color:var(--bad);font-size:14px;margin-top:10px;min-height:1.2em}
.center{max-width:320px;margin:12vh auto 0;text-align:center}
.actions{
  position:sticky; bottom:0; background:var(--bg); padding:12px 0 4px;
  border-top:1px solid var(--line); margin-top:18px;
}
.big{font-size:28px;letter-spacing:.12em;text-align:center;font-variant-numeric:tabular-nums}
.pill{display:inline-block;font-size:12px;color:var(--sub);border:1px solid var(--line);
  border-radius:999px;padding:2px 9px;margin-left:6px}
</style>
</head>
<body>

<header>
  <h1 id="title">Collector Catalog</h1>
  <span id="count"></span>
</header>

<main>
  <!-- Pairing -->
  <section id="v-pin" class="view on">
    <div class="center">
      <h2>Pair this phone</h2>
      <p class="hint">Enter the 6-digit PIN shown in Collector Catalog on your
        Mac. You only do this once on this phone.</p>
      <input id="pin" class="big" inputmode="numeric" autocomplete="one-time-code"
             maxlength="6" placeholder="000000" enterkeyhint="go">
      <div class="err" id="pin-err"></div>
      <button id="pair">Pair</button>
    </div>
  </section>

  <!-- Browse -->
  <section id="v-browse" class="view">
    <input id="q" type="search" placeholder="Search your collection"
           autocomplete="off" enterkeyhint="search">
    <p class="hint" id="browse-hint">Loading…</p>
    <ul class="items" id="list"></ul>
  </section>

  <!-- Add -->
  <section id="v-add" class="view">
    <label for="isbn">ISBN</label>
    <input id="isbn" class="big" inputmode="numeric" autocomplete="off"
           placeholder="978…" enterkeyhint="go">
    <p class="hint">Type the ISBN from the back of the book and press Go. The
      box clears itself, so you can go straight on to the next one.</p>
    <div class="row">
      <button id="add-isbn">Add book</button>
      <button id="go-manual" class="ghost">Add by hand</button>
    </div>
    <ul class="log" id="log"></ul>
  </section>

  <!-- Item / manual entry -->
  <section id="v-item" class="view">
    <div id="form"></div>
    <div class="err" id="item-err"></div>
    <div class="row actions">
      <button id="save">Save</button>
      <button id="back" class="ghost">Back</button>
    </div>
  </section>
</main>

<nav id="tabs" hidden>
  <button data-go="browse" class="on">Browse</button>
  <button data-go="add">Add</button>
</nav>

<script>
"use strict";
var PIN = localStorage.getItem("pin") || "";
var META = null, EDITING = null, LAST_VIEW = "browse";

function $(id){ return document.getElementById(id); }
function show(name){
  ["pin","browse","add","item"].forEach(function(v){
    $("v-"+v).classList.toggle("on", v===name);
  });
  if(name==="browse"||name==="add") LAST_VIEW = name;
  var tabs = $("tabs");
  tabs.hidden = (name==="pin");
  [].forEach.call(tabs.children, function(b){
    b.classList.toggle("on", b.dataset.go===name);
  });
  if(name==="add") setTimeout(function(){ $("isbn").focus(); }, 60);
}
function api(path, opts){
  opts = opts || {};
  opts.headers = Object.assign({"X-Catalog-Pin": PIN,
    "Content-Type":"application/json"}, opts.headers||{});
  return fetch(path, opts).then(function(r){
    return r.json().catch(function(){ return {}; }).then(function(body){
      if(!r.ok) throw new Error(body.error || ("HTTP "+r.status));
      return body;
    });
  });
}
function esc(s){
  return String(s==null?"":s).replace(/[&<>"]/g, function(c){
    return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];
  });
}

/* ── pairing ─────────────────────────────────────────────────────────── */
function tryPair(pin){
  PIN = pin;
  return api("/api/meta").then(function(meta){
    localStorage.setItem("pin", pin);
    META = meta;
    $("count").textContent = meta.total + " items";
    show("browse");
    loadList("");
  });
}
$("pair").onclick = function(){
  var v = $("pin").value.trim();
  $("pin-err").textContent = "";
  tryPair(v).catch(function(e){
    PIN = "";
    $("pin-err").textContent = (e.message==="Wrong PIN")
      ? "That PIN didn't match. Check the Mac." : e.message;
  });
};
$("pin").addEventListener("keydown", function(e){
  if(e.key==="Enter") $("pair").click();
});

/* ── browse ──────────────────────────────────────────────────────────── */
var searchTimer = null;
$("q").addEventListener("input", function(){
  clearTimeout(searchTimer);
  var v = this.value;
  searchTimer = setTimeout(function(){ loadList(v); }, 220);
});
function loadList(q){
  $("browse-hint").textContent = "Loading…";
  api("/api/items?limit=300&q=" + encodeURIComponent(q||""))
    .then(function(d){
      $("browse-hint").textContent = d.total
        ? (d.shown < d.total ? ("Showing " + d.shown + " of " + d.total)
                             : (d.total + (d.total===1?" item":" items")))
        : "Nothing found.";
      $("list").innerHTML = d.items.map(function(it){
        var meta = [it.creator, it.year].filter(Boolean).join(" · ");
        return "<li data-id=" + it.id + "><div class=t>" + esc(it.title) +
          "</div><div class=m>" + esc(meta) +
          "<span class=pill>" + esc(it.type_name) + "</span></div></li>";
      }).join("");
    })
    .catch(function(e){ $("browse-hint").textContent = e.message; });
}
$("list").addEventListener("click", function(e){
  var li = e.target.closest("li[data-id]");
  if(li) openItem(li.dataset.id);
});

/* ── add by ISBN: the desktop's rapid loop, on the phone ─────────────── */
function logLine(res){
  var li = document.createElement("li");
  li.className = res.status;
  var head, note;
  if(res.status==="added"){
    head = res.title || "(no title)";
    note = [res.creator, res.isbn].filter(Boolean).join(" · ");
  } else if(res.status==="duplicate"){
    head = res.title || res.isbn;
    note = "Already in your catalog · " + (res.isbn||"");
  } else if(res.status==="invalid"){
    head = res.isbn || "—";
    note = res.message || "Not an ISBN";
  } else {
    head = res.isbn || "—";
    note = res.title || "Not found online";
  }
  li.innerHTML = "<b>" + esc(head) + "</b><small>" + esc(note) + "</small>";
  if(res.status==="notfound"){
    var b = document.createElement("button");
    b.className = "ghost";
    b.textContent = "Add with just the ISBN";
    b.onclick = function(){ b.disabled = true; submitIsbn(res.isbn, true, li); };
    li.appendChild(b);
  }
  $("log").prepend(li);
}
function submitIsbn(isbn, stub, replace){
  return api("/api/isbn", {method:"POST", body: JSON.stringify({
      isbn: isbn, stub_if_missing: !!stub, skip_duplicates: true})})
    .then(function(res){
      if(replace) replace.remove();
      logLine(res);
      if(res.status==="added"){
        META.total = (META.total||0) + 1;
        $("count").textContent = META.total + " items";
      }
    })
    .catch(function(e){ logLine({status:"notfound", isbn:isbn, title:e.message}); });
}
function addCurrentIsbn(){
  var v = $("isbn").value.trim();
  if(!v) return;
  $("isbn").value = "";          // clear first, so the next one can go in
  $("isbn").focus();
  submitIsbn(v, false, null);
}
$("add-isbn").onclick = addCurrentIsbn;
$("isbn").addEventListener("keydown", function(e){
  if(e.key==="Enter"){ e.preventDefault(); addCurrentIsbn(); }
});

/* ── item form, used for editing and for adding by hand ──────────────── */
function fieldRow(f, value){
  if(f.type==="section")
    return "<h3 style='margin:22px 0 0;font-size:13px;letter-spacing:.06em;" +
           "text-transform:uppercase;color:var(--sub)'>" + esc(f.label) + "</h3>";
  var id = "f_" + f.name;
  var input = (f.type==="multiline")
    ? "<textarea id=" + id + " rows=4>" + esc(value) + "</textarea>"
    : "<input id=" + id + " value=\"" + esc(value) + "\" autocomplete=off>";
  return "<label for=" + id + ">" + esc(f.label) + "</label>" + input;
}
function renderForm(schema, values, heading){
  $("form").innerHTML = "<h2 style='margin:4px 0 0'>" + esc(heading) + "</h2>" +
    schema.map(function(f){ return fieldRow(f, values[f.name]||""); }).join("");
  $("form")._schema = schema;
}
function openItem(id){
  $("item-err").textContent = "";
  api("/api/items/" + id).then(function(it){
    EDITING = {id: it.id};
    renderForm(it.schema, it.fields, it.type_name);
    show("item");
  }).catch(function(e){ alert(e.message); });
}
$("go-manual").onclick = function(){
  var book = (META.types||[]).filter(function(t){ return t.bib_key==="book"; })[0]
             || (META.types||[])[0];
  if(!book){ alert("No categories in this catalog."); return; }
  EDITING = {id:null, type_id: book.id};
  renderForm(book.fields, {}, "New " + book.display_name);
  show("item");
};
$("back").onclick = function(){ show(LAST_VIEW); };
$("save").onclick = function(){
  var schema = $("form")._schema || [], fields = {};
  schema.forEach(function(f){
    if(!f.name) return;                 // section heading, nothing to save
    var el = $("f_" + f.name);
    if(el) fields[f.name] = el.value;
  });
  $("item-err").textContent = "Saving…";
  var req = EDITING.id
    ? api("/api/items/" + EDITING.id, {method:"POST",
        body: JSON.stringify({fields: fields})})
    : api("/api/items", {method:"POST",
        body: JSON.stringify({type_id: EDITING.type_id, fields: fields})});
  req.then(function(){
    $("item-err").textContent = "";
    if(!EDITING.id){ META.total = (META.total||0) + 1;
                     $("count").textContent = META.total + " items"; }
    show(LAST_VIEW);
    if(LAST_VIEW==="browse") loadList($("q").value);
  }).catch(function(e){ $("item-err").textContent = e.message; });
};

/* ── tabs ────────────────────────────────────────────────────────────── */
$("tabs").addEventListener("click", function(e){
  var b = e.target.closest("button[data-go]");
  if(!b) return;
  show(b.dataset.go);
  if(b.dataset.go==="browse") loadList($("q").value);
});

/* Already paired on this phone? Go straight in. */
if(PIN){
  tryPair(PIN).catch(function(){ PIN=""; localStorage.removeItem("pin");
                                 show("pin"); });
} else { show("pin"); }
</script>
</body>
</html>
"""

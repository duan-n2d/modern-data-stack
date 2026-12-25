"use strict";
(function(){
  var CLOSE_COLOR = '#64748B', INTRO_COLOR = '#2563EB', CLOSE_SEC = 99;
  var SLIDES = [], els = [], rendered = [], firstIdx = {}, keyIdx = Object.create(null), N = 0, cur = 0, searchReady = false;
  var stage = document.getElementById('stage'), bar = document.getElementById('bar'), count = document.getElementById('count');
  var secname = document.getElementById('secname'), toc = document.getElementById('toc'), ov = document.getElementById('ov'), body = document.body;
  var graphPanel = document.getElementById('graph'), graphSvg = document.getElementById('graph-svg'), graphInspector = document.getElementById('graph-inspector');
  var selectedGraphId = null, returnFocus = null;

  var searchIdx = [], rawText = [];
  function loadSet(key){ try { var v = JSON.parse(localStorage.getItem(key)); return Array.isArray(v) ? v : []; } catch(err){ return []; } }
  function saveSet(key, arr){ try { localStorage.setItem(key, JSON.stringify(arr)); } catch(err){} }
  // Progress and bookmarks are stored by slide key (for example "l03/comparison-matrix-choosing-a-platform"), so they survive content being added or reordered.
  // Quiz answers are [question id, option number] pairs.
  var SEEN_KEY = 'deck-seen-v2', BM_KEY = 'deck-bm-v2', QUIZ_KEY = 'deck-quiz-v1';
  var seen, bookmarks, answers;
  function loadSaved(){
    seen = loadSet(SEEN_KEY); bookmarks = loadSet(BM_KEY); answers = {};
    loadSet(QUIZ_KEY).forEach(function(a){ if(a) answers[a[0]] = Number(a[1]); });
  }
  loadSaved();
  // Old links such as #s42 count slides. Slides added after those links were retired are left out, so the numbers still match.
  var NOT_IN_NUMERIC_LINKS = /^(intro\/levels|practice\/(labs|checks)\/.*)$/;
  function pad2(n){ return (n < 10 ? '0' : '') + n; }
  function plain(s){ return String(tx(s) || '').replace(/`/g, ''); }
  function secStart(i){ return firstIdx[i] !== undefined ? firstIdx[i] : 0; }
  function translateSvg(el){
    return el;
  }

  function build(){
    CODES.length = 0; SLIDES = []; firstIdx = {}; keyIdx = Object.create(null); rendered = []; searchReady = false;
    var introName = tx('Introduction');
    [['title', titleSlide], ['agenda', agendaSlide], ['levels', levelsSlide], ['big-picture', bigPictureSlide]].forEach(function(p){
      var s = p[1]();
      SLIDES.push({ key: 'intro/' + p[0], sec: -1, color: INTRO_COLOR, group: introName, title: s.t ? plain(s.t) : X('Title', 'Tiêu đề'), kind: s.k, render: function(){
        return (s.k === 'html' && s.title === 'Title')
          ? s.html + (s.n ? '<div class="slide-in"><aside class="notes"><b>' + esc(tx('Speaker notes.')) + '</b> ' + inl(s.n) + '</aside></div>' : '')
          : slideHTML(s, null);
      } });
    });
    function add(s, key, secObj, sec, color){
      SLIDES.push({ key: key + '/' + s.id, sec: sec, color: color, group: secObj.name, title: plain(s.t), kind: s.k, render: function(){ return slideHTML(s, secObj); } });
    }
    PATHS.forEach(function(path){ path.layers.forEach(function(i){
      var meta = META[i], secObj = { name: (i + 1) + '. ' + tx(meta.name), icon: i };
      DATA[i].slides.forEach(function(s){ add(s, 'l' + pad2(i + 1), secObj, i, meta.color); });
    }); });
    ARCH.forEach(function(g, gi){
      var secObj = { name: X('Appendix: ', 'Phụ lục: ') + tx(g.name), icon: 5 };
      g.slides.forEach(function(s){ add(g.refs && !s.refs ? Object.assign({}, s, { refs: g.refs }) : s, 'tech/' + g.id, secObj, 30 + gi, g.color); });
    });
    PRACTICE.forEach(function(g, gi){
      var secObj = { name: X('Practice: ', 'Thực hành: ') + tx(g.name), icon: 5 };
      g.slides.forEach(function(s){ add(s, 'practice/' + g.id, secObj, 50 + gi, g.color); });
    });
    var closeObj = { name: tx('Roadmap and resources'), icon: 5 };
    CLOSING.forEach(function(s){ add(s, 'closing', closeObj, CLOSE_SEC, CLOSE_COLOR); });
    N = SLIDES.length;
    stage.innerHTML = ''; els = [];
    SLIDES.forEach(function(s, i){
      var el = document.createElement('section');
      el.className = 'slide'; el.tabIndex = -1; el.setAttribute('data-i', i); el.setAttribute('data-key', s.key);
      el.style.setProperty('--accent', s.color);
      el.setAttribute('aria-label', (i + 1) + ' / ' + N + ': ' + s.title);
      stage.appendChild(el); els.push(el);
      keyIdx[s.key] = i;
      if(firstIdx[s.sec] === undefined) firstIdx[s.sec] = i;
    });
    buildToc(); buildOv(); buildGraph();
  }
  // Slides are rendered the first time they are needed, so load time does not grow with the amount of content.
  function ensure(i){
    if(i < 0 || i >= N || rendered[i]) return;
    els[i].innerHTML = SLIDES[i].render(); translateSvg(els[i]); rendered[i] = true;
    els[i].querySelectorAll('form[data-q]').forEach(function(form){
      var option = form.querySelector('input[value="' + answers[form.getAttribute('data-q')] + '"]');
      if(option){ option.checked = true; showAnswer(form, option); }
    });
  }
  function showAnswer(form, option){
    var right = option.value === form.getAttribute('data-answer'), box = form.querySelector('.q-result');
    box.className = 'q-result ' + (right ? 'right' : 'wrong');
    box.innerHTML = '<p><b>' + (right ? X('Correct.', 'Đúng.') : X('Not quite.', 'Chưa đúng.')) + '</b></p>' + form.querySelector('template').innerHTML;
  }
  function ensureAll(){ for(var i = 0; i < N; i++) ensure(i); }
  function indexFromHash(h){
    var m = /^#s(\d+)$/.exec(h);
    if(m){
      var numbered = [];
      SLIDES.forEach(function(s, i){ if(!NOT_IN_NUMERIC_LINKS.test(s.key)) numbered.push(i); });
      return numbered[Math.max(0, Math.min(numbered.length, m[1]) - 1)];
    }
    if(h.indexOf('#/') !== 0) return null;
    var k; try { k = decodeURIComponent(h.slice(2)); } catch(err){ k = h.slice(2); }
    if(keyIdx[k] !== undefined) return keyIdx[k];
    // A section such as #/l03 or #/tech/kafka opens on its first slide.
    for(var i = 0; i < N; i++) if(SLIDES[i].key.indexOf(k + '/') === 0) return i;
    return null;
  }

  function kindLabel(k){
    return tx({ cards:'Overview / cards', table:'Table', quiz:'Knowledge check', lab:'Lab', code:'Code', svg:'Diagram', check:'Checklist', pit:'Pitfalls', html:'Overview / cards', list:'List', stack:'Overview / cards', components:'Components / table', model:'Diagram', lifecycle:'Lifecycle', incident:'Incident' }[k] || '');
  }
  function buildToc(){
    var h = '<div class="prog" id="prog"></div>';
    var marks = bookmarks.filter(function(k){ return keyIdx[k] !== undefined; });
    if(marks.length){
      h += '<h3>' + esc(tx('Bookmarks')) + '</h3>';
      marks.forEach(function(k){ var i = keyIdx[k]; h += '<a class="bmk" href="#/' + k + '" data-go="' + i + '" style="--accent:' + SLIDES[i].color + '"><span>' + esc(SLIDES[i].title) + '</span><span class="num">' + (i + 1) + '</span></a>'; });
    }
    h += '<h3>' + esc(tx('Introduction')) + '</h3>';
    [X('Title', 'Tiêu đề'), X('Agenda', 'Chương trình'), X('Paths by level', 'Lộ trình theo trình độ'), X('Big picture', 'Bức tranh tổng thể')].forEach(function(n, i){
      h += '<a href="#/' + SLIDES[i].key + '" data-go="' + i + '" style="--accent:' + INTRO_COLOR + '"><span>' + esc(n) + '</span><span class="num">' + (i + 1) + '</span></a>';
    });
    h += '<h3>' + esc(X('Learning paths', 'Lộ trình học')) + '</h3>';
    PATHS.forEach(function(path){
      h += '<h3>' + esc(tx(path.name)) + '</h3>';
      path.layers.forEach(function(i){
        var m = META[i];
        h += '<a href="#/' + SLIDES[secStart(i)].key + '" data-go="' + secStart(i) + '" data-s="' + i + '" style="--accent:' + m.color + '">' + icon(i).replace('<svg ', '<svg class="ico" ') + '<span>' + (i + 1) + '. ' + esc(tx(m.name)) + '</span><span class="num">' + (secStart(i) + 1) + '</span></a>';
      });
    });
    h += '<h3>' + esc(tx('Appendix: how the tools work inside')) + '</h3>';
    ARCH.forEach(function(g, gi){
      var idx = secStart(30 + gi);
      h += '<a href="#/' + SLIDES[idx].key + '" data-go="' + idx + '" data-s="' + (30 + gi) + '" style="--accent:' + g.color + '"><span>' + esc(tx(g.name)) + '</span><span class="num">' + (idx + 1) + '</span></a>';
    });
    h += '<h3>' + esc(tx('Practice: labs, knowledge checks, scenarios and incidents')) + '</h3>';
    PRACTICE.forEach(function(g, gi){
      var idx = secStart(50 + gi);
      h += '<a href="#/' + SLIDES[idx].key + '" data-go="' + idx + '" data-s="' + (50 + gi) + '" style="--accent:' + g.color + '"><span>' + esc(tx(g.name)) + '</span><span class="num">' + (idx + 1) + '</span></a>';
    });
    h += '<h3>' + esc(tx('Closing')) + '</h3>';
    var cs = secStart(CLOSE_SEC);
    CLOSING.forEach(function(s, j){
      h += '<a href="#/' + SLIDES[cs+j].key + '" data-go="' + (cs + j) + '" style="--accent:' + CLOSE_COLOR + '"><span>' + esc(plain(s.t)) + '</span><span class="num">' + (cs + j + 1) + '</span></a>';
    });
    toc.innerHTML = h;
  }
  function buildOv(){
    var h = '', last = null;
    SLIDES.forEach(function(s, i){
      if(s.group !== last){ if(last !== null) h += '</div>'; h += '<h3>' + esc(s.group) + '</h3><div class="og">'; last = s.group; }
      h += '<button data-go="' + i + '" style="--c:' + s.color + '"><span class="on">' + (i + 1) + '</span><span class="ot">' + esc(s.title) + '</span><span class="os">' + esc(kindLabel(s.kind)) + '</span></button>';
    });
    ov.innerHTML = h + '</div>';
  }

  function copyCode(btn){
    var text = CODES[parseInt(btn.getAttribute('data-i'), 10)] || '';
    var done = function(){
      btn.textContent = document.getElementById('status').textContent = X('Copied', 'Đã chép');
      setTimeout(function(){ btn.textContent = tx('Copy'); }, 1400);
    };
    var fallback = function(){
      var ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); done(); } catch(err){ btn.textContent = 'Ctrl+C'; }
      document.body.removeChild(ta);
    };
    if(navigator.clipboard && navigator.clipboard.writeText){ navigator.clipboard.writeText(text).then(done, fallback); } else { fallback(); }
  }

  stage.addEventListener('click', function(e){
    var c = e.target.closest('.copy'); if(c) copyCode(c);
  });
  stage.addEventListener('submit', function(e){
    var form = e.target.closest('form[data-q]'); if(!form) return;
    e.preventDefault();
    var option = form.querySelector('input:checked');
    if(!option){ form.querySelector('.q-result').textContent = X('Choose an answer first.', 'Hãy chọn một đáp án trước.'); return; }
    answers[form.getAttribute('data-q')] = option.value;
    saveSet(QUIZ_KEY, Object.keys(answers).map(function(k){ return [k, answers[k]]; }));
    showAnswer(form, option);
  });
  // Choosing another option hides the old result until it is checked again.
  stage.addEventListener('change', function(e){
    var box = e.target.form && e.target.form.querySelector('.q-result');
    if(box){ box.className = 'q-result'; box.innerHTML = ''; }
  });
  toc.addEventListener('click', function(e){
    var a = e.target.closest('a[data-go]'); if(!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault(); jump(parseInt(a.getAttribute('data-go'), 10));
  });
  ov.addEventListener('click', function(e){
    var b = e.target.closest('button[data-go]'); if(!b) return;
    jump(parseInt(b.getAttribute('data-go'), 10));
  });

  function go(i, noHash){
    i = Math.max(0, Math.min(N - 1, i));
    var moveFocus = document.activeElement === body || stage.contains(document.activeElement);
    if(els[cur]) els[cur].classList.remove('active');
    cur = i;
    ensure(cur);
    var el = els[cur]; el.classList.add('active'); el.scrollTop = el.scrollLeft = 0;
    if(moveFocus) el.focus({ preventScroll:true }); // so that arrow keys scroll this slide
    var s = SLIDES[cur];
    bar.style.width = (N > 1 ? (cur / (N - 1)) * 100 : 100) + '%';
    document.documentElement.style.setProperty('--accent', s.color);
    count.textContent = (cur + 1) + ' / ' + N;
    secname.textContent = s.group;
    document.title = s.title + ' | Modern Data Engineering';
    markToc();
    var obs = ov.querySelectorAll('button'); for(var q = 0; q < obs.length; q++){ obs[q].classList.toggle('cur', q === cur); }
    if(seen.indexOf(s.key) < 0){ seen.push(s.key); saveSet(SEEN_KEY, seen); }
    el.querySelectorAll('a[data-step]').forEach(function(a){ a.classList.toggle('seen', seen.indexOf(a.getAttribute('data-step')) >= 0); });
    updateProgress(); updateBm();
    document.getElementById('status').textContent = (cur + 1) + ' / ' + N + ': ' + s.title;
    if(!noHash){ try { history.replaceState(null, '', '#/' + s.key); } catch(err){} }
    setTimeout(function(){ ensure(cur + 1); ensure(cur - 1); }, 0);
  }
  // Moves to a slide picked from a panel. Unlike the next and previous buttons, it can be undone with the browser's Back button.
  function jump(i){
    closePanels();
    if(i !== cur){ try { history.pushState(null, '', location.href); } catch(err){} }
    go(i); els[cur].focus({ preventScroll:true });
  }
  function markToc(){
    toc.querySelectorAll('a:not(.bmk)').forEach(function(a){
      var sec = a.getAttribute('data-s'), on = sec ? Number(sec) === SLIDES[cur].sec : Number(a.getAttribute('data-go')) === cur;
      a.classList.toggle('cur', on);
      if(on){ a.setAttribute('aria-current', 'true'); if(body.classList.contains('toc-open')) a.scrollIntoView({ block:'nearest' }); }
      else a.removeAttribute('aria-current');
    });
  }
  function updateProgress(){
    var tot = {}, got = {}, seenSet = {}, done = 0;
    seen.forEach(function(k){ seenSet[k] = 1; });
    SLIDES.forEach(function(s){ tot[s.sec] = (tot[s.sec] || 0) + 1; if(seenSet[s.key]){ got[s.sec] = (got[s.sec] || 0) + 1; done++; } });
    var links = toc.querySelectorAll('a[data-s]');
    for(var k = 0; k < links.length; k++){
      var sec = links[k].getAttribute('data-s'), n = links[k].querySelector('.num');
      if(n) n.textContent = (got[sec] || 0) + '/' + (tot[sec] || 0);
    }
    var p = document.getElementById('prog');
    if(p) p.textContent = tx('Progress') + ': ' + done + ' / ' + N;
  }
  function updateBm(){
    var on = bookmarks.indexOf(SLIDES[cur].key) >= 0, b = document.getElementById('btn-bm');
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  function toggleBm(){
    var key = SLIDES[cur].key, i = bookmarks.indexOf(key);
    if(i >= 0) bookmarks.splice(i, 1); else bookmarks.push(key);
    saveSet(BM_KEY, bookmarks);
    refreshToc();
  }
  function refreshToc(){
    var focused = toc.contains(document.activeElement) && document.activeElement.getAttribute('href');
    buildToc(); updateProgress(); updateBm(); markToc();
    if(focused) (toc.querySelector('a[href="' + focused + '"]') || toc.querySelector('a')).focus();
  }
  function buildSearch(){
    if(searchReady) return;
    rawText = SLIDES.map(function(s){
      var codeCount = CODES.length, html = s.render();
      CODES.length = codeCount;
      // Button labels are not content, and quiz explanations would give the answers away.
      return html.replace(/<(button|template)[\s\S]*?<\/\1>/g, ' ').replace(/<[^>]*>/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ');
    });
    searchIdx = rawText.map(function(t){ return t.toLowerCase(); });
    searchReady = true;
  }
  function graphLines(value, maxLength){
    var words = String(value).split(/\s+/), lines = [], line = '';
    words.forEach(function(word){
      if(line && (line + ' ' + word).length > maxLength){ lines.push(line); line = word; }
      else line += (line ? ' ' : '') + word;
    });
    if(line) lines.push(line);
    return lines.slice(0, 2);
  }
  function graphEntities(){ return GRAPH_NODES.concat(CONCEPTS.map(function(c){ return {id:c.id, sec:c.layer - 1, label:c.label, description:c.description, slide:c.slide, requirements:c.requires || []}; })); }
  function graphEdges(){
    var edges=GRAPH_EDGES.slice();
    CONCEPTS.forEach(function(c){ (c.requires || []).forEach(function(req){ edges.push({from:req,to:c.id,relation:{en:'is prerequisite for',vi:'là điều kiện tiên quyết cho'}}); }); });
    return edges;
  }
  function buildGraph(){
    var positions = {}, entities=graphEntities(), edges=graphEdges();
    var parts = ['<defs><marker id="graph-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--muted)"/></marker></defs>'];
    graphSvg.setAttribute('viewBox', '0 0 1440 1040');
    graphSvg.setAttribute('aria-label', tx('Knowledge graph'));
    var rows={}; entities.forEach(function(node){ (rows[node.sec]||(rows[node.sec]=[])).push(node); });
    Object.keys(rows).forEach(function(sec){ rows[sec].forEach(function(node,row){
      var band=Number(sec)>=18?3:Math.floor(Number(sec)/6), col=Number(sec)>=18?Number(sec)-18:Number(sec)%6;
      positions[node.id]={x:14+col*238,y:44+band*250+row*70,width:208,height:58};
    }); });
    edges.forEach(function(edge){
      var from = positions[edge.from], to = positions[edge.to];
      if(!from || !to) return;
      parts.push('<path class="graph-edge" data-from="' + edge.from + '" data-to="' + edge.to + '" d="M' + (from.x + from.width / 2) + ' ' + (from.y + from.height / 2) + 'L' + (to.x + to.width / 2) + ' ' + (to.y + to.height / 2) + '" marker-end="url(#graph-arrow)"><title>' + esc(tx(edge.relation)) + '</title></path>');
    });
    entities.forEach(function(node, index){
      var point = positions[node.id]; if(!point) return;
      var labelLines = graphLines(tx(node.label), 25);
      var label = labelLines.map(function(line, i){ return '<tspan x="' + (point.x + 116) + '" dy="' + (i ? 14 : 0) + '">' + esc(line) + '</tspan>'; }).join('');
      parts.push('<g class="graph-node" data-graph-node="' + node.id + '" data-color="' + META[node.sec].color + '" style="--node-color:' + META[node.sec].color + '" role="button" tabindex="0" aria-pressed="false" aria-label="' + esc(tx(node.label)) + '"><title>' + esc(tx(node.description)) + '</title><rect x="' + point.x + '" y="' + point.y + '" width="' + point.width + '" height="' + point.height + '"/><text class="graph-node-number" x="' + (point.x + 12) + '" y="' + (point.y + 19) + '">' + (index + 1) + '</text><text x="' + (point.x + 116) + '" y="' + (point.y + (labelLines.length > 1 ? 25 : 33)) + '" text-anchor="middle">' + label + '</text></g>');
    });
    graphSvg.innerHTML = parts.join('');
    applyGraphFilter();
    if(selectedGraphId) selectGraphNode(selectedGraphId); else renderGraphInspector(null);
  }
  function applyGraphFilter(){
    var query = document.getElementById('graph-q').value.trim().toLowerCase();
    graphEntities().forEach(function(node){
      var match = !query || tx(node.label).toLowerCase().indexOf(query) >= 0;
      var el = graphSvg.querySelector('[data-graph-node="' + node.id + '"]');
      if(el){ el.classList.toggle('filtered', !match); el.setAttribute('tabindex', match ? 0 : -1); }
    });
  }
  function graphNeighbors(node){
    return graphEdges().filter(function(edge){ return edge.from === node.id || edge.to === node.id; }).map(function(edge){
      var outgoing = edge.from === node.id;
      return {node:graphEntities().filter(function(item){ return item.id === (outgoing ? edge.to : edge.from); })[0], relation:edge.relation, outgoing:outgoing};
    }).filter(function(item){ return !!item.node; });
  }
  function renderGraphInspector(node){
    if(!node){ graphInspector.innerHTML = '<p class="graph-empty">' + esc(tx('Select a concept to inspect its connections.')) + '</p>'; return; }
    var neighbors = graphNeighbors(node);
    var rows = neighbors.map(function(item){
      return '<button class="graph-relation" data-graph-select="' + item.node.id + '">' +
        (item.outgoing ? esc(tx(node.label)) : esc(tx(item.node.label))) +
        '<span>' + esc(tx(item.outgoing ? 'Outgoing' : 'Incoming')) + ': ' + esc(tx(item.relation)) + '</span>' +
        (item.outgoing ? esc(tx(item.node.label)) : esc(tx(node.label))) + '</button>';
    }).join('');
    graphInspector.innerHTML = '<h3 tabindex="-1">' + esc(tx(node.label)) + '</h3><p>' + esc(tx(node.description)) + '</p>' +
      '<button class="graph-open" data-graph-go="' + (node.slide && keyIdx[node.slide] !== undefined ? keyIdx[node.slide] : secStart(node.sec)) + '">' + esc(tx(node.slide ? 'Open topic' : 'Open layer')) + ' ' + (node.slide ? '' : (node.sec + 1)) + '</button>' +
      '<h4>' + esc(tx('Connected concepts')) + '</h4>' + (rows || '<p class="graph-empty">' + esc(tx('No concepts match this search.')) + '</p>');
  }
  function selectGraphNode(id){
    var node = graphEntities().filter(function(item){ return item.id === id; })[0];
    if(!node) return;
    selectedGraphId = id;
    var related = {};
    graphNeighbors(node).forEach(function(item){ related[item.node.id] = true; });
    graphSvg.querySelectorAll('.graph-node').forEach(function(el){
      var selected = el.getAttribute('data-graph-node') === id;
      var neighbor = !!related[el.getAttribute('data-graph-node')];
      el.classList.toggle('selected', selected);
      el.classList.toggle('neighbor', neighbor);
      el.classList.toggle('faded', !selected && !neighbor);
      el.setAttribute('aria-pressed', selected ? 'true' : 'false');
    });
    graphSvg.querySelectorAll('.graph-edge').forEach(function(el){
      var active = el.getAttribute('data-from') === id || el.getAttribute('data-to') === id;
      el.classList.toggle('active', active);
      el.classList.toggle('faded', !active);
    });
    renderGraphInspector(node);
  }
  // Search, overview and graph cover the slides, and so does the contents panel on a narrow screen. One is open at a time:
  // it takes the focus, the slides behind it cannot be reached, and closing it gives the focus back.
  var PANELS = { 'search-on':'btn-search', 'ov-on':'btn-ov', 'graph-on':'btn-graph', 'toc-open':'btn-toc' };
  function covers(cls){ return cls !== 'toc-open' || window.innerWidth < 1200; }
  function closePanels(except){ Object.keys(PANELS).forEach(function(c){ if(c !== except && covers(c)) setPanel(c, false); }); }
  function updateInert(){
    var open = Object.keys(PANELS).filter(function(c){ return covers(c) && body.classList.contains(c); })[0];
    stage.inert = !!open; toc.inert = !!open && open !== 'toc-open';
    // The graph also covers the header and the footer.
    document.querySelector('.topbar').inert = document.querySelector('.bottombar').inert = open === 'graph-on';
  }
  window.addEventListener('resize', updateInert); // turning a tablet can make room for the contents panel
  function setPanel(cls, on, target){
    if(on) closePanels(cls);
    if(on === body.classList.contains(cls)) return;
    body.classList.toggle(cls, on);
    document.getElementById(PANELS[cls]).setAttribute('aria-pressed', on ? 'true' : 'false');
    updateInert();
    if(!covers(cls)){ if(!on && toc.contains(document.activeElement)) els[cur].focus({ preventScroll:true }); return; }
    if(on) returnFocus = document.activeElement;
    // The old place is gone when the panel was opened on a wide screen or the page was rebuilt.
    var el = on ? target() : returnFocus && returnFocus.isConnected ? returnFocus : els[cur];
    el.focus({ preventScroll:!on }); // the reader may have scrolled on since
  }
  function setGraph(on){
    setPanel('graph-on', on, function(){ return document.getElementById('graph-q'); });
    graphPanel.setAttribute('aria-hidden', on ? 'false' : 'true');
  }
  function setSearch(on){
    if(on){ buildSearch(); runSearch(); } // the list must match the box and the language
    setPanel('search-on', on, function(){ return document.getElementById('q'); });
    if(on) document.getElementById('q').select();
  }
  function runSearch(){
    var q = document.getElementById('q').value.trim().toLowerCase(), box = document.getElementById('results'), found = document.getElementById('found');
    box.innerHTML = found.textContent = '';
    if(!q) return;
    var toks = q.split(/\s+/), inTitle = [], inText = [];
    function hasAll(text){ return toks.every(function(t){ return text.indexOf(t) >= 0; }); }
    SLIDES.forEach(function(s, i){
      if(hasAll((s.title + ' ' + s.group).toLowerCase())) inTitle.push(i); else if(hasAll(searchIdx[i])) inText.push(i);
    });
    var out = inTitle.concat(inText), total = out.length;
    out = out.slice(0, 40);
    found.textContent = !total ? tx('No results') : total > 40 ? X(total + ' slides found, first 40 shown', 'Tìm thấy ' + total + ' slide, hiển thị 40 slide đầu') : X(total + (total > 1 ? ' slides' : ' slide') + ' found', 'Tìm thấy ' + total + ' slide');
    var re = new RegExp('(' + toks.map(function(x){ return x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'gi');
    box.innerHTML = out.map(function(i){
      var pos = searchIdx[i].indexOf(toks[0]), start = Math.max(0, pos - 50);
      var snip = rawText[i].substr(start, 150).split(re).map(function(t, j){ return j % 2 ? '<mark>' + esc(t) + '</mark>' : esc(t); }).join('');
      return '<button data-go="' + i + '" style="--c:' + SLIDES[i].color + '"><b>' + (i + 1) + '. ' + esc(SLIDES[i].title) + '</b><small>' + esc(SLIDES[i].group) + '</small><small>…' + snip + '…</small></button>';
    }).join('');
  }
  function validate(){
    var saved = LANG;
    function texts(l){ LANG = l; build(); ensureAll(); return els.map(function(e){ return e.textContent; }); }
    var en = texts('en'), vi = texts('vi'), titles = SLIDES.map(function(s){ return s.title; });
    var word = /[A-Za-zÀ-ỹ]{4,}/g, untranslated = [], shareSum = 0;
    for(var i = 0; i < en.length; i++){
      var set = {}; (en[i].toLowerCase().match(word) || []).forEach(function(w){ set[w] = 1; });
      var v = vi[i].toLowerCase().match(word) || [], diff = 0;
      v.forEach(function(w){ if(!set[w]) diff++; });
      var share = v.length ? diff / v.length : 1;
      shareSum += share;
      if(share < 0.05) untranslated.push(titles[i]);
    }
    LANG = saved; build(); ensureAll(); go(Math.min(cur, N - 1), true);
    var noNotes = els.filter(function(e){ return !e.querySelector('.notes'); }).length;
    return { slides: N, withoutNotes: noNotes, avgTranslatedShare: Math.round(shareSum / en.length * 100) + '%', slidesWithNoTranslation: untranslated.length, withOfficialLinks: els.filter(function(e){ return e.querySelector('.refs'); }).length };
  }
  function setToc(on){ setPanel('toc-open', on, function(){ return toc.querySelector('a.cur') || toc.querySelector('a'); }); if(on) markToc(); }
  // The wide contents panel can be open but hidden behind another panel. Then the button brings it back into view.
  function toggleToc(){ var hidden = toc.inert; closePanels('toc-open'); setToc(hidden || !body.classList.contains('toc-open')); }
  function setOv(on){
    setPanel('ov-on', on, function(){ return ov.querySelector('button.cur'); });
    if(on) ov.querySelector('button.cur').scrollIntoView({ block:'center' });
  }
  function setNotes(on){ body.classList.toggle('show-notes', on); document.getElementById('btn-notes').setAttribute('aria-pressed', on ? 'true' : 'false'); }
  function setTheme(t){
    var root = document.documentElement;
    if(t) root.setAttribute('data-theme', t); else root.removeAttribute('data-theme');
    try { if(t) localStorage.setItem('deck-theme', t); } catch(err){}
  }
  function isDark(){
    var t = document.documentElement.getAttribute('data-theme');
    if(t) return t === 'dark';
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  }
  function applyStatic(){
    var a = document.querySelectorAll('[data-i18n]');
    for(var i = 0; i < a.length; i++) a[i].textContent = tx(a[i].getAttribute('data-i18n'));
    var b = document.querySelectorAll('[data-i18n-title]');
    for(var j = 0; j < b.length; j++){ var t = tx(b[j].getAttribute('data-i18n-title')); b[j].title = t; b[j].setAttribute('aria-label', t); }
    var d = document.querySelectorAll('[data-i18n-label]');
    for(var n = 0; n < d.length; n++) d[n].setAttribute('aria-label', tx(d[n].getAttribute('data-i18n-label')));
    var c = document.querySelectorAll('[data-i18n-placeholder]');
    for(var k = 0; k < c.length; k++) c[k].placeholder = tx(c[k].getAttribute('data-i18n-placeholder'));
    document.getElementById('lang-label').textContent = LANG === 'vi' ? 'VI' : 'EN';
    var lang = document.getElementById('btn-lang'); lang.setAttribute('aria-label', lang.textContent.trim() + ', ' + lang.title);
  }
  function setLang(l){
    closePanels(); // their content is rebuilt, so the focus could not stay in them
    LANG = l; document.documentElement.lang = (l === 'vi') ? 'vi' : 'en';
    try { localStorage.setItem('deck-lang', l); } catch(err){}
    var key = SLIDES[cur] && SLIDES[cur].key;
    applyStatic(); build(); go(keyIdx[key] !== undefined ? keyIdx[key] : Math.min(cur, N - 1), true);
  }

  document.getElementById('prev').addEventListener('click', function(){ go(cur - 1); });
  document.getElementById('next').addEventListener('click', function(){ go(cur + 1); });
  document.getElementById('btn-toc').addEventListener('click', toggleToc);
  document.getElementById('scrim').addEventListener('click', function(){ setToc(false); });
  document.getElementById('btn-ov').addEventListener('click', function(){ setOv(!body.classList.contains('ov-on')); });
  document.getElementById('btn-graph').addEventListener('click', function(){ setGraph(!body.classList.contains('graph-on')); });
  document.getElementById('graph-close').addEventListener('click', function(){ setGraph(false); });
  document.getElementById('graph-q').addEventListener('input', applyGraphFilter);
  graphSvg.addEventListener('click', function(e){ var node = e.target.closest('[data-graph-node]'); if(node) selectGraphNode(node.getAttribute('data-graph-node')); });
  graphSvg.addEventListener('keydown', function(e){ if((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-graph-node]')){ e.preventDefault(); selectGraphNode(e.target.getAttribute('data-graph-node')); } });
  graphInspector.addEventListener('click', function(e){
    var node = e.target.closest('[data-graph-select]');
    if(node){ selectGraphNode(node.getAttribute('data-graph-select')); graphInspector.querySelector('h3').focus(); return; }
    var target = e.target.closest('[data-graph-go]');
    if(target) jump(parseInt(target.getAttribute('data-graph-go'), 10));
  });
  document.getElementById('btn-notes').addEventListener('click', function(){ setNotes(!body.classList.contains('show-notes')); });
  document.getElementById('btn-theme').addEventListener('click', function(){ setTheme(isDark() ? 'light' : 'dark'); });
  document.getElementById('btn-search').addEventListener('click', function(){ setSearch(!body.classList.contains('search-on')); });
  document.getElementById('btn-bm').addEventListener('click', toggleBm);
  document.getElementById('q').addEventListener('input', runSearch);
  document.getElementById('results').addEventListener('click', function(e){ var b = e.target.closest('button[data-go]'); if(b) jump(parseInt(b.getAttribute('data-go'), 10)); });
  document.getElementById('btn-lang').addEventListener('click', function(){ setLang(LANG === 'vi' ? 'en' : 'vi'); });
  document.getElementById('btn-print').addEventListener('click', function(){ body.classList.add('printing'); ensureAll(); window.print(); });
  window.addEventListener('beforeprint', function(){ body.classList.add('printing'); ensureAll(); });
  window.addEventListener('afterprint', function(){ body.classList.remove('printing'); });

  function canScroll(el, side, size, dir){
    if(!el) return false;
    var at = el['scroll' + side], rest = el['scroll' + size] - el['client' + size] - at;
    return (dir > 0 ? rest : at) > (side === 'Top' ? 40 : 1); // the last 40px of a slide are padding
  }
  document.addEventListener('keydown', function(e){
    if(e.ctrlKey || e.metaKey || e.altKey) return;
    var tag = (e.target && e.target.tagName) || '', k0 = e.key;
    if(body.classList.contains('graph-on')){ if(k0 === 'Escape') setGraph(false); return; }
    if(k0 === 'Escape' && body.classList.contains('search-on')){ setSearch(false); return; }
    // An answer in a knowledge check needs only the space bar and the arrows. A text box needs every key.
    if(tag === 'INPUT' && (e.target.type !== 'radio' || /^( |Arrow)/.test(k0))) return;
    if(k0 === '/'){ e.preventDefault(); setSearch(true); return; }
    var onBtn = e.target && e.target.closest && e.target.closest('button,a');
    var k = e.key;
    if((k === ' ' || k === 'Enter') && onBtn) return;
    var page = k === 'PageDown' || (k === ' ' && !e.shiftKey) ? 1 : k === 'PageUp' || k === ' ' ? -1 : 0;
    var step = k === 'ArrowRight' ? 1 : k === 'ArrowLeft' ? -1 : 0;
    if(page || step || k === 'Home' || k === 'End'){
      // Behind an open panel the slides stay where they are. Wide code scrolls to its end before the arrows change the slide.
      if(stage.inert || (step && canScroll(e.target.closest('pre,.tw,.fig'), 'Left', 'Width', step))) return;
      e.preventDefault();
      if(page && canScroll(els[cur], 'Top', 'Height', page)) els[cur].scrollTop += page * els[cur].clientHeight * .85;
      else go(k === 'Home' ? 0 : k === 'End' ? N - 1 : cur + (page || step));
    }
    else if(k === 'o' || k === 'O'){ setOv(!body.classList.contains('ov-on')); }
    else if(k === 'n' || k === 'N'){ setNotes(!body.classList.contains('show-notes')); }
    else if(k === 'g' || k === 'G'){ e.preventDefault(); setGraph(true); } // without preventDefault the letter lands in the filter
    else if(k === 'm' || k === 'M'){ toggleToc(); }
    else if(k === 't' || k === 'T'){ setTheme(isDark() ? 'light' : 'dark'); }
    else if(k === 'b' || k === 'B'){ toggleBm(); }
    else if(k === 'l' || k === 'L'){ setLang(LANG === 'vi' ? 'en' : 'vi'); }
    else if(k === 'Escape'){ if(body.classList.contains('ov-on')) setOv(false); else if(body.classList.contains('toc-open')) setToc(false); }
  });

  var sx = null, sy = null;
  stage.addEventListener('touchstart', function(e){ if(e.touches.length === 1){ sx = e.touches[0].clientX; sy = e.touches[0].clientY; } }, { passive:true });
  stage.addEventListener('touchend', function(e){
    if(sx === null) return;
    var dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy; sx = null;
    if(Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy) * 1.8){
      var t = e.target.closest && e.target.closest('.tw,pre,.fig');
      if(t && t.scrollWidth > t.clientWidth) return;
      go(cur + (dx < 0 ? 1 : -1));
    }
  }, { passive:true });
  window.addEventListener('hashchange', function(){ closePanels(); go(indexFromHash(location.hash) || 0); });
  // Another tab saved progress or a bookmark: use it here too, so that the next save does not undo it.
  window.addEventListener('storage', function(){ loadSaved(); refreshToc(); });

  // init
  var savedLang = null;
  try { savedLang = localStorage.getItem('deck-lang'); var th = localStorage.getItem('deck-theme'); if(th) setTheme(th); } catch(err){}
  if(!savedLang && navigator.language && /^vi/i.test(navigator.language)) savedLang = 'vi';
  LANG = (savedLang === 'vi') ? 'vi' : 'en';
  document.documentElement.lang = LANG;
  applyStatic(); build();
  if(window.innerWidth >= 1200) setToc(true);
  go(indexFromHash(location.hash) || 0, !location.hash);
  window.__DECK = { get N(){ return N; }, get slides(){ return SLIDES; }, go: go, goKey: function(k){ if(keyIdx[k] !== undefined) go(keyIdx[k]); }, setLang: setLang, validate: validate, find: function(hash){ var i = indexFromHash(hash); return i === null ? null : SLIDES[i].key; } };
})();

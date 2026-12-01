'use strict';

const $ = (selector) => document.querySelector(selector);
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons = {
  home:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  note:'<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h4M9 12h6M9 16h6"/>',
  graph:'<circle cx="12" cy="12" r="3"/><circle cx="4" cy="4" r="2"/><circle cx="20" cy="5" r="2"/><circle cx="5" cy="21" r="2"/><circle cx="21" cy="20" r="2"/><path d="m6 6 4 4m4-1 4-3M7 19l3-4m4 0 5 4"/>',
  path:'<path d="M7 21V5m0 7h8V5M7 18h10"/><circle cx="7" cy="4" r="2"/><circle cx="15" cy="4" r="2"/><circle cx="19" cy="18" r="2"/>',
  archive:'<rect x="3" y="3" width="18" height="5" rx="1"/><path d="M5 8v13h14V8M9 12h6"/>',
  tag:'<path d="M3 3h8l10 10-8 8L3 11z"/><circle cx="7" cy="7" r="1"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.note}</svg>`;
let state = {notes:[], paths:[], graph:{notes:[],topics:[],edges:[]}, ai:{enabled:false}};
let view = 'home', topic = '', query = '', dirty = false, toastTimer, modalRevision = 0;
const modal = $('#modal');

async function api(url, data, method='POST') {
  const options = data === undefined ? {} : {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)};
  let response;
  try { response = await fetch(url, options); }
  catch { throw new Error('Der lokale Server ist nicht erreichbar. Starte ihn erneut und versuche es noch einmal.'); }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Die Anfrage ist fehlgeschlagen.');
  return result;
}
async function reload() { state = await api('/api/state'); render(); }
function notify(message, error=false) {
  clearTimeout(toastTimer);
  $('#toast').textContent = message;
  $('#toast').className = error ? 'error' : '';
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => { $('#toast').hidden = true; }, error ? 10000 : 4500);
}
function date(value) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? 'Importiert' : parsed.toLocaleDateString('de-DE',{day:'numeric', month:'short'});
}
const activeNotes = () => state.notes.filter(n => !n.archived);
const getNote = id => state.notes.find(n => n.id === id);
const tagsHTML = (tags) => tags.map((tag,i)=>`<span class="tag ${i%3===1?'purple':i%3===2?'sand':''}">${esc(tag)}</span>`).join('');
const intro = (eyebrow,title,description,extra='') => `<section class="intro"><div><div class="eyebrow"><span class="local-dot"></span>${eyebrow}</div><h1>${title}</h1><p>${description}</p></div>${extra}</section>`;
function empty(title,description,actions='') { return `<div class="empty"><div class="empty-symbol" aria-hidden="true">✳</div><h2>${title}</h2><p>${description}</p><div class="actions">${actions}</div></div>`; }
function render() {
  const menu = [['home','home','Überblick'],['notes','note','Bibliothek'],['graph','graph','Wissensgraph'],['paths','path','Lernpfade'],['archive','archive','Archiv']];
  $('#navigation').innerHTML = menu.map(([id,glyph,label]) => `<button class="nav-item ${view===id?'active':''}" data-action="view" data-view="${id}" ${view===id?'aria-current="page"':''}>${icon(glyph)}${label}${id==='notes'?`<span class="count">${activeNotes().length}</span>`:''}</button>`).join('');
  const templates = {home:homeView, notes:libraryView, graph:graphView, paths:pathsView, archive:libraryView};
  $('#content').innerHTML = templates[view]() + '<div class="mobile-tools"><button class="button" data-action="import">Importieren</button><a class="button" href="/api/export" download>Backup</a><button class="button" data-action="settings">Info</button></div>';
}
function navigate(next) {
  view=next; topic=''; query=''; $('#search').value=''; render();
}
function noteRow(n) {
  return `<button class="note-row" data-action="open-note" data-id="${esc(n.id)}"><span class="note-icon">${icon('note')}</span><span class="note-body"><span class="note-title">${esc(n.title)}</span><span class="note-excerpt">${esc(n.content)}</span><span class="note-meta">${tagsHTML(n.tags.slice(0,2))}<span>${date(n.updated_at)}</span></span></span><span class="row-arrow" aria-hidden="true">↗</span></button>`;
}
function homeView() {
  const notes=activeNotes(), done=state.paths.reduce((sum,p)=>sum+p.steps.filter(s=>s.done).length,0);
  const metrics = [['Notizen',notes.length,'note'],['Themen',state.graph.topics.length,'tag'],['Verknüpfungen',state.graph.edges.length,'graph'],['Lernschritte',done,'path']];
  const stamp = new Date().toLocaleDateString('de-DE',{weekday:'short',day:'numeric',month:'long'});
  const path = state.paths.find(p=>p.steps.some(s=>!s.done)) || state.paths[0];
  return intro('DEIN PERSÖNLICHER WISSENSRAUM','Aus Gedanken wird Wissen.','Sammeln, verbinden, weiterdenken. Hier findet alles zusammen.',`<span class="date-pill">${esc(stamp)}</span>`) +
  `<div class="stats">${metrics.map(([label,value,glyph])=>`<div class="stat"><div class="stat-top">${label}${icon(glyph)}</div><div class="stat-value">${value.toString().padStart(2,'0')}</div></div>`).join('')}</div>
  <div class="dashboard-grid"><section class="panel"><div class="panel-heading"><h2>Zuletzt festgehalten</h2><button class="text-button" data-action="view" data-view="notes">Alle Notizen ↗</button></div><p class="panel-subtitle">Kleine Erkenntnisse, die bleiben.</p>${notes.length?`<div class="note-list">${notes.slice(0,4).map(noteRow).join('')}</div>`:empty('Ein Gedanke ist ein Anfang.','Halte deine erste Idee fest oder entdecke den Wissensraum mit Beispielen.','<button class="button primary" data-action="new-note">Erste Notiz</button><button class="button" data-action="demo">Beispiele laden</button>')}</section>
  <section class="panel"><div class="panel-heading"><h2>Alles ist verbunden</h2><button class="text-button" data-action="view" data-view="graph">Graph öffnen ↗</button></div><p class="panel-subtitle">Deine Notizen und ihre gemeinsamen Themen.</p><div class="graph-frame compact">${graphSVG(true)}</div><div class="graph-bottom"><span class="legend"><i></i> Themen verbinden Gedanken</span><span>${state.graph.edges.length} Verknüpfungen</span></div></section></div>
  <div class="dashboard-bottom"><section class="capture-panel"><span class="capture-asterisk" aria-hidden="true">✳</span><div><h2>Was beschäftigt dich gerade?</h2><p>Eine Frage, eine Idee, ein Satz aus einem Buch.<br>Gib dem Gedanken einen Platz.</p><button class="text-button" data-action="new-note">Gedanken festhalten <span aria-hidden="true">↗</span></button></div></section>
  <section class="panel path-preview"><div class="path-header"><span class="eyebrow">WEITER WACHSEN</span><button class="text-button" data-action="view" data-view="paths">Lernpfade ↗</button></div><h2>${path?esc(path.title):'Vom Verstehen ins Tun.'}</h2><p>${path?'Ein kleiner Schritt bringt dich weiter.':'Mach aus einer großen Frage kleine, erreichbare Schritte.'}</p>${path?`<progress value="${path.steps.filter(s=>s.done).length}" max="${path.steps.length}" aria-label="Fortschritt im Lernpfad"></progress><p>${path.steps.filter(s=>s.done).length} von ${path.steps.length} Schritten abgeschlossen</p>`:'<button class="text-button" data-action="new-path">Ersten Lernpfad anlegen ↗</button>'}</section></div>`;
}
function filteredNotes() {
  const terms=query.toLocaleLowerCase('de-DE').split(/\s+/).filter(Boolean);
  return state.notes.filter(n => n.archived === (view==='archive') && (!topic || n.tags.includes(topic)) && terms.every(term=>[n.title,n.content,n.source,...n.tags].join(' ').toLocaleLowerCase('de-DE').includes(term)));
}
function libraryView() {
  const archive=view==='archive', notes=filteredNotes();
  const tags=[...new Set(state.notes.filter(n=>n.archived===archive).flatMap(n=>n.tags))].sort();
  const toolbar = `<div class="toolbar"><button class="chip ${!topic?'active':''}" data-action="tag" data-tag="">Alle Themen</button>${tags.map(t=>`<button class="chip ${t===topic?'active':''}" data-action="tag" data-tag="${esc(t)}">${esc(t)}</button>`).join('')}</div>`;
  return intro(archive?'BEWAHREN STATT VERLIEREN':'DEINE SAMMLUNG',archive?'Platz für später.':'Gedanken mit einem Zuhause.',archive?'Archivierte Notizen bleiben erhalten und lassen sich jederzeit zurückholen.':`${notes.length} Notizen · Jeder Gedanke kann der Anfang von etwas sein.`)+toolbar+
    (notes.length?`<div class="library-grid">${notes.map(n=>`<button class="note-card" data-action="open-note" data-id="${esc(n.id)}"><span class="card-top"><span class="note-icon">${icon('note')}</span><span>${date(n.updated_at)}</span></span><span class="note-title">${esc(n.title)}</span><span class="note-excerpt">${esc(n.content)}</span><span class="note-meta">${tagsHTML(n.tags)}</span></button>`).join('')}</div>`:empty(query||topic?'Hier ist es noch still.':archive?'Dein Archiv ist leer.':'Deine Bibliothek wartet auf dich.',query||topic?'Versuche einen anderen Suchbegriff oder ein anderes Thema.':archive?'Wenn du eine Notiz archivierst, findest du sie hier wieder.':'Halte fest, was du nicht vergessen möchtest.',query||topic?'<button class="button" data-action="clear-filter">Filter zurücksetzen</button>':!archive?'<button class="button primary" data-action="new-note">Neue Notiz</button>':''));
}
function graphSVG(compact=false) {
  const max=compact?14:40, notes=activeNotes().slice(0,max);
  if(!notes.length) return empty('Ideen suchen Verbindung.','Gemeinsame Themen verbinden deine Notizen automatisch.');
  const topics=[...new Set(notes.flatMap(n=>n.tags))].slice(0,compact?9:20);
  const width=800,height=compact?480:550,cx=400,cy=height/2;
  const npos={},tpos={};
  notes.forEach((n,i)=>{const a=(i/notes.length)*Math.PI*2-Math.PI/2;npos[n.id]=[cx+Math.cos(a)*295,cy+Math.sin(a)*(compact?182:215)];});
  topics.forEach((t,i)=>{const a=(i/topics.length)*Math.PI*2+.4;const r=topics.length===1?0:100;tpos[t]=[cx+Math.cos(a)*r,cy+Math.sin(a)*r*.85];});
  const lines=notes.flatMap(n=>n.tags.filter(t=>tpos[t]).map(t=>`<line x1="${npos[n.id][0]}" y1="${npos[n.id][1]}" x2="${tpos[t][0]}" y2="${tpos[t][1]}" stroke="#cfc3dd" stroke-width="1.2" opacity=".65"/>`)).join('');
  const text=(s,len)=>s.length>len?s.slice(0,len-1)+'…':s;
  const topicNodes=topics.map(t=>`<g class="graph-topic" role="button" tabindex="0" aria-label="Thema ${esc(t)} öffnen" data-action="graph-tag" data-tag="${esc(t)}"><title>${esc(t)}</title><circle cx="${tpos[t][0]}" cy="${tpos[t][1]}" r="17" fill="#e2d9ec" stroke="#c2b1d5"/><text x="${tpos[t][0]}" y="${tpos[t][1]+34}" text-anchor="middle" font-size="13" fill="#8b75a0">${esc(text(t,20))}</text></g>`).join('');
  const noteNodes=notes.map(n=>`<g class="graph-note" role="button" tabindex="0" aria-label="Notiz ${esc(n.title)} öffnen" data-action="open-note" data-id="${esc(n.id)}"><title>${esc(n.title)}</title><circle cx="${npos[n.id][0]}" cy="${npos[n.id][1]}" r="7" fill="#fdfbff" stroke="#a491ba" stroke-width="2"/><text x="${npos[n.id][0]}" y="${npos[n.id][1]+23}" text-anchor="middle" font-size="12" fill="#85867f">${esc(text(n.title,22))}</text></g>`).join('');
  return `<svg viewBox="0 0 ${width} ${height}" role="group" aria-label="Wissensgraph mit ${notes.length} Notizen und ${topics.length} Themen"><circle cx="${cx}" cy="${cy}" r="120" fill="none" stroke="#eeebf1" stroke-dasharray="3 7"/>${lines}${topicNodes}${noteNodes}</svg>`;
}
function graphView() {
  return intro('VERBINDUNGEN ENTDECKEN','Wissen wächst dazwischen.','Klicke auf eine Notiz oder ein Thema, um den nächsten Zusammenhang zu entdecken.')+`<section class="panel"><div class="graph-frame full-graph">${graphSVG()}</div><div class="graph-bottom"><span class="legend"><i></i> Große Knoten: Themen · Kleine Knoten: Notizen</span><span>${Math.min(activeNotes().length,40)} von ${activeNotes().length} Notizen</span></div></section><p class="hint">Der Graph zeigt bis zu 40 zuletzt bearbeitete Notizen und 20 Themen. Linien stehen für zugeordnete Themen, nicht für bestätigte inhaltliche Beziehungen.</p><div class="section-head"><h2 class="section-title">Themen entdecken</h2></div><div class="toolbar">${state.graph.topics.map(t=>`<button class="chip" data-action="graph-tag" data-tag="${esc(t.id)}">${esc(t.id)} · ${t.count}</button>`).join('')}</div>`;
}
function pathsView() {
  return intro('SCHRITT FÜR SCHRITT','Neugier bekommt eine Richtung.','Eigene Lernpfade, kleine Schritte, sichtbarer Fortschritt.','<button class="button primary" data-action="new-path">＋ Lernpfad</button>')+(state.paths.length?`<div class="paths-grid">${state.paths.map(p=>{const done=p.steps.filter(s=>s.done).length;return `<section class="panel path-card"><div class="path-header"><h2>${esc(p.title)}</h2><button class="icon-button" aria-label="Lernpfad bearbeiten" data-action="edit-path" data-id="${esc(p.id)}">✎</button></div><progress value="${done}" max="${p.steps.length}" aria-label="${esc(p.title)}: ${done} von ${p.steps.length}"></progress><p class="path-count">${done} / ${p.steps.length} Schritte abgeschlossen${done===p.steps.length?' · Geschafft!':''}</p>${p.steps.map((s,i)=>`<label class="step ${s.done?'done':''}"><input type="checkbox" data-path="${esc(p.id)}" data-step="${i}" ${s.done?'checked':''}><span>${esc(s.title)}</span></label>`).join('')}</section>`;}).join('')}</div>`:empty('Was möchtest du verstehen?','Teile ein Thema in kleine Schritte auf. Du kannst einen Lernpfad auch aus einer Notizanalyse übernehmen.','<button class="button primary" data-action="new-path">Lernpfad anlegen</button>'));
}
function showModal(title,body,eyebrow='DEIN WISSENSRAUM') {
  modalRevision++;
  dirty=false;
  $('#modal-content').innerHTML=`<div class="modal-header"><div><div class="eyebrow">${eyebrow}</div><h2 id="modal-title">${esc(title)}</h2></div><button class="icon-button" data-action="close" aria-label="Schließen">×</button></div><div class="modal-body">${body}<div class="error-box" id="form-error" role="alert"></div></div>`;
  if(!modal.open) modal.showModal();
  modal.scrollTop=0;
  requestAnimationFrame(()=>{$('#modal-content input, #modal-content textarea')?.focus();});
}
function closeModal() {
  if(dirty && !confirm('Ungespeicherte Eingaben verwerfen?')) return;
  modalRevision++; dirty=false; modal.close();
}
function noteEditor(note=null, initial={}) {
  const n=note||{title:'',content:'',source:'',tags:[],...initial};
  showModal(note?'Notiz bearbeiten':'Ein neuer Gedanke.',`<form id="note-form" data-id="${esc(note?.id||'')}" data-version="${note?.version||''}"><label class="form-field">Titel<input name="title" required maxlength="200" placeholder="Worum geht es?" value="${esc(n.title)}"></label><label class="form-field">Deine Notiz<textarea class="note-editor" name="content" required maxlength="100000" placeholder="Halte fest, was dich beschäftigt …">${esc(n.content)}</textarea></label><label class="form-field">Themen<input name="tags" maxlength="500" placeholder="z. B. lernen, kreativität, musik" value="${esc(n.tags.join(', '))}"><span class="field-hint">Mit Kommas trennen · Themen verbinden deine Notizen im Graphen.</span></label><label class="form-field">Quelle (optional)<input type="url" name="source" maxlength="2000" placeholder="https://…" value="${esc(n.source)}"></label><div class="form-footer"><span>Wird lokal auf deinem Gerät gespeichert.</span><div class="actions"><button class="button" type="button" data-action="close">Abbrechen</button><button class="button primary" type="submit">Notiz speichern</button></div></div></form>`,'FESTHALTEN & WEITERDENKEN');
}
function analysisHTML(n) {
  const a=n.analysis;if(!a)return '';
  const list=items=>`<ul>${items.map(s=>`<li>${esc(s)}</li>`).join('')}</ul>`;
  return `<section class="analysis-box"><div class="eyebrow">${a.mode==='openai'?'KI-ENTWURF · ANALYST + KRITIKER':'LOKALER TEXTAUSZUG · OHNE KI'}</div><h3>Ein zweiter Blick.</h3><p>${esc(a.summary)}</p><h4>Begriffe</h4><div class="note-meta">${tagsHTML(a.concepts)}</div><h4>Offene Fragen</h4>${list(a.questions)}<h4>${a.mode==='openai'?'Kritische Perspektive':'Einordnung'}</h4>${list(a.caveats)}<h4>Nächste Lernschritte</h4>${list(a.next_steps)}${a.next_steps.length?`<button class="button small purple" data-action="path-from-note" data-id="${esc(n.id)}">Als Lernpfad übernehmen ↗</button>`:''}<p class="hint">${a.mode==='openai'?`Modell: ${esc(a.model)} · KI-Aussagen sind nicht verifiziert.`:'Begriffe nach Worthäufigkeit. Der Textauszug ersetzt keine Zusammenfassung.'}</p></section>`;
}
function noteDetail(id) {
  const n=getNote(id);if(!n)throw new Error('Notiz nicht gefunden. Bitte neu laden.');
  const related=activeNotes().filter(other=>other.id!==n.id&&other.tags.some(t=>n.tags.includes(t))).slice(0,5);
  const relatedHTML = related.length ? `<section class="related"><h3>Verwandte Gedanken</h3>${related.map(r=>`<button class="text-button" data-action="open-note" data-id="${esc(r.id)}">${esc(r.title)} ↗</button>`).join('')}</section>` : '';
  showModal(n.title,`<div class="note-meta">${tagsHTML(n.tags)}<span>Bearbeitet ${date(n.updated_at)}</span>${n.archived?'<span class="tag">Archiviert</span>':''}</div>
    <div class="note-content">${esc(n.content)}</div>
    ${n.source?`<a class="note-source" href="${esc(n.source)}" target="_blank" rel="noopener noreferrer">Quelle öffnen ↗ · ${esc(n.source)}</a>`:''}
    <div class="detail-actions">
      <button class="button small" data-action="edit-note" data-id="${esc(n.id)}">Bearbeiten</button>
      ${!n.archived?`<button class="button small" data-action="analyze-local" data-id="${esc(n.id)}">Textauszug</button><button class="button small purple" data-action="analyze-prompt" data-id="${esc(n.id)}">✧ KI-Analyse</button>`:''}
      <button class="button small" data-action="archive" data-id="${esc(n.id)}">${n.archived?'Wiederherstellen':'Archivieren'}</button>
    </div>${analysisHTML(n)}${relatedHTML}`,'GEDANKE / NOTIZ');
}
function pathEditor(path=null, initial={}) {
  const p=path||{title:'',steps:[],...initial};
  showModal(path?'Lernpfad bearbeiten':'Woran möchtest du wachsen?',`<form id="path-form" data-id="${esc(path?.id||'')}" data-version="${path?.version||''}"><label class="form-field">Dein Lernziel<input name="title" required maxlength="200" value="${esc(p.title)}" placeholder="z. B. Mein erstes DJ-Set vorbereiten"></label><label class="form-field">Die nächsten Schritte<textarea name="steps" required maxlength="25000" placeholder="Ein Schritt pro Zeile">${esc(p.steps.map(s=>s.title).join('\n'))}</textarea><span class="field-hint">Ein Schritt pro Zeile · Bis zu 50 Schritte.</span></label><div class="form-footer"><span>Unveränderte Schritte behalten ihren Fortschritt.</span><button class="button primary" type="submit">Lernpfad speichern</button></div></form>`,'NEUGIER IN BEWEGUNG');
}
function settings() {
  showModal('Dein Wissen gehört dir.',`<p>Open Second Brain ist ein persönlicher Wissensraum auf deinem Computer. Notizen, Analysen und Lernpfade werden in einer lokalen SQLite-Datenbank gespeichert.</p><div class="info-box"><strong>${state.ai.enabled?'KI-Analyse ist eingerichtet.':'Der lokale Modus ist aktiv.'}</strong><p>${state.ai.enabled?`Modell: ${esc(state.ai.model)}. Jede Analyse wird einzeln gestartet.`:'Notizen, Themen, Graph und Lernpfade funktionieren ohne API-Schlüssel.'}</p></div><h3>Optionale KI-Analyse</h3><p>Setze beim Serverstart <code>OPENAI_API_KEY</code> und <code>OPENAI_MODEL</code>. Die Anleitung steht in der README. Der Schlüssel bleibt auf dem Server.</p><p>Bei einer KI-Analyse werden Titel, Inhalt und Quellenadresse der ausgewählten Notiz an OpenAI gesendet. Zwei aufeinanderfolgende Modellaufrufe übernehmen Analyse und Kritik. Dabei können API-Kosten entstehen.</p><h3>Backup und Import</h3><p>Der JSON-Export enthält auch dein Archiv und den Lernfortschritt. Beim Import werden bestehende Einträge bewahrt: identische IDs und Inhalte werden übersprungen, abweichende Inhalte als Kopie importiert. Markdown- und Textdateien lassen sich als Notiz öffnen.</p><div class="actions"><a class="button primary" href="/api/export" download>Backup exportieren</a><button class="button" data-action="import">Datei importieren</button></div><p class="hint">Lokale App für eine Person. Keine Anmeldung oder Synchronisierung; nicht für öffentliches Hosting vorgesehen.</p>`,'LOKAL & OFFEN');
}
async function action(button) {
  const a=button.dataset.action,id=button.dataset.id;
  switch(a) {
    case 'view':navigate(button.dataset.view);break;
    case 'new-note':noteEditor();break;
    case 'edit-note':noteEditor(getNote(id));break;
    case 'open-note':noteDetail(id);break;
    case 'close':closeModal();break;
    case 'tag':topic=button.dataset.tag;render();break;
    case 'graph-tag':view='notes';query='';$('#search').value='';topic=button.dataset.tag;render();break;
    case 'clear-filter':topic='';query='';$('#search').value='';render();break;
    case 'new-path':pathEditor();break;
    case 'edit-path':pathEditor(state.paths.find(p=>p.id===id));break;
    case 'path-from-note':{const n=getNote(id);pathEditor(null,{title:n.title,steps:n.analysis.next_steps.map(title=>({title,done:false}))});break;}
    case 'settings':settings();break;
    case 'import':$('#file-input').click();break;
    case 'retry':await reload();break;
    case 'demo':{const r=await api('/api/demo',{});await reload();notify(`${r.imported} Beispiele ergänzt.`);break;}
    case 'archive':{const n=getNote(id);await api(`/api/notes/${encodeURIComponent(id)}/archive`,{archived:!n.archived,version:n.version});modal.close();await reload();notify(n.archived?'Notiz wiederhergestellt.':'Notiz im Archiv aufbewahrt.');break;}
    case 'analyze-prompt':{
      if(!state.ai.enabled){settings();break;}
      const n=getNote(id);
      showModal('Diesen Gedanken weiterdenken?',`<p>Prüfe den Text und entferne vertrauliche Angaben. Nur die folgenden Felder werden an OpenAI gesendet; deine gespeicherte Notiz bleibt unverändert.</p><div id="ai-preview"><label class="form-field">Titel für die KI<input id="ai-title" maxlength="200" value="${esc(n.title)}"></label><label class="form-field">Text für die KI<textarea id="ai-content" maxlength="30000">${esc(n.content)}</textarea></label><label class="form-field">Quelle für die KI (optional)<input id="ai-source" type="url" maxlength="2000" value="${esc(n.source)}"></label></div><p class="hint">Zwei Modellaufrufe mit jeweils maximal 2.400 Ausgabetokens; API-Kosten sind möglich. Die Analyse ersetzt keine Faktenprüfung. Modell: ${esc(state.ai.model)}</p><div class="actions"><button class="button primary" data-action="analyze-ai" data-id="${esc(id)}">An OpenAI senden & analysieren</button><button class="button" data-action="open-note" data-id="${esc(id)}">Zurück</button></div>`,'OPTIONALE KI-ANALYSE');break;
    }
    case 'analyze-local':case 'analyze-ai':{
      const revision=modalRevision;
      const n=getNote(id);button.textContent=a==='analyze-ai'?'Analyse und Kritik laufen …':'Text wird ausgewertet …';
      const payload={mode:a==='analyze-ai'?'openai':'local',consent:a==='analyze-ai',version:n.version};
      if(a==='analyze-ai')payload.input={title:$('#ai-title').value,content:$('#ai-content').value,source:$('#ai-source').value};
      await api(`/api/notes/${encodeURIComponent(id)}/analyze`,payload);
      await reload();
      // An analysis may finish after the user has opened another editor.
      if(modal.open && modalRevision===revision)noteDetail(id);
      notify('Analyse gespeichert.');break;
    }
  }
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-action]');if(!button||button.disabled)return;
  const original=button.innerHTML;button.disabled=true;
  try{await action(button);}catch(error){if(modal.open)$('#form-error').textContent=error.message;else notify(error.message,true);}
  finally{button.disabled=false;if(button.isConnected)button.innerHTML=original;}
});
document.addEventListener('keydown',event=>{
  if((event.metaKey||event.ctrlKey)&&event.key==='k'){event.preventDefault();if(!modal.open)$('#search').focus();}
  if(event.target.matches('g[data-action]')&&['Enter',' '].includes(event.key)){event.preventDefault();event.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));}
});
$('#search').addEventListener('input',event=>{query=event.target.value;if(view!=='archive')view='notes';topic='';render();});
modal.addEventListener('cancel',event=>{event.preventDefault();closeModal();});
modal.addEventListener('input',event=>{if(event.target.closest('form'))dirty=true;});
window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});
document.addEventListener('submit',async event=>{
  const form=event.target;if(!['note-form','path-form'].includes(form.id))return;event.preventDefault();
  const submit=form.querySelector('[type=submit]');if(submit.disabled)return;submit.disabled=true;
  const data=new FormData(form),id=form.dataset.id;$('#form-error').textContent='';
  try{
    let payload,url;
    if(form.id==='note-form'){
      payload={title:data.get('title'),content:data.get('content'),source:data.get('source'),tags:data.get('tags').split(',').map(t=>t.trim()).filter(Boolean)};
      url='/api/notes';
    }else{
      const previous=state.paths.find(p=>p.id===id);
      payload={title:data.get('title'),steps:data.get('steps').split('\n').map(s=>s.trim()).filter(Boolean).map(title=>({title,done:previous?.steps.find(s=>s.title===title)?.done||false}))};
      url='/api/paths';
    }
    if(id)payload.version=Number(form.dataset.version);
    const saved=await api(id?url+'/'+encodeURIComponent(id):url,payload,id?'PUT':'POST');
    const current=modal.open && form.isConnected;
    if(current){dirty=false;modal.close();}
    await reload();
    if(current){if(form.id==='note-form')noteDetail(saved.id);else navigate('paths');}
    notify('Gespeichert.');
  }catch(error){$('#form-error').textContent=error.message;}
  finally{submit.disabled=false;}
});
document.addEventListener('change',async event=>{
  const input=event.target;if(!input.matches('[data-path]'))return;input.disabled=true;
  const p=state.paths.find(p=>p.id===input.dataset.path);
  const steps=p.steps.map((step,i)=>({...step,done:i===Number(input.dataset.step)?input.checked:step.done}));
  try{await api('/api/paths/'+encodeURIComponent(p.id),{title:p.title,steps,version:p.version},'PUT');await reload();}
  catch(error){input.checked=!input.checked;notify(error.message,true);}
  finally{input.disabled=false;}
});
$('#file-input').addEventListener('change',async event=>{
  const file=event.target.files[0];event.target.value='';if(!file)return;
  try{
    if(file.size>10*1024*1024)throw new Error('Bitte eine Datei mit höchstens 10 MB wählen.');
    const content=await file.text();
    if(/\.json$/i.test(file.name)){
      let payload;try{payload=JSON.parse(content);}catch{throw new Error('Die Datei enthält kein gültiges JSON.');}
      const result=await api('/api/import',payload);dirty=false;modal.close();await reload();
      notify(`${result.imported} Einträge importiert, ${result.skipped} unveränderte übersprungen.`);
    }else if(/\.(md|txt)$/i.test(file.name)){
      if(content.length>100000)throw new Error('Eine Notiz darf höchstens 100.000 Zeichen enthalten.');
      noteEditor(null,{title:file.name.replace(/\.[^.]+$/,''),content});dirty=true;
    }else throw new Error('Bitte JSON, Markdown (.md) oder Text (.txt) wählen.');
  }catch(error){notify(error.message,true);}
});
reload().catch(error=>{$('#content').innerHTML=empty('Kurz die Verbindung prüfen.',esc(error.message),'<button class="button primary" data-action="retry">Erneut versuchen</button>');});

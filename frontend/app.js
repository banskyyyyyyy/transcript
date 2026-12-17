const $ = id => document.getElementById(id);
const items = [];
let cur = null;

// ---------- Utilitas ----------
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const stamp = v => {
  const s = Math.floor(v), h = Math.floor(s / 3600), p = n => String(n).padStart(2, '0');
  return (h ? h + ':' : '') + p(Math.floor(s % 3600 / 60)) + ':' + p(s % 60);
};
const nameOf = (it, who) => it.names[who] || who;

// ---------- Antrean file ----------
function add(files) {
  for (const file of files) {
    const it = { file, url: URL.createObjectURL(file), id: null, sent: false, status: 'Siap diproses', progress: 0, done: false, blocks: [], names: {} };
    items.push(it);
    if (!cur) select(it);
  }
  list();
}

function list() {
  const box = $('queue');
  box.hidden = !items.length;
  box.replaceChildren(...items.map(it => {
    const row = el('div', 'item' + (it === cur ? ' on' : ''));
    const info = el('div'), del = el('button', '', 'âœ•');
    info.append(el('b', '', it.file.name), el('small', '', it.status + (it.sent && !it.done ? ' Â· ' + it.progress + '%' : '')));
    if (it.sent && !it.done) {
      const bar = el('progress');
      bar.max = 100;
      bar.value = it.progress;
      info.append(bar);
    }
    del.title = 'Hapus';
    del.onclick = e => { e.stopPropagation(); remove(it); };
    row.onclick = () => select(it);
    row.append(info, del);
    return row;
  }));
  $('start').disabled = !items.some(i => !i.sent);
}

function remove(it) {
  if (!confirm('Hapus ' + it.file.name + ' beserta transkripnya?')) return;
  if (it.id) fetch('/job/' + it.id, { method: 'DELETE' });
  items.splice(items.indexOf(it), 1);
  URL.revokeObjectURL(it.url);
  if (cur === it) select(items[0] || null);
  list();
}

function select(it) {
  cur = it;
  $('empty').hidden = !!it;
  $('detail').hidden = !it;
  $('blocks').replaceChildren();
  $('search').value = '';
  if (it) {
    $('title').textContent = it.file.name;
    $('player').src = it.url;
    $('player').className = it.file.type.startsWith('video') ? 'vid' : '';
    show();
  } else {
    $('player').removeAttribute('src');
  }
  list();
}

// ---------- Tampilan transkrip ----------
function newRow(it, i) {
  const row = el('div', 'blk'), time = el('button', 't'), body = el('div'), who = el('b'), text = el('p');
  time.onclick = () => { $('player').currentTime = it.blocks[i][0]; $('player').play(); };
  text.oninput = () => { it.blocks[i][1] = text.textContent; };
  body.append(who, text);
  row.append(time, body);
  return row;
}

function show() {
  const it = cur, box = $('blocks'), q = $('search').value.toLowerCase();
  $('state').textContent = it.done && !it.blocks.length && it.status === 'Selesai'
    ? 'Tidak ada suara ucapan yang terdeteksi'
    : it.done ? it.status + '. Klik teks untuk mengoreksi.' : it.status;
  it.blocks.forEach((b, i) => {
    const row = box.children[i] || box.appendChild(newRow(it, i));
    const [time, body] = row.children, [who, text] = body.children;
    time.textContent = stamp(b[0]);
    who.textContent = nameOf(it, b[2]);
    if (text.textContent !== b[1]) text.textContent = b[1];
    text.contentEditable = it.done;
    row.hidden = !!q && !(b[1] + ' ' + nameOf(it, b[2])).toLowerCase().includes(q);
  });
  people();
  $('copy').disabled = $('save').disabled = !it.blocks.length;
}

function people() {
  const chars = {};
  cur.blocks.forEach(b => { if (b[2]) chars[b[2]] = (chars[b[2]] || 0) + b[1].length; });
  const total = Object.values(chars).reduce((a, b) => a + b, 0);
  $('people').replaceChildren(...Object.keys(chars).map(who => {
    const chip = el('button', 'chip', nameOf(cur, who) + ' Â· ' + Math.round(chars[who] / total * 100) + '% teks âœŽ');
    chip.onclick = () => {
      const n = prompt('Nama pembicara', nameOf(cur, who));
      if (n && n.trim()) { cur.names[who] = n.trim(); show(); }
    };
    return chip;
  }));
}

// ---------- Proses di server ----------
async function start() {
  const settings = { language: $('language').value, model: $('model').value, diarize: $('diarize').checked ? '1' : '0', speakers: $('speakers').value };
  const batch = items.filter(i => !i.sent);
  batch.forEach(i => { i.sent = true; i.status = 'Menunggu diunggah'; });
  list();
  for (const it of batch) {
    if (!items.includes(it)) continue;
    it.status = 'Mengunggah';
    list();
    const data = new FormData();
    data.append('file', it.file);
    for (const k in settings) data.append(k, settings[k]);
    try {
      const res = await (await fetch('/upload', { method: 'POST', body: data })).json();
      if (res.error) throw new Error(res.error);
      it.id = res.id;
      it.status = 'Menunggu antrean';
      if (!items.includes(it)) fetch('/job/' + it.id, { method: 'DELETE' });
    } catch (e) {
      it.done = true;
      it.status = 'Gagal mengunggah: ' + e.message;
    }
    list();
    if (it === cur) show();
  }
}

async function poll() {
  for (const it of items.filter(i => i.id && !i.done)) {
    try {
      const from = Math.max(0, it.blocks.length - 1);
      const job = await (await fetch('/status/' + it.id + '?from=' + from)).json();
      if (job.error) {
        it.done = true;
        it.status = 'Gagal: ' + job.error;
      } else {
        it.blocks.splice(from, job.segments.length, ...job.segments);
        it.status = job.status;
        it.progress = job.progress;
        it.done = job.done;
      }
    } catch (e) {
      it.status = 'Koneksi ke server terputus';
    }
    list();
    if (it === cur) show();
  }
  setTimeout(poll, 1500);
}

// ---------- Ekspor ----------
const exportBlocks = () => cur.blocks.map(b => ({
  head: [nameOf(cur, b[2]), $('times').checked ? stamp(b[0]) : ''].filter(Boolean).join(' - '),
  text: b[1],
}));

async function copyText() {
  await navigator.clipboard.writeText(exportBlocks().map(b => (b.head ? b.head + '\n' : '') + b.text).join('\n\n'));
  $('copy').textContent = 'Tersalin';
  setTimeout(() => { $('copy').textContent = 'Salin'; }, 1500);
}

async function saveDocx() {
  const title = cur.file.name.replace(/\.[^.]+$/, '');
  const res = await fetch('/docx', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, blocks: exportBlocks() }) });
  const a = el('a');
  a.href = URL.createObjectURL(await res.blob());
  a.download = title + '-transkrip.docx';
  a.click();
}

// ---------- Event ----------
$('file').onchange = e => { add(e.target.files); e.target.value = ''; };
['dragover', 'dragleave', 'drop'].forEach(type => $('drop').addEventListener(type, e => {
  e.preventDefault();
  $('drop').classList.toggle('over', type === 'dragover');
  if (type === 'drop') add(e.dataTransfer.files);
}));
$('diarize').onchange = () => { $('spk').hidden = !$('diarize').checked; };
$('search').oninput = () => show();
$('player').ontimeupdate = () => {
  if (!cur) return;
  let now = -1;
  cur.blocks.forEach((b, i) => { if (b[0] <= $('player').currentTime) now = i; });
  [...$('blocks').children].forEach((row, i) => row.classList.toggle('now', i === now));
};
$('start').onclick = start;
$('copy').onclick = copyText;
$('save').onclick = saveDocx;
window.onbeforeunload = e => { if (items.length) e.preventDefault(); };

poll();

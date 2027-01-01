// Angka di sini sama dengan hasil API STOQ untuk kiriman contoh KIR-002.
const STEPS = [
  {
    title: 'Toko meminta barang',
    text: 'Keripik singkong di Toko Melati tinggal 4 bungkus. Toko meminta 10 bungkus lagi lewat aplikasi.',
    img: '1-minta', alt: 'Form permintaan barang: Keripik Singkong Original, 10 unit',
    at: 'gudang', notes: ['Siap kirim', 'Kosong', 'Hampir habis'],
  },
  {
    title: 'AI menyarankan kirim 16',
    text: 'Stok penuh di toko ini 20 bungkus. Karena masih ada 4, AI menyarankan kirim 16 sekaligus.',
    img: '2-rencana', alt: 'Rencana AI-001: 10 unit ke Toko Anggrek dan 16 unit ke Toko Melati',
    at: 'gudang', notes: ['Siap kirim', 'Kosong', 'Hampir habis'],
  },
  {
    title: 'Supervisor menyetujui',
    text: 'Supervisor memeriksa saran itu, lalu menyetujuinya. Gudang menyisihkan 16 bungkus khusus untuk Toko Melati.',
    img: '3-setuju', alt: 'Layar keputusan Supervisor: setujui rencana, minta AI susun ulang, atau tolak rencana',
    at: 'gudang', hold: true, notes: ['16 disisihkan', 'Kosong', 'Hampir habis'],
  },
  {
    title: 'Sales mengantar barang',
    text: 'Sekarang 16 bungkus itu tercatat dibawa Sales, jadi jelas siapa yang memegang barangnya.',
    img: '4-antar', alt: 'Daftar penugasan Sales: pengiriman ke Toko Anggrek dan Toko Melati',
    at: 'sales', notes: ['Siap kirim', 'Diantar', 'Hampir habis'],
  },
  {
    title: 'Toko menerima barang',
    text: 'Toko menghitung barang yang datang, lalu menekan konfirmasi. Stok keripik singkong kembali penuh, 20 bungkus.',
    img: '5-terima', alt: 'Daftar stok Toko Melati: Keripik Singkong Original 20 unit, stok cukup',
    at: 'toko', notes: ['Siap kirim', 'Selesai', 'Stok penuh'],
  },
];
const MOVING = 16;
// fixed: unit yang tidak ikut berpindah; kotak setelahnya adalah tempat 16 unit itu.
const LANES = { gudang: { size: 50, fixed: 34 }, sales: { size: 16, fixed: 0 }, toko: { size: 20, fixed: 4 } };

const $ = (id) => document.getElementById(id);
const buttons = [...document.querySelectorAll('#langkah button')];
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let current = 0;

for (const [name, { size }] of Object.entries(LANES)) {
  $(name).append(...Array.from({ length: size }, () => document.createElement('i')));
}

const slots = (name) => [...$(name).children].slice(LANES[name].fixed);

function paint(step) {
  Object.entries(LANES).forEach(([name, { fixed }], index) => {
    const here = step.at === name;
    [...$(name).children].forEach((cell, i) => {
      cell.className = i < fixed ? 'on' : here ? (step.hold ? 'hold' : 'move') : '';
    });
    $('n-' + name).textContent = fixed + (here ? MOVING : 0);
    $('t-' + name).textContent = step.notes[index];
  });
}

function show(next) {
  const from = STEPS[current].at;
  const step = STEPS[next];
  const before = slots(from).map((cell) => cell.getBoundingClientRect());
  current = next;
  paint(step);
  if (step.at !== from && !calm.matches) {
    slots(step.at).forEach((cell, i) => {
      const to = cell.getBoundingClientRect();
      cell.animate(
        [{ transform: `translate(${before[i].x - to.x}px, ${before[i].y - to.y}px)` }, { transform: 'none' }],
        { duration: 650, delay: i * 28, easing: 'cubic-bezier(.3,.7,.2,1)', fill: 'backwards' },
      );
    });
  }
  buttons.forEach((button, i) => {
    button.classList.toggle('done', i < next);
    if (i === next) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  });
  $('cerita-judul').textContent = step.title;
  $('cerita-isi').textContent = step.text;
  $('layar').src = `/assets/img/${step.img}.webp`;
  $('layar').alt = step.alt;
  $('lanjut').textContent = next === STEPS.length - 1 ? 'Ulangi dari awal' : `Lanjut ke langkah ${next + 2}`;
}

buttons.forEach((button, i) => button.addEventListener('click', () => show(i)));
$('lanjut').addEventListener('click', () => show((current + 1) % STEPS.length));
paint(STEPS[0]);
// Gambar berikutnya dimuat saat bagian ini mulai terlihat, supaya tidak berkedip saat ditekan.
new IntersectionObserver((entries, observer) => {
  if (!entries.some((entry) => entry.isIntersecting)) return;
  observer.disconnect();
  STEPS.forEach((step) => { new Image().src = `/assets/img/${step.img}.webp`; });
}, { rootMargin: '300px' }).observe($('kiriman'));

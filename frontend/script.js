'use strict';

const $ = (id) => document.getElementById(id);

// Builds an element. Text is always set as text, never as HTML, so names typed
// by users can't inject markup.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

async function api(path, { method = 'GET', body, headers = {} } = {}) {
  let response;
  try {
    response = await fetch('/api' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json', ...headers } : headers,
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error((data && data.error) || 'Something went wrong. Try again.');
    error.status = response.status;
    throw error;
  }
  return data;
}

// ---------- Navigation ----------
document.querySelector('.nav-toggle')?.addEventListener('click', () => {
  document.querySelector('.nav').classList.toggle('open');
});

// ---------- City list and GPS ----------
if ($('cityList')) {
  api('/cities').then((cities) => {
    $('cityList').append(...cities.map((c) => el('option', { value: c })));
  }).catch(() => {});
}

let gps = null; // {lat, lon} once the person shares their position

document.querySelectorAll('[data-gps]').forEach((button) => {
  const input = $(button.dataset.gps);
  input.addEventListener('input', () => { gps = null; });
  button.addEventListener('click', () => {
    if (!navigator.geolocation) {
      button.textContent = 'GPS not supported';
      return;
    }
    button.textContent = 'Locating…';
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      // Two decimals is about 1 km: enough to rank donors without storing a home address.
      gps = { lat: +coords.latitude.toFixed(2), lon: +coords.longitude.toFixed(2) };
      input.value = 'My location';
      button.textContent = 'Use GPS';
    }, () => { button.textContent = 'GPS blocked: type a city'; });
  });
});

const place = (inputId) => gps || { city: $(inputId).value };

// ---------- Find blood ----------
if ($('searchForm')) {
  const urgency = $('urgency');
  const showMode = () => {
    $('emergencyMode').style.display = urgency.value === 'critical' ? 'block' : 'none';
  };
  if (new URLSearchParams(location.search).get('urgency') === 'critical') urgency.value = 'critical';
  urgency.addEventListener('change', showMode);
  showMode();

  let lastSearch = null;
  let chosen = null;

  $('searchForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = { bloodGroup: $('bloodGroup').value, urgency: urgency.value, ...place('location') };
    $('searchError').textContent = '';
    $('resultsSummary').textContent = '';
    $('resultsEmpty').classList.add('hidden');
    $('resultsGrid').classList.add('hidden');
    $('resultsLoading').classList.add('active');
    try {
      const result = await api('/search', { method: 'POST', body: query });
      lastSearch = query;
      showDonors(result);
    } catch (error) {
      $('searchError').textContent = error.message;
    } finally {
      $('resultsLoading').classList.remove('active');
    }
  });

  function showDonors({ donors, total, radiusKm, place: city, compatibleGroups }) {
    const area = `within ${radiusKm} km of ${gps ? 'you' : city}`;
    if (!total) {
      $('resultsEmpty').textContent =
        `No donors who can donate now ${area}. Try a lower urgency to search a wider area.`;
      $('resultsEmpty').classList.remove('hidden');
      return;
    }
    const shown = donors.length < total ? ` Showing the top ${donors.length}.` : '';
    $('resultsSummary').textContent =
      `${total} donor${total === 1 ? '' : 's'} ${area}. Compatible groups: ${compatibleGroups.join(', ')}.${shown}`;
    $('resultsGrid').replaceChildren(...donors.map(donorCard));
    $('resultsGrid').classList.remove('hidden');
  }

  function donorCard(d, index) {
    const badge = (text, kind) => el('span', { className: `donor-badge ${kind}`, textContent: text });
    const past = d.donations
      ? `${d.donations} donation${d.donations === 1 ? '' : 's'}, last ${Math.round(d.daysSinceDonation / 30.44)} months ago`
      : 'First-time donor';
    const button = el('button', {
      className: 'btn btn-primary',
      textContent: d.isDemo ? "Demo profile: can't be contacted" : 'Request to donate',
      disabled: d.isDemo,
    });
    button.addEventListener('click', () => {
      chosen = d;
      $('requestDonor').textContent = d.name;
      $('requestError').textContent = '';
      $('requestDialog').showModal();
    });
    return el('div', { className: 'donor-card' + (index === 0 ? ' highlighted' : '') },
      el('div', { className: 'donor-blood', textContent: d.bloodGroup }),
      el('div', { className: 'donor-info' },
        el('h3', { textContent: d.name }),
        el('p', { textContent: `${d.city}, ${d.distanceKm} km away. ${past}.` }),
        el('div', { className: 'donor-meta' },
          index === 0 ? badge('Best match', 'donor-badge-best') : null,
          badge(d.exactMatch ? 'Same group' : 'Compatible', d.exactMatch ? 'donor-badge-available' : 'donor-badge-unavailable')),
        el('div', { className: 'donor-action' }, button)),
      el('div', { className: 'donor-match' },
        el('div', { className: 'donor-match-score', textContent: d.score }),
        el('div', { className: 'donor-match-label', textContent: 'match out of 100' })));
  }

  $('requestCancel').addEventListener('click', () => $('requestDialog').close());
  $('requestForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const { token } = await api('/requests', {
        method: 'POST',
        body: {
          donorId: chosen.id,
          name: $('requesterName').value,
          phone: $('requesterPhone').value,
          hospital: $('hospital').value,
          bloodGroup: lastSearch.bloodGroup,
          urgency: lastSearch.urgency,
        },
      });
      localStorage.setItem('requests', JSON.stringify([token, ...savedRequests()]));
      $('requestDialog').close();
      await showMyRequests();
      $('myRequests').scrollIntoView();
    } catch (error) {
      $('requestError').textContent = error.message;
    }
  });

  function savedRequests() {
    return JSON.parse(localStorage.getItem('requests') || '[]');
  }

  async function showMyRequests() {
    const found = await Promise.all(savedRequests().map((token) =>
      api('/requests/mine', { headers: { 'X-Request-Token': token } }).catch(() => null)));
    const rows = found.filter(Boolean);
    $('myRequests').hidden = !rows.length;
    $('myRequestsList').replaceChildren(...rows.map((r) => el('div', { className: 'request-card' },
      el('strong', { textContent: `${r.bloodGroup} from ${r.donor}` }),
      r.phone
        ? el('a', { className: 'btn btn-primary', href: `tel:${r.phone}`, textContent: `Call ${r.phone}` })
        : el('span', { textContent: r.status === 'declined' ? 'Declined' : 'Waiting for an answer' }))));
  }
  showMyRequests();
}

// ---------- Register ----------
if ($('registerForm')) {
  const donations = $('donations');
  const showHistory = () => {
    const past = Number(donations.value) > 0;
    $('historyFields').hidden = !past;
    $('monthsSinceLast').required = past;
    $('monthsSinceFirst').required = past;
  };
  donations.addEventListener('input', showHistory);
  showHistory();

  $('registerForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('registerError').textContent = '';
    try {
      const donor = await api('/donors', {
        method: 'POST',
        body: {
          name: $('name').value,
          age: $('age').value,
          gender: $('gender').value,
          bloodGroup: $('bloodGroup').value,
          phone: $('contact').value,
          donations: donations.value,
          monthsSinceLast: $('monthsSinceLast').value,
          monthsSinceFirst: $('monthsSinceFirst').value,
          ...place('location'),
        },
      });
      localStorage.setItem('donorKey', donor.token);
      $('registerForm').hidden = true;
      $('registerDone').hidden = false;
      $('registerDone').replaceChildren(
        el('h2', { className: 'section-title', textContent: `Thank you, ${donor.name}` }),
        el('p', {
          textContent: donor.eligibleNow
            ? `You'll now appear in searches near ${donor.city}.`
            : "You'll appear in searches once enough time has passed since your last donation.",
        }),
        el('p', { textContent: 'Save this donor key. You need it to open your page on another device:' }),
        el('code', { textContent: donor.token }),
        el('p', {}, el('a', { className: 'btn btn-primary', href: 'donor.html', textContent: 'Open my donor page' })));
    } catch (error) {
      $('registerError').textContent = error.message;
    }
  });
}

// ---------- My donor page ----------
if ($('donorPanel')) {
  const auth = () => ({ 'X-Donor-Token': localStorage.getItem('donorKey') || '' });

  function askForKey(message = '') {
    $('donorPanel').hidden = true;
    $('keyForm').hidden = false;
    $('keyError').textContent = message;
  }

  async function load() {
    if (!localStorage.getItem('donorKey')) return askForKey();
    try {
      const me = await api('/me', { headers: auth() });
      $('keyForm').hidden = true;
      $('donorPanel').hidden = false;
      const state = !me.available ? "You're paused, so you don't appear in searches."
        : me.eligibleNow ? "You're visible in searches."
          : "It's too soon since your last donation, so you don't appear in searches yet.";
      $('donorSummary').textContent = `${me.name}, ${me.bloodGroup}, ${me.city}. ${state}`;
      $('availabilityBtn').textContent = me.available ? 'Pause my profile' : 'Make me available';
      $('availabilityBtn').onclick = () => act('/me', 'PATCH', { available: !me.available });
      $('donorRequests').replaceChildren(...(me.requests.length
        ? me.requests.map(requestCard)
        : [el('p', { textContent: 'No requests yet.' })]));
    } catch (error) {
      if (error.status === 401) {
        localStorage.removeItem('donorKey');
        askForKey(error.message);
      } else {
        askForKey(error.message);
      }
    }
  }

  async function act(path, method, body) {
    try {
      await api(path, { method, body, headers: auth() });
    } catch (error) {
      alert(error.message);
    }
    return load();
  }

  function requestCard(r) {
    const reply = (status, text, style) => {
      const button = el('button', { className: `btn ${style}`, textContent: text });
      button.addEventListener('click', () => act(`/me/requests/${r.id}`, 'POST', { status }));
      return button;
    };
    const where = r.hospital ? ` at ${r.hospital}` : '';
    return el('div', { className: 'request-card' },
      el('strong', { textContent: `${r.name} needs ${r.bloodGroup}${where} (${r.urgency})` }),
      r.status === 'pending'
        ? el('div', { className: 'dialog-actions' },
          reply('declined', 'Decline', 'btn-outline'), reply('accepted', 'Accept and share my number', 'btn-primary'))
        : r.phone
          ? el('a', { className: 'btn btn-primary', href: `tel:${r.phone}`, textContent: `Call ${r.phone}` })
          : el('span', { textContent: 'Declined' }));
  }

  $('keyForm').addEventListener('submit', (e) => {
    e.preventDefault();
    localStorage.setItem('donorKey', $('donorKey').value.trim());
    load();
  });
  $('signOutBtn').addEventListener('click', () => {
    localStorage.removeItem('donorKey');
    askForKey();
  });
  $('deleteBtn').addEventListener('click', async () => {
    if (confirm("Delete your donor profile and its requests? This can't be undone.")) {
      await act('/me', 'DELETE');
    }
  });
  load();
}

// ---------- Live numbers ----------
if (document.querySelector('[data-stat]')) {
  api('/stats').then((stats) => {
    document.querySelectorAll('[data-stat]').forEach((node) => {
      node.textContent = stats[node.dataset.stat].toLocaleString();
    });
    if ($('chartGroup')) {
      drawBars($('chartGroup'), stats.byGroup);
      drawBars($('chartCity'), stats.byCity);
    }
  }).catch(() => {});
}

function drawBars(box, counts) {
  const max = Math.max(1, ...Object.values(counts));
  box.replaceChildren(...Object.entries(counts).map(([label, n]) => {
    const fill = el('span', { className: 'bar-fill' });
    fill.style.width = `${(100 * n) / max}%`;
    return el('div', { className: 'bar-row' },
      el('span', { textContent: label }),
      el('span', { className: 'bar-track' }, fill),
      el('span', { textContent: n }));
  }));
}

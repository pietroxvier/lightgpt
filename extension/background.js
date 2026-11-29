'use strict';

function toNetscapeCookies(cookies) {
  const lines = ['# Netscape HTTP Cookie File'];
  for (const c of cookies) {
    const domain = c.domain.startsWith('.') ? c.domain : (c.hostOnly ? c.domain : '.' + c.domain);
    const includeSubdomains = domain.startsWith('.') ? 'TRUE' : 'FALSE';
    const path = c.path || '/';
    const secure = c.secure ? 'TRUE' : 'FALSE';
    const expiry = c.expirationDate ? Math.floor(c.expirationDate) : 0;
    const prefix = c.httpOnly ? '#HttpOnly_' : '';
    lines.push(`${prefix}${domain}\t${includeSubdomains}\t${path}\t${secure}\t${expiry}\t${c.name}\t${c.value}`);
  }
  return lines.join('\n');
}

async function captureCurrentAccount() {
  const sessResp = await fetch('https://chatgpt.com/api/auth/session', {
    method: 'GET',
    credentials: 'include',
    headers: { 'Accept': 'application/json' }
  });
  if (!sessResp.ok) {
    throw new Error(`Falha ao ler /api/auth/session (HTTP ${sessResp.status})`);
  }
  const session = await sessResp.json();
  if (!session || !session.accessToken) {
    throw new Error('Nenhuma sessão logada encontrada em chatgpt.com');
  }

  const c1 = await chrome.cookies.getAll({ domain: 'chatgpt.com' });
  const c2 = await chrome.cookies.getAll({ domain: 'openai.com' });
  const seen = new Set();
  const allCookies = [];
  for (const c of [...c1, ...c2]) {
    const key = `${c.domain}|${c.path}|${c.name}`;
    if (!seen.has(key)) {
      seen.add(key);
      allCookies.push(c);
    }
  }

  const identity = (session.user && (session.user.email || session.user.id)) ||
                   (session.account && session.account.id) ||
                   `account_${Date.now()}`;

  const block = [
    '<<<',
    'netscape cookies:',
    toNetscapeCookies(allCookies),
    '',
    'from https://chatgpt.com/api/auth/session:',
    JSON.stringify(session),
    '>>>'
  ].join('\n');

  const stored = await chrome.storage.local.get({ accountsMap: {} });
  const accountsMap = stored.accountsMap || {};
  accountsMap[identity] = block;
  await chrome.storage.local.set({ accountsMap });
  return { identity, total: Object.keys(accountsMap).length, accountsMap };
}

function formatAccountsTxt(accountsMap) {
  const entries = Object.entries(accountsMap || {});
  return entries.map(([id, block], idx) => `account ${idx + 1} (${id}):\n${block}`).join('\n\n') + '\n';
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.type === 'CAPTURE_ACCOUNT') {
    captureCurrentAccount()
      .then(res => sendResponse({ ok: true, ...res, text: formatAccountsTxt(res.accountsMap) }))
      .catch(err => sendResponse({ ok: false, error: err.message || String(err) }));
    return true;
  }
  if (msg && msg.type === 'GET_ACCOUNTS_TXT') {
    chrome.storage.local.get({ accountsMap: {} }).then(stored => {
      const map = stored.accountsMap || {};
      sendResponse({
        ok: true,
        total: Object.keys(map).length,
        identities: Object.keys(map),
        text: formatAccountsTxt(map)
      });
    });
    return true;
  }
  if (msg && msg.type === 'CLEAR_ACCOUNTS') {
    chrome.storage.local.set({ accountsMap: {} }).then(() => {
      sendResponse({ ok: true, total: 0, text: '' });
    });
    return true;
  }
});

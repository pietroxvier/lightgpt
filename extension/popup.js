'use strict';

const statusEl = document.getElementById('status');

function setStatus(text) {
  statusEl.textContent = text;
}

function sendMsg(payload) {
  return new Promise(resolve => chrome.runtime.sendMessage(payload, resolve));
}

async function refreshStatus() {
  const res = await sendMsg({ type: 'GET_ACCOUNTS_TXT' });
  if (res && res.ok) {
    setStatus(`Contas salvas: ${res.total}${res.identities?.length ? ' (' + res.identities.join(', ') + ')' : ''}`);
  }
}

document.getElementById('addAccountBtn').addEventListener('click', async () => {
  setStatus('Capturando sessão e cookies do ChatGPT...');
  const res = await sendMsg({ type: 'CAPTURE_ACCOUNT' });
  if (!res || !res.ok) {
    setStatus('Erro: ' + (res?.error || 'Falha desconhecida'));
    return;
  }
  setStatus(`Conta capturada: ${res.identity} (Total: ${res.total})`);
});

document.getElementById('downloadBtn').addEventListener('click', async () => {
  let res = await sendMsg({ type: 'GET_ACCOUNTS_TXT' });
  if (!res?.total) {
    res = await sendMsg({ type: 'CAPTURE_ACCOUNT' });
    if (!res?.ok) {
      setStatus('Erro: ' + (res?.error || 'Sem contas para baixar'));
      return;
    }
  }
  const blob = new Blob([res.text], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  await chrome.downloads.download({
    url,
    filename: 'accounts.txt',
    conflictAction: 'overwrite',
    saveAs: false
  });
  setStatus(`accounts.txt baixado com ${res.total} conta(s)!`);
});

document.getElementById('copyBtn').addEventListener('click', async () => {
  let res = await sendMsg({ type: 'GET_ACCOUNTS_TXT' });
  if (!res?.total) {
    res = await sendMsg({ type: 'CAPTURE_ACCOUNT' });
    if (!res?.ok) {
      setStatus('Erro: ' + (res?.error || 'Sem contas para copiar'));
      return;
    }
  }
  await navigator.clipboard.writeText(res.text);
  setStatus(`Copiado para a área de transferência (${res.total} conta(s))!`);
});

document.getElementById('clearBtn').addEventListener('click', async () => {
  await sendMsg({ type: 'CLEAR_ACCOUNTS' });
  setStatus('Lista de contas limpa.');
});

refreshStatus();

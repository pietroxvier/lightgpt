'use strict';
// Content script helper for chatgpt.com session synchronization
window.addEventListener('message', event => {
  if (event.source !== window || !event.data || event.data.source !== 'lightgpt-exporter') return;
  if (event.data.action === 'CAPTURE_ACCOUNT') {
    chrome.runtime.sendMessage({ type: 'CAPTURE_ACCOUNT' }, response => {
      window.postMessage({ source: 'lightgpt-exporter-reply', response }, '*');
    });
  }
});

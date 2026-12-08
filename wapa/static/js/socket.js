// Thin reconnecting-WebSocket wrapper (spec §7).
// Exponential backoff 250 ms -> 4 s, jittered. Keep-alive ping every 20 s.
export function connect({ onOpen, onMessage, onClose } = {}) {
  let ws = null;
  let delay = 250;
  let closed = false;
  let pinger = null;

  function url() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${location.host}/ws`;
  }

  function open() {
    ws = new WebSocket(url());
    ws.onopen = () => {
      delay = 250;
      clearInterval(pinger);
      pinger = setInterval(() => api.send({ t: "ping" }), 20000);
      onOpen && onOpen(api);
    };
    ws.onmessage = (e) => {
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }
      onMessage && onMessage(msg);
    };
    ws.onclose = () => {
      clearInterval(pinger);
      onClose && onClose();
      if (closed) return;
      const wait = Math.min(4000, delay) + Math.random() * 200;
      delay = Math.min(4000, delay * 2);
      setTimeout(open, wait);
    };
    ws.onerror = () => { try { ws.close(); } catch {} };
  }

  const api = {
    send(obj) {
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
    },
    close() { closed = true; try { ws && ws.close(); } catch {} },
  };

  open();
  return api;
}

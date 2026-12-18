export function connectLiveReload(): void {
  const socket = new WebSocket(
    "ws://127.0.0.1:35729",
  );

  let heartbeat: ReturnType<typeof setInterval>;

  socket.onopen = () => {
    console.log("[reload] Connected");

    heartbeat = setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send("ping");
      }
    }, 20_000);
  };

  socket.onmessage = (event) => {
    if (event.data === "reload") {
      console.log("[reload] Reloading extension");
      chrome.runtime.reload();
    }
  };

  socket.onclose = () => {
    clearInterval(heartbeat);

    setTimeout(connectLiveReload, 1000);
  };

  socket.onerror = () => {
    socket.close();
  };
}
const clients = new Set<WebSocket>();

export function startLiveReloadServer() {
  return Deno.serve({
    hostname: "127.0.0.1",
    port: 35729,
  }, (request) => {
    if (request.headers.get("upgrade") !== "websocket") {
      return new Response("Live reload server");
    }

    const origin = request.headers.get("origin");

    if (!origin?.startsWith("chrome-extension://")) {
      return new Response("Forbidden", { status: 403 });
    }

    const { socket, response } =
      Deno.upgradeWebSocket(request);

    socket.onopen = () => {
      clients.add(socket);
      console.log("[reload] Client connected");
    };

    socket.onclose = () => {
      clients.delete(socket);
    };

    socket.onerror = () => {
      clients.delete(socket);
    };

    return response;
  });
}

export function broadcastReload(): void {
  for (const client of clients) {
    if (client.readyState === WebSocket.OPEN) {
      client.send("reload");
    }
  }

  console.log("[reload] Reload requested");
}
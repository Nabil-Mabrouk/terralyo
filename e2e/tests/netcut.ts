// Minimal TCP proxy between the browser and the API, so a test can cut the
// network for real: established connections (the SSE stream) are destroyed
// and new ones refused until restore(). Playwright's setOffline does not
// close an already-open stream.
import net from "node:net";

export class NetCut {
  private server: net.Server;
  private sockets = new Set<net.Socket>();
  private blocked = false;

  constructor(private listenPort: number, private targetPort: number) {
    this.server = net.createServer((client) => {
      if (this.blocked) {
        client.destroy();
        return;
      }
      const upstream = net.connect(this.targetPort, "127.0.0.1");
      for (const socket of [client, upstream]) {
        this.sockets.add(socket);
        socket.on("close", () => this.sockets.delete(socket));
        socket.on("error", () => socket.destroy());
      }
      client.pipe(upstream).pipe(client);
      client.on("close", () => upstream.destroy());
      upstream.on("close", () => client.destroy());
    });
  }

  start(): Promise<void> {
    this.blocked = false; // a previous stop() cut every connection
    if (this.server.listening) return Promise.resolve();
    return new Promise((resolve) => this.server.listen(this.listenPort, "127.0.0.1", resolve));
  }

  cut(): void {
    this.blocked = true;
    for (const socket of this.sockets) socket.destroy();
  }

  restore(): void {
    this.blocked = false;
  }

  stop(): Promise<void> {
    this.cut();
    return new Promise((resolve) => this.server.close(() => resolve()));
  }
}

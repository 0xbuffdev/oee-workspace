// OEE Workspace reference collaboration relay (WS-I26, Specification 0007).
//
// One Durable Object per room. State lives in memory only: the room exists
// while the host is connected (plus the 60-second reconnect grace in
// WSC-003) and message payloads are never logged or persisted (WSC-008).
// Plain JavaScript so any conforming relay host can run it without a build
// step; the protocol, not this implementation, is the contract.

const MAX_MESSAGE_BYTES = 64 * 1024;
const MAX_SNAPSHOT_BYTES = 256 * 1024;
const MAX_CHAT_CHARS = 4000;
const HOST_GRACE_MS = 60_000;

const HOST_ONLY = new Set([
  "room.create", "invite.register", "join.decided", "lesson.focus",
  "lesson.snapshot", "note.data", "file.offer", "file.chunk", "role.set",
  "participant.remove", "invite.revoke", "room.end",
]);

function sizeLimit(type) {
  return type === "lesson.snapshot" ? MAX_SNAPSHOT_BYTES : MAX_MESSAGE_BYTES;
}

async function sha256Hex(value) {
  const digest = await crypto.subtle.digest(
    "SHA-256", new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function envelope(type, room, from, payload) {
  return { v: 1, type, room, from, ts: Date.now(), payload };
}

export class Room {
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.seq = 0;
    this.host = null;             // WebSocket of the host connection
    this.credentialDigest = null;
    this.participantLimit = 12;
    this.invites = new Map();     // digest -> expiresAt (ms)
    this.pending = new Map();     // participantId -> WebSocket
    this.participants = new Map(); // participantId -> WebSocket
    this.meta = new Map();        // WebSocket -> { id, role }
    this.rate = new Map();        // WebSocket -> { chatTokens, chatAt, presenceAt }
  }

  async fetch(request) {
    const url = new URL(request.url);
    const roomId = decodeURIComponent(url.pathname.split("/").pop() || "");
    if (!roomId) return new Response("missing room id", { status: 400 });
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return new Response("websocket upgrade required", { status: 426 });
    }
    const pair = new WebSocketPair();
    const client = pair[0];
    const server = pair[1];
    server.accept();
    this.meta.set(server, { id: null, role: null, roomId, inviteDigest: null });
    this.rate.set(server, { chatTokens: 5, chatAt: Date.now(), presenceAt: 0 });
    server.addEventListener("message", (event) => {
      this.handle(server, roomId, event.data).catch(() => {
        this.send(server, envelope("error", roomId, "relay", { message: "internal error" }));
      });
    });
    server.addEventListener("close", () => this.handleClose(server));
    return new Response(null, { status: 101, webSocket: client });
  }

  send(ws, message) {
    try {
      ws.send(JSON.stringify(message));
    } catch {
      // Peer vanished; close handling cleans up membership.
    }
  }

  stamp(roomId, from, type, payload) {
    this.seq += 1;
    return { ...envelope(type, roomId, from, payload), seq: this.seq };
  }

  error(ws, roomId, text) {
    this.send(ws, envelope("error", roomId, "relay", { message: text }));
  }

  broadcast(message, except = null) {
    for (const ws of this.participants.values()) {
      if (ws !== except) this.send(ws, message);
    }
    if (this.host && this.host !== except) this.send(this.host, message);
  }

  allowChat(ws) {
    const entry = this.rate.get(ws);
    if (!entry) return false;
    const now = Date.now();
    entry.chatTokens = Math.min(5, entry.chatTokens + (now - entry.chatAt) / 2000);
    entry.chatAt = now;
    if (entry.chatTokens < 1) return false;
    entry.chatTokens -= 1;
    return true;
  }

  allowPresence(ws) {
    const entry = this.rate.get(ws);
    if (!entry) return false;
    const now = Date.now();
    if (now - entry.presenceAt < 1000) return false;
    entry.presenceAt = now;
    return true;
  }

  async handle(ws, roomId, raw) {
    if (typeof raw !== "string") {
      this.error(ws, roomId, "text messages only");
      return;
    }
    let message;
    try {
      message = JSON.parse(raw);
    } catch {
      this.error(ws, roomId, "malformed JSON");
      return;
    }
    if (!message || message.v !== 1 || typeof message.type !== "string") {
      this.error(ws, roomId, "unsupported message");
      return;
    }
    const type = message.type;
    if (new TextEncoder().encode(raw).length > sizeLimit(type)) {
      this.error(ws, roomId, "message exceeds size cap");
      return;
    }
    if (message.room !== roomId) {
      this.error(ws, roomId, "room mismatch");
      return;
    }
    const payload = message.payload ?? {};
    const meta = this.meta.get(ws);
    if (!meta) return;

    if (type === "room.create") {
      if (this.host) {
        this.error(ws, roomId, "room already has a host");
        return;
      }
      await this.ctx.storage.deleteAlarm();
      const presented = String(payload.credential ?? "");
      if (this.credentialDigest) {
        // Rebind during the reconnect grace (WSC-003): possession of the
        // room credential is proved over TLS and compared by digest
        // (WSC-006/WSC-008). Knowing the room id alone grants nothing.
        const presentedDigest = presented ? await sha256Hex(presented) : "";
        if (presentedDigest !== this.credentialDigest) {
          this.error(ws, roomId, "valid host credential required to reclaim this room");
          return;
        }
      } else {
        this.credentialDigest = presented
          ? await sha256Hex(presented)
          : String(payload.credentialDigest ?? "");
      }
      this.host = ws;
      const limit = Number(payload.participantLimit ?? 12);
      this.participantLimit = Number.isFinite(limit) ? Math.min(50, Math.max(2, limit)) : 12;
      meta.id = "host";
      meta.role = "host";
      this.send(ws, this.stamp(roomId, "relay", "room.created", {}));
      return;
    }

    if (type === "join.request") {
      const digest = await sha256Hex(String(payload.inviteSecret ?? ""));
      const expires = this.invites.get(digest);
      if (expires === undefined || expires < Date.now()) {
        this.error(ws, roomId, "invitation invalid or expired");
        return;
      }
      if (!this.host) {
        this.error(ws, roomId, "host is offline");
        return;
      }
      if (this.participants.size + this.pending.size >= this.participantLimit) {
        this.error(ws, roomId, "room is full");
        return;
      }
      const participantId = `p-${crypto.randomUUID().slice(0, 8)}`;
      meta.id = participantId;
      meta.inviteDigest = digest;
      this.pending.set(participantId, ws);
      this.send(this.host, this.stamp(roomId, participantId, "join.request", {
        displayName: String(payload.displayName ?? "").slice(0, 40),
        publicKeyFingerprint: String(payload.publicKeyFingerprint ?? "").slice(0, 128),
      }));
      return;
    }

    if (!meta.role) {
      this.error(ws, roomId, "not joined");
      return;
    }

    if (meta.role !== "host") {
      // Revocation is re-checked on every message (WSC-004), not only at join.
      const expires = this.invites.get(meta.inviteDigest ?? "");
      if (expires === undefined || expires < Date.now()) {
        this.error(ws, roomId, "invitation revoked or expired");
        this.pending.delete(meta.id);
        this.participants.delete(meta.id);
        try { ws.close(); } catch { /* already gone */ }
        return;
      }
    }

    if (HOST_ONLY.has(type)) {
      if (meta.role !== "host") {
        this.error(ws, roomId, "host only");
        return;
      }
      await this.handleHostMessage(ws, roomId, type, payload);
      return;
    }

    if (type === "chat.post") {
      const text = String(payload.text ?? "");
      if (text.length > MAX_CHAT_CHARS) {
        this.error(ws, roomId, `chat text is limited to ${MAX_CHAT_CHARS} characters`);
        return;
      }
      if (!this.allowChat(ws)) {
        this.error(ws, roomId, "chat rate limit exceeded");
        return;
      }
      this.broadcast(this.stamp(roomId, meta.id, "chat.post", { text }), ws);
      return;
    }

    if (type === "presence") {
      if (!this.allowPresence(ws)) return;
      // Presence is constructed from bound state, never forwarded verbatim:
      // a guest cannot claim another role or participant id (WSC-007).
      this.broadcast(this.stamp(roomId, meta.id, "presence", {
        participantId: meta.id,
        role: meta.role,
        displayName: String(payload.displayName ?? "").slice(0, 40),
        following: payload.following !== false,
      }), ws);
      return;
    }

    if (type === "ping") {
      this.send(ws, this.stamp(roomId, "relay", "pong", {}));
      return;
    }

    this.error(ws, roomId, `unknown type`);
  }

  async handleHostMessage(ws, roomId, type, payload) {
    if (type === "invite.register") {
      this.invites.set(String(payload.digest ?? ""), Number(payload.expiresAt ?? 0));
      return;
    }
    if (type === "join.decided") {
      const targetId = String(payload.participantId ?? "");
      const target = this.pending.get(targetId);
      if (!target) {
        this.error(ws, roomId, "unknown pending participant");
        return;
      }
      this.pending.delete(targetId);
      const targetMeta = this.meta.get(target);
      if (payload.decision !== "approved") {
        this.send(target, this.stamp(roomId, "host", "join.decided", { decision: "rejected" }));
        try { target.close(); } catch { /* already gone */ }
        return;
      }
      const role = payload.role === "collaborator" ? "collaborator" : "viewer";
      if (targetMeta) targetMeta.role = role;
      this.participants.set(targetId, target);
      this.send(target, this.stamp(roomId, "host", "join.decided", {
        decision: "approved", role, participantId: targetId,
      }));
      return;
    }
    if (type === "participant.remove") {
      const targetId = String(payload.participantId ?? "");
      const target = this.participants.get(targetId);
      if (target) {
        this.participants.delete(targetId);
        try { target.close(); } catch { /* already gone */ }
      }
      return;
    }
    if (type === "role.set") {
      const target = this.participants.get(String(payload.participantId ?? ""));
      const targetMeta = target ? this.meta.get(target) : null;
      if (targetMeta && (payload.role === "viewer" || payload.role === "collaborator")) {
        targetMeta.role = payload.role;
      }
      return;
    }
    if (type === "invite.revoke") {
      this.invites.delete(String(payload.digest ?? ""));
      return;
    }
    if (type === "room.end") {
      const notice = this.stamp(roomId, "host", "room.end", {});
      for (const peer of this.participants.values()) {
        this.send(peer, notice);
        try { peer.close(); } catch { /* already gone */ }
      }
      for (const peer of this.pending.values()) {
        try { peer.close(); } catch { /* already gone */ }
      }
      this.clearRoom();
      await this.ctx.storage.deleteAlarm();
      return;
    }
    // lesson.focus, lesson.snapshot, note.data, file.offer, file.chunk:
    // host-published content forwarded to participants (WSC-006/009/011/012).
    this.broadcast(this.stamp(roomId, "host", type, payload), ws);
  }

  clearRoom() {
    if (this.host) {
      const hostMeta = this.meta.get(this.host);
      if (hostMeta) {
        hostMeta.id = null;
        hostMeta.role = null;
        hostMeta.inviteDigest = null;
      }
    }
    this.host = null;
    this.credentialDigest = null;
    this.seq = 0;
    this.invites.clear();
    this.pending.clear();
    this.participants.clear();
  }

  handleClose(ws) {
    const meta = this.meta.get(ws);
    this.meta.delete(ws);
    this.rate.delete(ws);
    if (!meta) return;
    if (meta.role === "host") {
      this.host = null;
      // 60-second reconnect grace (WSC-003): state survives a dropped host
      // connection briefly, then the alarm discards the room.
      this.ctx.storage.setAlarm(Date.now() + HOST_GRACE_MS).catch(() => {});
      return;
    }
    if (meta.id) {
      this.pending.delete(meta.id);
      this.participants.delete(meta.id);
    }
  }

  async alarm() {
    for (const peer of this.participants.values()) {
      try { peer.close(); } catch { /* already gone */ }
    }
    for (const peer of this.pending.values()) {
      try { peer.close(); } catch { /* already gone */ }
    }
    this.clearRoom();
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const segments = url.pathname.split("/").filter(Boolean);

    if (segments[0] === "rooms" && segments[1]) {
      const id = env.ROOMS.idFromName(segments[1]);
      return env.ROOMS.get(id).fetch(request);
    }

    if (segments[0] === "join" && segments[1]) {
      // Guest client arrives with WS-I27; until then this page says so
      // plainly instead of pretending to be a join flow.
      return new Response(
        "<!doctype html><title>OEE Workspace session</title>" +
        "<p>This invitation link is not live yet: the guest client is " +
        "part of WS-I27. Ask the host to share a session once it ships.</p>",
        { headers: { "content-type": "text/html; charset=utf-8" } });
    }

    return new Response("oee-workspace relay: connect to /rooms/<room-id>\n", {
      status: 200,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  },
};

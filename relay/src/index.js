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
// Latest-snapshot-per-lesson retention for late joiners (WSC-009), session
// memory only; the focused lesson is never evicted under another. This
// stricter-than-spec bound is disclosed on the guest join page (WSC-014).
const MAX_LESSONS = 32;

const HOST_ONLY = new Set([
  "room.create", "invite.register", "join.decided", "lesson.focus",
  "lesson.snapshot", "note.data", "file.offer", "file.chunk", "role.set",
  "participant.remove", "invite.revoke", "room.end",
]);

function sizeLimit(type) {
  return type === "lesson.snapshot" ? MAX_SNAPSHOT_BYTES : MAX_MESSAGE_BYTES;
}

// Lesson identity (WSC-009): exact release/manifest/course locators. The
// relay validates and reconstructs payloads; host-supplied extras never
// pass (WSC-007), and snapshot text stays untrusted on every client.
function lessonIdentity(payload) {
  if (!payload || typeof payload !== "object") return null;
  const { releaseId, manifestSha256, course, module, lesson } = payload;
  if (typeof releaseId !== "string" || !releaseId || releaseId.length > 64) return null;
  if (typeof manifestSha256 !== "string" || !/^[0-9a-f]{64}$/i.test(manifestSha256)) return null;
  if (typeof course !== "string" || !course || course.length > 32) return null;
  if (!Number.isInteger(module) || module < 1 || module > 10000) return null;
  if (!Number.isInteger(lesson) || lesson < 1 || lesson > 10000) return null;
  return {
    releaseId, manifestSha256: manifestSha256.toLowerCase(), course,
    module, lesson,
  };
}

function cleanLessonBlock(block) {
  if (!block || typeof block !== "object") return null;
  if (block.kind === "heading") {
    if (!Number.isInteger(block.level) || block.level < 1 || block.level > 6) return null;
    if (typeof block.text !== "string" || block.text.length > 1000) return null;
    return { kind: "heading", level: block.level, text: block.text };
  }
  if (block.kind === "paragraph" || block.kind === "code") {
    if (typeof block.text !== "string" || block.text.length > 32000) return null;
    return { kind: block.kind, text: block.text };
  }
  if (block.kind === "list") {
    if (!Array.isArray(block.items) || block.items.length > 128) return null;
    if (!block.items.every((item) => typeof item === "string" && item.length <= 2000)) return null;
    return { kind: "list", items: [...block.items] };
  }
  return null;
}

// Reviewed resource metadata only (WSC-002 Class A / WSC-009): title,
// locator, access category and an optional https URL. No book content.
function cleanLessonResources(resources) {
  if (resources === undefined || resources === null) return [];
  if (!Array.isArray(resources) || resources.length > 16) return null;
  const cleaned = [];
  for (const entry of resources) {
    if (!entry || typeof entry !== "object") return null;
    if (typeof entry.title !== "string" || !entry.title || entry.title.length > 500) return null;
    if (typeof entry.locator !== "string" || entry.locator.length > 500) return null;
    if (typeof entry.url !== "string" || entry.url.length > 1000) return null;
    if (entry.url && !/^https:\/\//i.test(entry.url)) return null;
    if (!["free", "paid", "mixed"].includes(entry.access)) return null;
    cleaned.push({
      title: entry.title, locator: entry.locator,
      url: entry.url, access: entry.access,
    });
  }
  return cleaned;
}

function lessonSnapshotPayload(payload) {
  const identity = lessonIdentity(payload);
  if (!identity) return null;
  if (typeof payload.title !== "string" || payload.title.length > 1000) return null;
  if (!Array.isArray(payload.blocks) || payload.blocks.length > 512) return null;
  const blocks = payload.blocks.map(cleanLessonBlock);
  if (blocks.some((block) => block === null)) return null;
  const resources = cleanLessonResources(payload.resources);
  if (resources === null) return null;
  return {
    ...identity,
    title: payload.title, blocks, resources,
  };
}

function lessonKeyOf(identity) {
  return [identity.releaseId, identity.manifestSha256, identity.course,
    identity.module, identity.lesson].join("|");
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
    this.joinAttempts = [];       // timestamps (ms) of join.request attempts (room cap)
    this.joinByIp = new Map();    // client IP -> join.request timestamps (per-IP cap)
    this.presenceState = new Map(); // participantId -> last constructed presence payload
    this.lessonFocus = null;        // last validated lesson.focus payload
    this.lessonSnapshots = new Map(); // lessonKey -> last validated lesson.snapshot payload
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
    const clientIp = request.headers.get("CF-Connecting-IP")
      || (request.headers.get("X-Forwarded-For") || "").split(",")[0].trim()
      || "unknown";
    this.meta.set(server, { id: null, role: null, roomId, inviteDigest: null, ip: clientIp });
    this.rate.set(server, { chatTokens: 5, chatAt: Date.now(), presenceAt: 0, joinCount: 0 });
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
      // Rate limit join attempts (WS-I27): at most 5 per connection,
      // 10 per client IP per minute (reconnecting does not reset this),
      // with a coarse 600/minute room cap behind them. Guessing invite
      // secrets is blunt-force work against 128 bits; this keeps it slow.
      const now = Date.now();
      this.joinAttempts = this.joinAttempts.filter((ts) => now - ts < 60_000);
      const ipKey = meta.ip || "unknown";
      const ipAttempts = (this.joinByIp.get(ipKey) || [])
        .filter((ts) => now - ts < 60_000);
      const rate = this.rate.get(ws);
      if (rate) rate.joinCount = (rate.joinCount || 0) + 1;
      if (ipAttempts.length >= 10 || this.joinAttempts.length >= 600
          || (rate && rate.joinCount > 5)) {
        this.joinAttempts.push(now);
        ipAttempts.push(now);
        this.joinByIp.set(ipKey, ipAttempts);
        this.error(ws, roomId, "too many join attempts");
        try { ws.close(); } catch { /* already gone */ }
        return;
      }
      this.joinAttempts.push(now);
      ipAttempts.push(now);
      this.joinByIp.set(ipKey, ipAttempts);
      if (meta.id || meta.role) {
        this.error(ws, roomId, "already requested or joined");
        return;
      }
      const displayName = String(payload.displayName ?? "").trim();
      if (!displayName || [...displayName].length > 40) {
        this.error(ws, roomId, "display name must be 1-40 characters");
        return;
      }
      const fingerprint = String(payload.publicKeyFingerprint ?? "");
      if (!/^[0-9a-f]{64}$/i.test(fingerprint)) {
        this.error(ws, roomId, "valid key fingerprint required");
        return;
      }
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
        displayName,
        publicKeyFingerprint: fingerprint,
        // Digest only (never the secret): lets the host drop this pending
        // row the moment that invitation is revoked (WSC-004).
        inviteDigest: digest,
      }));
      return;
    }

    if (meta.id && meta.role !== "host") {
      // Revocation is re-checked on every message (WSC-004) — including
      // pending guests, who have no role yet but are bound to an invite.
      const expires = this.invites.get(meta.inviteDigest ?? "");
      if (expires === undefined || expires < Date.now()) {
        this.error(ws, roomId, "invitation revoked or expired");
        this.pending.delete(meta.id);
        this.participants.delete(meta.id);
        meta.id = null;
        meta.inviteDigest = null;
        try { ws.close(); } catch { /* already gone */ }
        return;
      }
    }

    if (!meta.role) {
      this.error(ws, roomId, "not joined");
      return;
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
      // Code points, matching the host adapter's client-side cap (WSC-007):
      // UTF-16 length would reject astral text the host already counted.
      if ([...text].length > MAX_CHAT_CHARS) {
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
      const presencePayload = {
        participantId: meta.id,
        role: meta.role,
        displayName: String(payload.displayName ?? "").slice(0, 40),
        following: payload.following !== false,
      };
      // Kept (session memory only) so late joiners can be replayed the
      // current presence list at approval (WSC-010).
      this.presenceState.set(meta.id, presencePayload);
      this.broadcast(this.stamp(roomId, meta.id, "presence", presencePayload), ws);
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
      const digest = String(payload.digest ?? "");
      const expires = Number(payload.expiresAt ?? 0);
      if (!/^[0-9a-f]{64}$/i.test(digest) || !Number.isFinite(expires)
          || expires <= Date.now() || expires > Date.now() + 7 * 86_400_000 + 60_000) {
        this.error(ws, roomId, "invalid invitation registration");
        return;
      }
      this.invites.set(digest.toLowerCase(), expires);
      return;
    }
    if (type === "join.decided") {
      const targetId = String(payload.participantId ?? "");
      const target = this.pending.get(targetId);
      if (!target) {
        this.error(ws, roomId, "unknown pending participant");
        return;
      }
      const targetMeta = this.meta.get(target);
      if (payload.decision === "approved") {
        // Approval re-checks the invitation (WSC-004): revoked or expired
        // while pending means the guest is rejected, never admitted.
        const expires = targetMeta ? this.invites.get(targetMeta.inviteDigest ?? "") : undefined;
        if (expires === undefined || expires < Date.now()) {
          this.pending.delete(targetId);
          this.send(target, this.stamp(roomId, "host", "join.decided", { decision: "rejected" }));
          this.error(ws, roomId, "invitation revoked or expired");
          if (targetMeta) {
            targetMeta.id = null;
            targetMeta.inviteDigest = null;
          }
          try { target.close(); } catch { /* already gone */ }
          return;
        }
      }
      this.pending.delete(targetId);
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
      // Late-joiner presence replay (WSC-010): the new guest learns who is
      // already here without anyone re-sending. Session memory only.
      for (const stored of this.presenceState.values()) {
        if (stored.participantId !== targetId) {
          this.send(target, this.stamp(roomId, stored.participantId, "presence", stored));
        }
      }
      // Late-joiner lesson replay (WSC-009): focus first, then every stored
      // snapshot, so the guest lands on the host's current lesson without
      // the host re-sending anything. Session memory only.
      if (this.lessonFocus) {
        this.send(target, this.stamp(roomId, "host", "lesson.focus", this.lessonFocus));
      }
      for (const snapshot of this.lessonSnapshots.values()) {
        this.send(target, this.stamp(roomId, "host", "lesson.snapshot", snapshot));
      }
      return;
    }
    if (type === "participant.remove") {
      const targetId = String(payload.participantId ?? "");
      const target = this.participants.get(targetId);
      if (target) {
        this.participants.delete(targetId);
        this.presenceState.delete(targetId);
        // Unbind before closing so nothing further from this connection
        // can be authorized, even if close delivery lags (WSC-006).
        const targetMeta = this.meta.get(target);
        if (targetMeta) {
          targetMeta.id = null;
          targetMeta.role = null;
          targetMeta.inviteDigest = null;
        }
        // Remaining guests drop the departed peer from presence (WSC-010).
        this.broadcast(this.stamp(roomId, "relay", "participant.remove",
          { participantId: targetId }), ws);
        try { target.close(); } catch { /* already gone */ }
      }
      return;
    }
    if (type === "role.set") {
      const targetId = String(payload.participantId ?? "");
      const target = this.participants.get(targetId);
      const targetMeta = target ? this.meta.get(target) : null;
      if (targetMeta && (payload.role === "viewer" || payload.role === "collaborator")) {
        targetMeta.role = payload.role;
        // Tell the participant directly; the change also binds the next
        // message through the per-message role check (WSC-006).
        this.send(target, this.stamp(roomId, "host", "role.set", {
          participantId: targetId, role: payload.role,
        }));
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
    if (type === "lesson.focus") {
      const identity = lessonIdentity(payload);
      if (!identity) {
        this.error(ws, roomId, "invalid lesson focus");
        return;
      }
      // Kept (session memory only) so late joiners land on the current
      // lesson at approval (WSC-009).
      this.lessonFocus = identity;
      this.broadcast(this.stamp(roomId, "host", type, identity), ws);
      return;
    }
    if (type === "lesson.snapshot") {
      const snapshot = lessonSnapshotPayload(payload);
      if (!snapshot) {
        this.error(ws, roomId, "invalid lesson snapshot");
        return;
      }
      // Latest snapshot per lesson (WSC-009); bounded and never evicting
      // the focused lesson out from under late joiners.
      this.storeLessonSnapshot(snapshot);
      this.broadcast(this.stamp(roomId, "host", type, snapshot), ws);
      return;
    }
    // note.data, file.offer, file.chunk: host-published content forwarded
    // to participants (WSC-006/011/012).
    this.broadcast(this.stamp(roomId, "host", type, payload), ws);
  }

  storeLessonSnapshot(snapshot) {
    const key = lessonKeyOf(snapshot);
    this.lessonSnapshots.delete(key);
    this.lessonSnapshots.set(key, snapshot);
    while (this.lessonSnapshots.size > MAX_LESSONS) {
      let evict = this.lessonSnapshots.keys().next().value;
      if (this.lessonFocus && evict === lessonKeyOf(this.lessonFocus)) {
        for (const candidate of this.lessonSnapshots.keys()) {
          if (candidate !== evict) { evict = candidate; break; }
        }
      }
      this.lessonSnapshots.delete(evict);
    }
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
    this.joinAttempts = [];
    this.joinByIp.clear();
    this.invites.clear();
    this.pending.clear();
    this.participants.clear();
    this.presenceState.clear();
    this.lessonFocus = null;
    this.lessonSnapshots.clear();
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
      const wasKnown = this.participants.has(meta.id) || this.pending.has(meta.id);
      this.pending.delete(meta.id);
      this.participants.delete(meta.id);
      this.presenceState.delete(meta.id);
      if (wasKnown) {
        this.broadcast(this.stamp(meta.roomId, "relay", "participant.remove",
          { participantId: meta.id }), ws);
      }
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

// Guest join page (WS-I27, WSC-005). Served inline by the relay: a guest
// needs nothing beyond a browser. The invite secret arrives in the URL
// fragment, is read once, and the fragment is removed from the address bar
// immediately; the WebCrypto private key is non-extractable and lives only
// in page memory, and nothing is written to browser storage (WSC-008).
// The room id is derived from the path by the page itself, so no
// server-controlled string is interpolated into the script.
function guestJoinPage(connectOrigin) {
  const csp = "default-src 'none'; base-uri 'none'; form-action 'self'; "
    + "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    + "connect-src " + connectOrigin + "; frame-ancestors 'none'";
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Join OEE Workspace session</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 0; padding: 1.5rem 1rem; background: #f6f6f4; color: #1c2420; }
  main { max-width: 32rem; margin: 0 auto; background: #fff; border: 1px solid #d8d8d2; border-radius: 12px; padding: 1.5rem; }
  h1 { font-size: 1.4rem; margin: 0.25rem 0 0.75rem; }
  .eyebrow { font-size: 0.7rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #14664d; margin: 0; }
  label { display: block; font-size: 0.85rem; font-weight: 600; margin-top: 1rem; }
  input { display: block; width: 100%; box-sizing: border-box; margin-top: 0.35rem; padding: 0.5rem 0.6rem; font-size: 1rem; }
  button { margin-top: 1rem; padding: 0.55rem 1rem; font-size: 0.95rem; font-weight: 600; background: #14664d; color: #fff; border: 0; border-radius: 8px; cursor: pointer; }
  button:disabled { opacity: 0.55; cursor: default; }
  code { font-size: 0.72rem; word-break: break-all; }
  .help, .notice { font-size: 0.8rem; color: #555; }
  #status, #room-status { font-size: 0.9rem; min-height: 1.4em; }
  h3 { margin: 1.25rem 0 0.25rem; font-size: 1rem; }
  #presence-list, #chat-messages { margin: 0.5rem 0; padding-left: 1.25rem; }
  #lesson-list { list-style: none; margin: 0.5rem 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.4rem; }
  #lesson-list button { margin: 0; }
  #lesson-body { overflow-wrap: anywhere; }
  #lesson-body pre { overflow-x: auto; background: #f6f6f4; padding: 0.75rem; border-radius: 8px; }
  #chat-log { max-height: 16rem; overflow-y: auto; border: 1px solid #d8d8d2; border-radius: 8px; padding: 0.75rem; }
  #chat-messages li { margin-bottom: 0.5rem; overflow-wrap: anywhere; }
  .pause-label { display: inline-flex; gap: 0.4rem; align-items: center; font-size: 0.85rem; font-weight: 600; margin-bottom: 0.5rem; }
  #chat-pause { display: inline; width: auto; margin: 0; }
</style>
</head>
<body>
<main>
  <p class="eyebrow">OEE Workspace</p>
  <h1>Join study session</h1>
  <p>The host sees your display name and key fingerprint and approves
     requests one by one. Display names are not unique and prove nothing.</p>
  <p class="notice">Relay limits, stated before you join: this relay keeps
     only the most recent ${MAX_LESSONS} shared lessons in memory for late
     joiners; older snapshots may no longer be available until the host
     opens those lessons again. The relay operator can read chat and
     shared lesson content in this phase.</p>
  <form id="join-form">
    <label for="display-name">Display name</label>
    <input id="display-name" name="displayName" type="text" required
           maxlength="40" autocomplete="nickname">
    <p class="help">1–40 characters. Shown to the host as text.</p>
    <p>Key fingerprint: <code id="fingerprint">generating…</code></p>
    <p id="status" role="status" aria-live="polite">Preparing your session key…</p>
    <button id="join-submit" type="submit" disabled>Request to join</button>
  </form>
  <section id="joined" hidden>
    <h2 id="joined-title">You are in</h2>
    <p id="joined-text"></p>
    <p id="room-status" role="status"></p>
    <h3>People in this room</h3>
    <ul id="presence-list"></ul>
    <h3>Current lesson</h3>
    <p id="lesson-status" role="status">Waiting for the host to open a lesson…</p>
    <ul id="lesson-list"></ul>
    <article id="lesson-body" aria-label="Shared lesson"></article>
    <h3>Chat</h3>
    <p class="notice">Everyone in the room can read these messages, and so can
       the relay operator in this phase. Messages are not saved; the host
       ending the room discards them.</p>
    <label class="pause-label"><input type="checkbox" id="chat-pause">
      <span>Pause announcements</span></label>
    <label class="pause-label"><input type="checkbox" id="following-toggle" checked>
      <span>Follow the host</span></label>
    <div id="chat-log" aria-live="polite" aria-label="Chat messages">
      <ol id="chat-messages"></ol>
    </div>
    <form id="chat-form">
      <label for="chat-text">Message</label>
      <input id="chat-text" type="text" maxlength="4000" autocomplete="off">
      <button id="chat-send" type="submit">Send</button>
    </form>
  </section>
  <p class="notice">The relay operator can read chat and shared lesson
     content in this phase. Your name, fingerprint and join request go to
     the host only through this relay.</p>
</main>
<script>
(function () {
  "use strict";
  const segments = window.location.pathname.split("/").filter(Boolean);
  const roomId = segments.length ? segments[segments.length - 1] : "";
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  let inviteSecret = params.get("i") || "";
  try { window.history.replaceState(null, "", window.location.pathname); } catch (e) { /* address bar cleanup is best effort */ }
  const form = document.getElementById("join-form");
  const nameInput = document.getElementById("display-name");
  const submit = document.getElementById("join-submit");
  const status = document.getElementById("status");
  let fingerprint = "";
  let sessionKeyPair = null;
  let socket = null;
  let participantId = "";
  let role = "";
  let phase = "preparing";
  let displayName = "";
  let following = true;
  let people = {}; // participantId -> { displayName, role, following }
  const roomStatus = document.getElementById("room-status");
  const presenceList = document.getElementById("presence-list");
  const chatMessages = document.getElementById("chat-messages");
  const chatLog = document.getElementById("chat-log");
  const chatPause = document.getElementById("chat-pause");
  const chatForm = document.getElementById("chat-form");
  const chatText = document.getElementById("chat-text");
  const chatSend = document.getElementById("chat-send");
  const followingToggle = document.getElementById("following-toggle");
  const lessonStatus = document.getElementById("lesson-status");
  const lessonList = document.getElementById("lesson-list");
  const lessonBody = document.getElementById("lesson-body");
  // Host-published snapshots (untrusted text, WSC-007): key -> payload.
  const lessons = new Map();
  let lessonFocusKey = "";
  let shownLessonKey = "";
  let presenceTimer = null;
  let chatTokens = 5;
  let chatTokenAt = Date.now();

  function setStatus(text) { status.textContent = text; }
  function setRoomStatus(text) { roomStatus.textContent = text; }
  function showJoined() {
    form.hidden = true;
    document.getElementById("joined").hidden = false;
    document.getElementById("joined-title").textContent = "You are in as " + role;
    document.getElementById("joined-text").textContent =
      "Presence, chat and lesson following are live. When the host opens a " +
      "lesson, it appears here while you follow; this page stays open " +
      "while the session runs.";
  }
  function senderLabel(id) {
    if (people[id]) {
      return people[id].displayName + (id === participantId ? " (you)" : "");
    }
    return id === "host" ? "Host" : id;
  }
  function renderPresence() {
    // Every peer-supplied string lands via textContent only (WSC-007).
    presenceList.textContent = "";
    const ids = Object.keys(people);
    ids.sort(function (a, b) {
      function rank(id) { return id === "host" ? 0 : id === participantId ? 1 : 2; }
      return rank(a) - rank(b) ||
        String(people[a].displayName).localeCompare(String(people[b].displayName));
    });
    ids.forEach(function (id) {
      const person = people[id];
      const roleLabel = person.role ? person.role.charAt(0).toUpperCase() + person.role.slice(1) : "";
      const followText = id === "host" ? "Leading" :
        (person.following ? "Following host" : "Not following");
      const item = document.createElement("li");
      item.textContent = senderLabel(id) + " · " + roleLabel + " · " + followText;
      presenceList.appendChild(item);
    });
  }
  function addChat(fromId, text) {
    const item = document.createElement("li");
    const name = document.createElement("strong");
    name.textContent = senderLabel(fromId);
    item.appendChild(name);
    item.appendChild(document.createTextNode(": " + text));
    chatMessages.appendChild(item);
    // Bounded like the host panel: keep only the most recent messages.
    while (chatMessages.children.length > 200) {
      chatMessages.removeChild(chatMessages.firstChild);
    }
    chatLog.scrollTop = chatLog.scrollHeight;
  }
  function lessonKeyFromPayload(p) {
    return String(p.releaseId) + "|" + String(p.manifestSha256) + "|" +
      String(p.course) + "|" + String(p.module) + "|" + String(p.lesson);
  }
  // Same bounds as the relay's lessonIdentity, re-checked here: guest
  // clients never trust relay-forwarded payloads (WSC-007).
  function validLessonPayload(p) {
    return Boolean(p) && typeof p === "object" &&
      typeof p.releaseId === "string" && Boolean(p.releaseId) &&
      p.releaseId.length <= 64 &&
      typeof p.manifestSha256 === "string" &&
      /^[0-9a-f]{64}$/i.test(p.manifestSha256) &&
      typeof p.course === "string" && Boolean(p.course) &&
      p.course.length <= 32 &&
      Number.isInteger(p.module) && p.module >= 1 && p.module <= 10000 &&
      Number.isInteger(p.lesson) && p.lesson >= 1 && p.lesson <= 10000;
  }
  const MAX_GUEST_LESSONS = ${MAX_LESSONS};
  function trimStoredLessons() {
    while (lessons.size > MAX_GUEST_LESSONS) {
      let evict = lessons.keys().next().value;
      if (evict === lessonFocusKey) {
        for (const candidate of lessons.keys()) {
          if (candidate !== lessonFocusKey) { evict = candidate; break; }
        }
      }
      lessons.delete(evict);
      if (evict === shownLessonKey) {
        shownLessonKey = "";
        lessonBody.textContent = "";
        lessonStatus.textContent =
          "This lesson is no longer held by the relay. " +
          "Open another lesson below, or follow the host.";
      }
    }
  }
  function renderLessonList() {
    lessonList.textContent = "";
    for (const [key, snap] of lessons) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = String(snap.course) + " " + String(snap.module) + "." +
        String(snap.lesson) + (snap.title ? " — " + String(snap.title) : "") +
        (key === lessonFocusKey ? " (host is here)" : "");
      if (key === shownLessonKey) button.setAttribute("aria-current", "true");
      button.addEventListener("click", function () {
        // Reading another published snapshot unfollows (WSC-009); the
        // host's own study state is never touched by guest choices.
        if (following) {
          following = false;
          followingToggle.checked = false;
          if (people[participantId]) people[participantId].following = false;
          renderPresence();
          schedulePresence();
        }
        showLesson(key);
      });
      item.appendChild(button);
      lessonList.appendChild(item);
    }
  }
  function showLesson(key) {
    const snap = lessons.get(key);
    shownLessonKey = key;
    lessonBody.textContent = "";
    if (!snap) {
      lessonStatus.textContent = "Waiting for the host to share this lesson…";
      renderLessonList();
      return;
    }
    lessonStatus.textContent = "From the host's verified release " +
      String(snap.releaseId) + " (manifest " +
      String(snap.manifestSha256).slice(0, 12) + "…).";
    const head = document.createElement("p");
    head.className = "eyebrow";
    head.textContent = String(snap.course) + " · Module " + String(snap.module) +
      " · Lesson " + String(snap.lesson);
    lessonBody.appendChild(head);
    // Every block renders as textContent only (WSC-007): host- or
    // peer-supplied markup can never become page HTML.
    const blocks = Array.isArray(snap.blocks) ? snap.blocks : [];
    for (const block of blocks) {
      if (!block || typeof block !== "object") continue;
      if (block.kind === "heading") {
        const level = Math.min(6, Math.max(2, Number(block.level) || 3));
        const el = document.createElement("h" + level);
        el.textContent = String(block.text ?? "");
        lessonBody.appendChild(el);
      } else if (block.kind === "paragraph") {
        const el = document.createElement("p");
        el.textContent = String(block.text ?? "");
        lessonBody.appendChild(el);
      } else if (block.kind === "list" && Array.isArray(block.items)) {
        const el = document.createElement("ul");
        for (const itemText of block.items) {
          const li = document.createElement("li");
          li.textContent = String(itemText);
          el.appendChild(li);
        }
        lessonBody.appendChild(el);
      } else if (block.kind === "code") {
        const pre = document.createElement("pre");
        const codeEl = document.createElement("code");
        codeEl.textContent = String(block.text ?? "");
        pre.appendChild(codeEl);
        lessonBody.appendChild(pre);
      }
    }
    // Reviewed resource metadata (WSC-009): links open only when the
    // guest clicks them; titles/locators render as text, never HTML.
    const resources = Array.isArray(snap.resources) ? snap.resources : [];
    if (resources.length) {
      const sub = document.createElement("h4");
      sub.textContent = "Further reading (reviewed resources)";
      lessonBody.appendChild(sub);
      const list = document.createElement("ul");
      for (const entry of resources) {
        if (!entry || typeof entry !== "object") continue;
        const li = document.createElement("li");
        const label = document.createElement("span");
        label.textContent = String(entry.title ?? "") +
          (entry.locator ? " — " + String(entry.locator) : "") +
          (entry.access ? " (" + String(entry.access) + ")" : "");
        li.appendChild(label);
        if (typeof entry.url === "string" && /^https:\/\//i.test(entry.url)) {
          const anchor = document.createElement("a");
          anchor.href = entry.url;
          anchor.target = "_blank";
          anchor.rel = "noopener noreferrer";
          anchor.textContent = "Open resource";
          li.appendChild(document.createTextNode(" "));
          li.appendChild(anchor);
        }
        list.appendChild(li);
      }
      if (list.childNodes.length) lessonBody.appendChild(list);
    }
    renderLessonList();
  }
  function sendPresence() {
    send("presence", { displayName: displayName, following: following });
  }
  function schedulePresence() {
    // Presence is rate-limited to one per second at the relay; deferring
    // avoids a silent drop right after the approval-time announcement.
    if (presenceTimer) clearTimeout(presenceTimer);
    presenceTimer = setTimeout(sendPresence, 1100);
  }
  function enableRetry() {
    phase = "ready";
    submit.disabled = false;
    nameInput.disabled = false;
    submit.textContent = "Request to join";
  }
  function send(type, payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify({
      v: 1, type: type, room: roomId, from: participantId || "guest",
      ts: Date.now(), payload: payload
    }));
    return true;
  }
  async function prepare() {
    if (!roomId || !inviteSecret) {
      phase = "blocked";
      setStatus("This invitation link is incomplete. Ask the host for a fresh link.");
      return;
    }
    try {
      // Retained in page memory for this browser session only (never
      // persisted): the same fingerprint can be recognized on a later
      // request from this tab, and phase 2 signing uses this key pair.
      sessionKeyPair = await crypto.subtle.generateKey(
        { name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
      const spki = await crypto.subtle.exportKey("spki", sessionKeyPair.publicKey);
      const digest = await crypto.subtle.digest("SHA-256", spki);
      fingerprint = Array.from(new Uint8Array(digest))
        .map(function (b) { return b.toString(16).padStart(2, "0"); }).join("");
      document.getElementById("fingerprint").textContent = fingerprint;
      phase = "ready";
      submit.disabled = false;
      setStatus("Enter a display name, then request to join.");
      nameInput.focus();
    } catch (e) {
      phase = "blocked";
      setStatus("This browser could not create a session key (WebCrypto is required).");
    }
  }
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (phase !== "ready") return;
    displayName = nameInput.value.trim();
    const chars = Array.from(displayName).length;
    if (chars < 1 || chars > 40) {
      setStatus("Display name must be 1–40 characters.");
      nameInput.focus();
      return;
    }
    phase = "connecting";
    submit.disabled = true;
    nameInput.disabled = true;
    submit.textContent = "Waiting for host approval";
    setStatus("Connecting to the session…");
    const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(scheme + "//" + window.location.host +
      "/rooms/" + encodeURIComponent(roomId));
    socket.addEventListener("open", function () {
      phase = "pending";
      setStatus("Waiting for host approval…");
      send("join.request", {
        displayName: displayName,
        publicKeyFingerprint: fingerprint,
        inviteSecret: inviteSecret
      });
    });
    socket.addEventListener("message", function (event) {
      let message;
      try { message = JSON.parse(event.data); } catch (e) { return; }
      if (message.type === "join.decided" && message.payload) {
        if (message.payload.decision === "approved") {
          participantId = message.payload.participantId || "";
          role = message.payload.role || "viewer";
          phase = "approved";
          inviteSecret = "";
          people[participantId] = { displayName: displayName, role: role, following: following };
          showJoined();
          renderPresence();
          sendPresence();
        } else {
          phase = "closed";
          setStatus("The host rejected this request.");
          if (socket) socket.close();
        }
      } else if (message.type === "role.set" && message.payload) {
        if (message.payload.role === "viewer" || message.payload.role === "collaborator") {
          role = message.payload.role;
          if (people[participantId]) people[participantId].role = role;
          if (phase === "approved") { showJoined(); renderPresence(); schedulePresence(); }
        }
      } else if (message.type === "presence" && message.payload) {
        // The envelope sender is the identity; payload participantId claims
        // are ignored (WSC-007) — the relay constructs payloads to match.
        const pid = String(message.from || "");
        if (pid) {
          people[pid] = {
            displayName: String(message.payload.displayName || pid).slice(0, 40),
            role: String(message.payload.role || ""),
            following: message.payload.following !== false
          };
          renderPresence();
        }
      } else if (message.type === "chat.post" && message.payload) {
        if (typeof message.payload.text === "string") {
          addChat(String(message.from || ""), message.payload.text);
        }
      } else if (message.type === "lesson.focus" && message.payload
          && message.from === "host") {
        if (validLessonPayload(message.payload)) {
          lessonFocusKey = lessonKeyFromPayload(message.payload);
          if (following) showLesson(lessonFocusKey);
          else renderLessonList();
        }
      } else if (message.type === "lesson.snapshot" && message.payload
          && message.from === "host") {
        const p = message.payload;
        if (validLessonPayload(p) && typeof p.title === "string"
            && Array.isArray(p.blocks)
            && (p.resources === undefined || Array.isArray(p.resources))) {
          const key = lessonKeyFromPayload(p);
          lessons.delete(key);
          lessons.set(key, p);
          trimStoredLessons();
          if (following) showLesson(lessonFocusKey || key);
          else renderLessonList();
        }
      } else if (message.type === "participant.remove" && message.payload) {
        const removedId = String(message.payload.participantId || "");
        if (removedId && people[removedId]) {
          delete people[removedId];
          renderPresence();
        }
      } else if (message.type === "room.end") {
        phase = "ended";
        // The room ending discards the thread, presence and shared
        // lessons (WSC-009/WSC-010).
        people = {};
        chatMessages.textContent = "";
        lessons.clear();
        lessonFocusKey = "";
        shownLessonKey = "";
        lessonBody.textContent = "";
        lessonList.textContent = "";
        lessonStatus.textContent =
          "The host ended the session; shared lessons were discarded.";
        renderPresence();
        setRoomStatus("The host ended the session. This chat has been discarded.");
        chatText.disabled = true;
        chatSend.disabled = true;
        followingToggle.disabled = true;
      } else if (message.type === "error" && message.payload) {
        const text = String(message.payload.message || "The relay refused this request.");
        if (phase === "approved" || phase === "ended") {
          setRoomStatus(text);
        } else {
          setStatus(text);
          enableRetry();
        }
      }
    });
    socket.addEventListener("close", function () {
      if (phase === "approved") {
        setRoomStatus("Connection closed — the host may appear offline. " +
          "Messages below are the last received and may be stale.");
        chatText.disabled = true;
        chatSend.disabled = true;
      } else if (phase === "connecting" || phase === "pending") {
        setStatus("Connection closed before approval. You can try again.");
        enableRetry();
      }
    });
    socket.addEventListener("error", function () {
      if (phase !== "approved") setStatus("Could not connect to the relay.");
    });
  });
  chatPause.addEventListener("change", function () {
    chatLog.setAttribute("aria-live", chatPause.checked ? "off" : "polite");
  });
  followingToggle.addEventListener("change", function () {
    following = followingToggle.checked;
    if (people[participantId]) people[participantId].following = following;
    renderPresence();
    schedulePresence();
    // Following again returns to the host's current lesson (WSC-009).
    if (following && lessonFocusKey) showLesson(lessonFocusKey);
  });
  chatForm.addEventListener("submit", function (event) {
    event.preventDefault();
    if (phase !== "approved") return;
    const text = chatText.value;
    if (!text.trim()) return;
    if (Array.from(text).length > 4000) {
      setRoomStatus("Messages are limited to 4000 characters.");
      return;
    }
    // Mirror the relay bucket so the local echo is never relay-dropped.
    const nowMs = Date.now();
    chatTokens = Math.min(5, chatTokens + (nowMs - chatTokenAt) / 2000);
    chatTokenAt = nowMs;
    if (chatTokens < 1) {
      setRoomStatus("Sending too quickly — wait a moment and try again.");
      return;
    }
    chatTokens -= 1;
    // The relay excludes the sender from its own broadcast, so the local
    // echo is appended here; relay rejections surface in the room status.
    if (send("chat.post", { text: text })) {
      addChat(participantId, text);
      chatText.value = "";
    }
  });
  prepare();
})();
</script>
</body>
</html>`;
  return new Response(html, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": csp,
      "cache-control": "no-store",
      "referrer-policy": "no-referrer",
      "x-content-type-options": "nosniff",
    },
  });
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
      // Guest client (WS-I27). The page reads the invite secret from the
      // URL fragment only, so the secret never reaches this handler.
      const wsOrigin = (url.protocol === "https:" ? "wss://" : "ws://") + url.host;
      return guestJoinPage(wsOrigin);
    }

    return new Response("oee-workspace relay: connect to /rooms/<room-id>\n", {
      status: 200,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  },
};

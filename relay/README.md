# OEE Workspace collaboration relay (reference implementation)

Invite-only study rooms per [Specification 0007](https://github.com/0xbuffdev/context/blob/main/repos/oee-workspace/specs/0007-optional-real-time-collaboration.md)
(WS-I26). One Cloudflare Worker + one Durable Object per room. State is
memory-only: a room lives while its host is connected (plus a 60-second
reconnect grace) and message payloads are never logged or persisted.

## Status

Room, guest client, presence/chat and lesson following (WS-I26–WS-I29).
The relay source, host adapter and guest browser client are built and the
protocol is tested against an independent minimal relay (see
`tests/test_collab_protocol.py`). `/join/<room>` serves the guest page: it
reads the invite secret from the URL fragment, generates a room-scoped
WebCrypto key pair, sends one `join.request`, and waits for the host's
approval. Approved guests see presence, ephemeral chat and the host's
current lesson (follow-the-host; the relay replays the latest snapshot per
lesson to late joiners). Lesson retention is bounded and the bound is
disclosed on the guest join page before joining (WSC-014); the host
re-sends a lesson's snapshot when returning to it. Nothing is persisted
in the guest browser.

**Not deployed. No learner should be directed to this relay yet.** The
deployment record below must be complete first (WS-I26 acceptance).

## Deployment record (WS-I26)

- **Intended host:** `workspace.0xbuff.com` on the existing 0xbuff.com
  Cloudflare account/zone. Route is present but commented out in
  `wrangler.toml` until the steps below finish.
- **State/retention:** Durable Object memory only. No learner content is
  written to storage at any point; ending a room discards its state.
  Operational logs carry no message payloads (WSC-008).
- [ ] Confirm plan limits for WebSocket messages and Durable Object
      requests/duration at expected study-group scale (12 participants
      default, WSC-003) and record the cost model here.
- [ ] Confirm the custom-domain route/DNS for `workspace.0xbuff.com`.
- [ ] Abuse handling: per-message authorization, size caps, chat/presence
      rate limits and join-attempt limits (5 per connection, 60 per room
      per minute) are in `src/index.js` (WSC-006/007, WS-I27). Record
      account-level response (suspension/kill switch) before learners are
      invited.
- [ ] Run the protocol conformance checks against the deployed relay
      (the Python suite currently proves the host adapter against the
      independent minimal relay; repeat against this Worker via
      `wrangler dev` or the deployed URL).
- [ ] Record the deploy date, Worker version and account here.

## Local development

```sh
cd relay
npm install
npx wrangler dev   # ws://127.0.0.1:8787 is an allowed development relay
```

The host adapter accepts `ws://` only for loopback hosts (WSC-001); any
remote relay must use `wss://`. End-to-end local check: start the relay,
run `oee-workspace share --relay ws://127.0.0.1:8787`, pair the local
session, open the Collaboration panel, send the printed invitation link
to a second browser, then approve the request there.

## Self-hosting

The protocol is vendor-neutral JSON over WebSocket (WSC-007). Any
conforming relay must interoperate with the host adapter: the test suite's
minimal relay (`tests/collab_test_relay.py`) is a second, independent
implementation written from the specification alone. A self-hosted relay
can be a fork of this Worker or any implementation that satisfies
Specification 0007; hosts select it with `--relay` or
`OEE_COLLAB_RELAY_URL`.

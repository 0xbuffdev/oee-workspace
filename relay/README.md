# OEE Workspace collaboration relay (reference implementation)

Invite-only study rooms per [Specification 0007](https://github.com/0xbuffdev/context/blob/main/repos/oee-workspace/specs/0007-optional-real-time-collaboration.md)
(WS-I26). One Cloudflare Worker + one Durable Object per room. State is
memory-only: a room lives while its host is connected (plus a 60-second
reconnect grace) and message payloads are never logged or persisted.

## Status

Scaffold. The relay source and host adapter are built and the protocol is
tested against an independent minimal relay (see `tests/test_collab_protocol.py`).
The guest browser client arrives with WS-I27; `/join/<room>` says so plainly.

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
- [ ] Abuse handling: per-message authorization, size caps and rate limits
      are in `src/index.js` (WSC-006/007). Record account-level response
      (suspension/kill switch) before learners are invited.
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
remote relay must use `wss://`.

## Self-hosting

The protocol is vendor-neutral JSON over WebSocket (WSC-007). Any
conforming relay must interoperate with the host adapter: the test suite's
minimal relay (`tests/collab_test_relay.py`) is a second, independent
implementation written from the specification alone. A self-hosted relay
can be a fork of this Worker or any implementation that satisfies
Specification 0007; hosts select it with `--relay` or
`OEE_COLLAB_RELAY_URL`.

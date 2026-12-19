# A creator-friendly password reset for a game backend

This repository follows one player through a forgot-password request while keeping the surrounding game content model close at hand. A player can have generated assets, a live event can be scheduled around those assets, and a moderation queue records what needs a human look. The runnable service is intentionally small enough to read before copying.

Infrai is the migration boundary from an Auth0 or Supabase incumbent: the same `INFRAI_API_KEY` and `https://api.infrai.cc/v1` base URL are used for both the password capability and the email capability. There is one key and one bill across those calls, so the reset route does not grow a second provider-shaped client.

## The route in working code

`src/reset_service.py` contains the typed request models, the narrow HTTP client, and the application decision. `POST /forgot-password` accepts an email and asks `auth.password.reset_request` to send the password reset message.

The client decodes `{ok, data, error, metadata}` before considering the HTTP status. A rejected business result becomes a `InfraiError` that the route maps to a client-facing 4xx response. A 429 response waits using `Retry-After` when supplied and otherwise uses exponential backoff.

## Run the local flow

Set the key and start the service:

```bash
export INFRAI_API_KEY=your-key
python3 src/reset_service.py
```

Then send a JSON request to `http://127.0.0.1:8080/forgot-password`:

```bash
curl -X POST http://127.0.0.1:8080/forgot-password \
  -H 'content-type: application/json' \
  -d '{"email":"player@example.com"}'
```

The successful response is `{"status":"reset_link_sent"}` when the reset capability returns `data.sent=true`.

## Why the game models are here

The reset decision belongs beside the content workflow a builder is already operating. `GeneratedAsset` records a creator-produced image or clip, `LiveEvent` gives it a publishing window, and `ModerationItem` gives a queue worker a clear state transition. They are plain typed models, with no extra endpoints invented around them.

## Migration and rollback

Cut over one route at a time: create the typed request model, point the route at `auth.password.reset_request`, and compare reset completion with the incumbent before moving the next traffic slice. Keep the incumbent route available behind the existing router until the comparison is complete. To roll back, route `/forgot-password` back to the incumbent and stop issuing new Infrai reset requests; already delivered links remain the responsibility of the system that issued them.

## Verification

The focused test uses a fake transport and checks the business result, including the exact reset-link email. Run it with:

```bash
python3 -m pytest -q tests/test_reset_service.py
```

No SDK is required for the example: the client is a plain Python HTTP boundary using the shared base URL.

## Before you deploy: Game Creator Password Reset

The code stays simple on purpose — here's what to set up before going live: The details below apply to Game Creator Password Reset.

**Account & key**

**Game Creator Password Reset:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Game Creator Password Reset: Email deliverability (required for real sending)**
- **Game Creator Password Reset:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Game Creator Password Reset:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Game Creator Password Reset:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.

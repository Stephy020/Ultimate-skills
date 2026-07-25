# Threat modeling in five minutes

Purpose: turn "build feature X" into a written list of `threat -> control -> where implemented` before code exists. Keep it short. A five-minute model that gets used beats a document that does not.

## Contents

- [Step 1: draw the data flow](#step-1-draw-the-data-flow)
- [Step 2: STRIDE prompts per boundary](#step-2-stride-prompts-per-boundary)
- [Step 3: abuse cases](#step-3-abuse-cases)
- [Step 4: rank and map to controls](#step-4-rank-and-map-to-controls)
- [Trust boundary catalogue](#trust-boundary-catalogue)
- [Worked example](#worked-example)

## Step 1: draw the data flow

In text, list every hop the data takes and mark the boundaries:

```
browser (UNTRUSTED)
  -> CDN/edge
  -> app server            <== boundary A: all input untrusted here
  -> auth check            <== boundary B: identity established
  -> business logic
  -> database              <== boundary C: query construction
  -> third-party API       <== boundary D: outbound, credentials leave
  -> response to browser   <== boundary E: output encoding, over-fetching
```

Every boundary needs: validation, authorization, or encoding. If a boundary has none of the three, that is the finding.

## Step 2: STRIDE prompts per boundary

| Threat | Prompt | Typical control |
|---|---|---|
| **S**poofing | Can someone claim to be another user/service/webhook sender? | Strong auth, signature verification, mTLS, audience checks |
| **T**ampering | Can input, IDs, prices, roles, tokens, or files be modified in transit or in the request body? | Server-side validation, integrity checks, never trust client-supplied price/role/ownership |
| **R**epudiation | Can a user deny doing this? Is there an audit trail? | Append-only audit log with actor, action, target, timestamp, request id |
| **I**nformation disclosure | What leaks in responses, errors, logs, timing, client bundle, URLs, metadata? | Field-level output filtering, generic errors, log redaction, constant-time compares |
| **D**enial of service | What is unbounded? Payload size, result set, regex, loops, file size, concurrency, cost per request | Limits everywhere, pagination caps, timeouts, rate limits, ReDoS-safe patterns |
| **E**levation of privilege | Can a user act as another user, another tenant, or as admin? Mass assignment of `role`/`isAdmin`? | Per-object authorization, allowlisted writable fields, server-derived identity |

## Step 3: abuse cases

For every user story, write the attacker's version. Concrete beats abstract.

| User story | Abuse case | Test to write |
|---|---|---|
| User updates their profile | User sets `role: "admin"` / `userId: <other>` in the body | Assert those fields are ignored/rejected |
| User uploads an avatar | 4GB file; SVG with `<script>`; `../../etc/passwd`; polyglot JPEG/HTML; 1000 uploads/sec | Size cap, type sniffing, random storage name, off-origin serving, rate limit |
| User views an invoice | Increments the id and views someone else's | 403 for non-owner, per-object check |
| User resets password | Enumerates emails via response timing/wording; reuses token; token in referrer | Uniform response, single-use expiring token, POST-only, no token in URL |
| Team invite | Invites themselves to another org; invite token guessable | Membership check on inviter, 128-bit random token |
| Search | `%` / regex / 10k-char input to melt the DB | Input length cap, escaped LIKE, query timeout |
| Webhook received | Attacker posts a fake event to the public endpoint | HMAC signature verification + timestamp window + replay cache |
| Anything with money | Negative quantity, integer overflow, currency confusion, price from client, double-submit | Server-side price lookup, integer money, idempotency key |
| AI/LLM feature | Prompt injection from page content/file, tool abuse, data exfil via markdown image | Untrusted content is data not instructions; allowlist tools; sanitize output; no secrets in prompt |

## Step 4: rank and map to controls

Rank by `likelihood x blast radius`, not by novelty. Fix in this order:

1. Anything reachable unauthenticated that reads or writes other users' data
2. Authorization gaps (IDOR/BOLA) - the most common real-world breach in web apps
3. Injection reaching a database, shell, or the DOM
4. Secret exposure (client bundle, logs, repo)
5. Everything else

Then write the table. This is the artifact the whole build hangs on:

```
| Threat                          | Control                                   | Implemented in            |
|---------------------------------|-------------------------------------------|---------------------------|
| Other tenant reads invoice      | orgId scoping in repository layer + test  | repo/invoices.ts:42       |
| Mass assignment of role         | Zod schema with explicit fields only      | api/profile.ts:18         |
| Brute force on login            | 5/min/IP + 10/hr/account, generic error   | middleware/rateLimit.ts   |
```

## Trust boundary catalogue

Treat as untrusted, always: request body, query string, path params, headers (including `Host`, `X-Forwarded-*`, `Origin`, `Referer`, `User-Agent`), cookies, uploaded files and their names/mime types, webhook payloads before signature check, third-party API responses, database content that originated from users, environment-provided URLs, LLM output, OCR/scraped/parsed content, QR/deep-link parameters, and anything from another microservice that is reachable by users.

Commonly forgotten boundaries:

- **Server -> your own database**: stored XSS lives here. Data written yesterday is untrusted today.
- **LLM output -> anything**: never feed model output into `eval`, a shell, SQL, `innerHTML`, or a tool call without validation.
- **Build time**: `postinstall` scripts, CI env vars, and dependency updates are code execution.
- **Admin surfaces**: internal tools usually have the weakest authz and the widest blast radius.
- **Background jobs / cron**: often skip the authorization layer that the HTTP route has.

## Worked example

Feature: "Let users share a document by link."

```
Assets: document contents, sharer identity, org membership graph
Actors: anonymous link holder, authenticated non-member, member, admin, crawler
Boundaries: browser->API, API->DB, API->email provider, share link->API

Threats
1. Guessable share token         -> 128-bit CSPRNG token, not sequential id, not uuidv1
2. Link leaks via Referer        -> token in path with `Referrer-Policy: no-referrer`, or POST exchange
3. Link never expires            -> default expiry + revoke endpoint + audit log
4. Search engines index the link -> `X-Robots-Tag: noindex`, no sitemap inclusion
5. Anonymous holder edits doc    -> share grants read scope only; scope checked per operation
6. Enumeration of tokens         -> rate limit + constant-time lookup + generic 404 for invalid/expired
7. Revoked user retains access   -> validate membership at request time, not at share time
8. Email invite spoofed          -> SPF/DKIM/DMARC, no attacker-controlled HTML in the mail body
```

Every numbered line becomes a control in code and, where feasible, a test.

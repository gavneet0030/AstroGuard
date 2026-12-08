# Authentication Guide

## Current status

Production authentication and authorization are **not implemented**. The
`/login` page is a presentation surface; it has no credential form or working
login/logout flow. API routes do not enforce user sessions or roles. There is
no token issuance, expiration, revocation, CSRF protection, or user provisioning
workflow. Do not expose this application as an authenticated service.

`JWT_SECRET`/`JWT_SECRET_KEY` configuration does not constitute an authentication
implementation. Do not add a shared hard-coded account or default password.

## Decision required before implementation

Select an approved identity provider and ownership model before changing API
contracts. Prefer an organization-managed OIDC provider when one is available;
this repository has no provider URL, client registration, credentials, or
authorized redirect origins configured. If locally managed accounts are
required, provision users through a reviewed administrative workflow and
implement password hashing, recovery and rate limiting rather than embedding
credentials in source or seed data.

## Acceptance requirements

The completed implementation must include:

- Login, logout, session expiry, revocation and secure renewal behavior.
- Authentication required by default for protected APIs.
- Explicit role/permission checks at the server boundary; UI visibility is not
  authorization.
- Least-privilege role assignment and a reviewed, auditable administrator
  bootstrap process with no baked-in credentials.
- Secure, HttpOnly, SameSite cookies or a documented equivalent. If cookies are
  used for state-changing requests, implement CSRF defenses and validate Origin.
- Exact CORS origins and credential settings consistent with the chosen
  session mechanism.
- Invalid credentials, expired/revoked sessions, unauthorized access,
  privilege-escalation, logout and CSRF regression tests.
- No tokens or credentials in logs, URLs, analytics, client-side storage, or
  browser-exposed `NEXT_PUBLIC_*` configuration.

## Operator checklist

1. Obtain approval for the identity provider, redirect URIs, role mapping and
   account recovery procedure.
2. Provision provider-side clients and secrets in a managed secret store.
3. Implement and review backend dependencies for every protected router.
4. Add frontend state handling without treating frontend checks as security.
5. Run the acceptance tests above and conduct an independent security review.
6. Verify logout/revocation and key rotation in a non-production environment.

No production identity provider or authentication credentials were available
or used during this verification.

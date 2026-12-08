# TLS Deployment Guide

## Current status

The repository does not configure a TLS reverse proxy, public hostname,
certificate, or certificate-renewal job. The local Compose ports are plain
HTTP. No domain or certificate is assumed, and no TLS handshake or renewal was
verified. Do not treat API security headers or CORS as transport encryption.

## Provisioning checklist

1. Obtain an operator-approved DNS name and confirm control of its DNS zone.
2. Select an approved reverse proxy/load balancer and certificate authority.
3. Provision a certificate using the organization's ACME HTTP-01/DNS-01 flow
   or its approved private CA. Keep private keys outside the repository and
   container image with restrictive filesystem/secret-store access.
4. Terminate TLS at the proxy, redirect HTTP to HTTPS, and proxy only to
   private backend/frontend listeners. Do not expose backend ports publicly.
5. Configure exact HTTPS CORS origins and secure-cookie policy after
   authentication has been implemented.
6. Validate the full certificate chain, hostname, protocol versions and
   security headers from an external client.
7. Test renewal in staging, alert before expiry, and confirm proxy reload after
   renewal without interrupting service.
8. Document certificate ownership, renewal credentials, incident response and
   rollback. Never commit certificates, private keys or ACME account secrets.

## Release gate

Record the approved hostname, proxy version/configuration, certificate issuer
and expiry, successful HTTPS check, HTTP redirect behavior and renewal dry-run
as deployment evidence. These values must be supplied by the deployment
operator; this guide intentionally contains no invented domain or certificate.

# Read-only fork

Only sensor and binary sensor platforms are loaded. The Clever backend client permits GET requests to installations and charging profiles only. Firebase authentication and token refresh still use POST; Firestore live data is read using GET.

This is an application-level restriction, not a server-side read-only credential. Protect the Home Assistant configuration and backups containing the refresh token. Do not export credentials to GitHub.

Historical charging import and reliable reconciliation after downtime are not implemented. Do not use the running totals for billing until validated.

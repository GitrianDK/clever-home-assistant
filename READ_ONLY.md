# Read-only fork

Only sensor and binary sensor platforms are loaded. The Clever backend client permits GET requests to installations and charging profiles only. Firebase authentication and token refresh still use POST; Firestore live data is read using GET.

This is an application-level restriction, not a server-side read-only credential. Protect the Home Assistant configuration and backups containing the refresh token. Do not export credentials to GitHub.

The integration reconciles every session currently returned by the authorized `active-transactions` Firestore collection, keyed by stable session ID, and persists per-session high-water marks through Home Assistant restore data. This can recover sessions that remain in that collection across a Home Assistant outage. Clever has not provided a documented history endpoint, and the collection's retention period is unknown, so sessions removed before the next successful poll cannot be recovered. The totals are not billing data.

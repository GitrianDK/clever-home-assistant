# Default read-only permissions

Read-only is enabled by default and creates no smart-charging control entity. The Clever backend client permits GET requests to installations and charging profiles. Firebase authentication and token refresh still use POST; Firestore live data is read using GET.

Charging control is an explicit integration option. When enabled, the client permits only timed smart-charging overrides for 60 or 180 minutes and the command to re-enable smart charging. It does not permit indefinite boost, departure-time changes, requested-energy changes, or any other backend writes. The select exposes only these three approved actions. The option never triggers commands on its own.

This is an application-level restriction, not a server-side read-only credential. Protect the Home Assistant configuration and backups containing the refresh token. Do not export credentials to GitHub.

The integration reconciles every session currently returned by the authorized `active-transactions` Firestore collection, keyed by stable session ID, and persists per-session high-water marks through Home Assistant restore data. This can recover sessions that remain in that collection across a Home Assistant outage. Clever has not provided a documented history endpoint, and the collection's retention period is unknown, so sessions removed before the next successful poll cannot be recovered. The totals are not billing data.

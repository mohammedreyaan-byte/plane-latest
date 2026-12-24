# Workbox security patch

`workbox-9f2f79cf.js` is a checked-in bundled Workbox routing build. Its source map identifies the source as `workbox-routing/Router.js` from Workbox 6.6.0 (`addCacheListener`). The bundle's `CACHE_URLS` message handler now rejects messages unless `event.origin` exactly matches the service worker registration scope origin.

The check is intentionally fail-closed: an empty or mismatched origin is rejected before the message data is read. Preserve this change when regenerating the Workbox bundle, and carry the same guard into the upstream `Router.addCacheListener` source used by the build. The adjacent source map should be regenerated with the bundle so source references remain accurate.

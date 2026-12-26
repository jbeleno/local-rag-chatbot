# Parcela API guide

Parcela is a fictional parcel-tracking service used as a sample document.

## Authentication

Every request carries an `X-Parcela-Key` header. Keys are created in the dashboard and expire after 180 days. A key can be read-only or read-write; read-only keys receive `403 PCL-201` when they try to create a shipment.

## Rate limits

The free plan allows 60 requests per minute and the business plan 600. When the limit is exceeded the API answers `429` with a `Retry-After` header in seconds. Bulk endpoints count as ten requests.

## Creating a shipment

`POST /v2/shipments` needs `origin`, `destination` and `weight_grams`. The optional `reference` field makes the call idempotent for 24 hours: repeating it returns the original shipment instead of creating a new one. Weights above 30,000 grams are rejected with `PCL-114`.

## Tracking

`GET /v2/shipments/{id}/events` returns events from newest to oldest, fifty per page. Pass the `cursor` from the previous response to get the next page. Events are kept for thirteen months.

## Webhooks

Register an HTTPS endpoint in the dashboard. Deliveries are signed with HMAC-SHA256 in the `Parcela-Signature` header. An endpoint that does not answer with a 2xx within five seconds is retried eight times over 36 hours and then disabled.

## Error codes

| Code | Meaning | What to do |
|---|---|---|
| PCL-101 | Malformed address | Check the postcode and the country code |
| PCL-114 | Parcel too heavy | Split the shipment |
| PCL-201 | Key without permission | Use a read-write key |
| PCL-309 | Label already printed | Void the label before editing |
| PCL-500 | Internal failure | Retry with exponential backoff |

## Versioning

Breaking changes ship in a new major version. The previous version keeps working for eighteen months after the announcement. Version 1 was switched off on 30 June 2025.

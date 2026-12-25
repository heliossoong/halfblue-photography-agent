# Engineering decisions

These decisions describe the historical HalfBlue team application. The offline replay renders selected classroom records with fixed plans and dialogue.

## Resolve the place before requesting a plan

A request for Moshanghua Park stopped in the location adapter. The provider returned the main park under a longer official name, alongside a bus stop and places inside the park. The exact-name filter left no confirmed destination, so the model received no planning request.

The adapter still prefers a normalized exact match. For a park alias it filters transit stops and accepts a parent only when the provider identifies it as a top-level park and a named child in the same city links the requested alias to that parent. A broad fuzzy name match could promote a similarly named stop or a sub-location. The route keeps the provider's official ID and asks the user for a district or full landmark name when it cannot confirm one destination.

The team retried the request and obtained one plan. Its composition and action advice still needed detail. The team checked ambiguous parks and absent or invalid parent evidence with targeted tests. The park card in this repository comes from the separate classroom recording.

## Batch the database waits and preserve the snapshot

Signed-in record prefetch needs an identity check with a shared row lock, followed by a read of saved records. Sending each SELECT separately incurs an intermediate client/server wait. A single joined statement can use a snapshot taken before the statement finishes waiting for the identity lock.

When libpq supports pipelining, the application sends both statements before waiting for results. PostgreSQL still executes them in order. Under Read Committed, the second statement takes a fresh snapshot after the lock, checks expiry and revocation again, and returns records that the client associates with the authorized profile. The transaction retains rollback and uses sequential reads when pipeline support is unavailable.

The team checked concurrency, rollback and isolation in a dedicated PostgreSQL setup. In the controlled test with 84 synthetic messages and 80 ms injected latency, opening history took a median of 722.9 ms before and 545.0 ms after the change, with five runs per variant. The timed action includes authentication and application reruns. The zero-injection comparison had two runs per variant and included slower actions as well as faster ones.

## Validate the model response at the application boundary

Python manages location candidates, weather and solar calculations, gear and conversation context. The team uses separate Dify workflows to draft a plan or review a trial photo. The plan validator checks required fields and candidate IDs against the supplied list. Review requires an observation, adjustments, a verification step and a confidence indication. Streamlit displays the structured result.

A historical controlled test sent malformed JSON. The parser stopped the invalid payload, while the UI stayed in the generating state. That failure showed the need for a visible terminal error with a retry path. The local replay validates sample photo uploads, reports when saved browser state cannot be read, and preserves its original plan after new input.

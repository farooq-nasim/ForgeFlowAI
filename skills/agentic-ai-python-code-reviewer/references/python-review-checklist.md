# Python Review Checklist

## Correctness

- Validate changed control flow and boundary conditions (`None`, empty, zero, negatives, large inputs).
- Confirm return types and exception behavior still match callers' expectations.
- Verify timezone-aware vs naive `datetime` usage.
- Check mutable default arguments, late-binding closures, and shared state pitfalls.
- Confirm dict/list/set mutation while iterating is safe.

## Data and I/O Safety

- Validate file/path handling, encoding assumptions, and atomic writes when needed.
- Check serialization/deserialization safety (`pickle`, `yaml.load`, custom loaders).
- Confirm SQL/query construction uses parameterization.
- Ensure network calls set explicit timeouts and retry policy is bounded.

## Concurrency and Lifecycle

- Check async code for forgotten `await`, blocking calls on event loop, and cancellation handling.
- Verify thread/process safety for shared caches, globals, and singletons.
- Confirm resources are closed (`with` contexts, DB sessions, sockets, temp files).

## API and Compatibility

- Verify request/response schema changes are backward compatible or versioned.
- Confirm renamed fields, changed defaults, and altered side effects are documented.
- Check migration paths for config/env/DB changes.

## Security and Observability

- Validate auth/authz checks on new or changed entry points.
- Check logs for secret leakage and excessive PII exposure.
- Confirm meaningful error logs and metrics on failure paths.

## Tests

- Ensure high-risk behavior changes have focused tests.
- Add regression tests for fixed bugs.
- Cover at least one negative/failure-path test for each critical branch.
- Validate mocks/stubs do not hide integration contract breaks.

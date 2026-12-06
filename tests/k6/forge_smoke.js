// k6 smoke test for the Vault Foundry REST API (R2 benchmark harness).
//
// Targets a TEST-PORT instance only — never the production ports.
// Start one first, e.g.:
//
//   VAULT_API_PORT=18787 python3 studio_service/vault_rest_api.py
//
// or pass a different test port explicitly:
//
//   k6 run -e K6_BASE_URL=http://127.0.0.1:18787 tests/k6/forge_smoke.js
//
// The script refuses to run against the production ports 8787/8790:
// if K6_BASE_URL names either, it fails fast before sending a request.
// Only /health and /forge/status are probed — forge endpoints are
// minutes-long by design and are never load-tested here.
//
// Thresholds: p(95) < 150 ms on /health (report :166). /forge/status
// carries no latency threshold: it probes live peers and its timing
// depends on whether they refuse (fast, ~0.04 s) or black-hole
// (~17 s), which is a property of the peers, not of this server.
//
// NOTE: k6 is not installed on the build VM, so this script could not
// be executed there; it is written to be runnable wherever k6 exists.

import http from 'k6/http';
import { check, fail } from 'k6';

const BASE_URL = __ENV.K6_BASE_URL || 'http://127.0.0.1:18787';
const FORBIDDEN_PORTS = [8787, 8790];

export const options = {
  vus: 1,
  iterations: 10,
  thresholds: {
    // p(95) < 150 ms on /health only; /forge/status is peer-dependent.
    'http_req_duration{endpoint:health}': ['p(95)<150'],
  },
};

function portOf(url) {
  const m = url.match(/:(\d+)(?:\/|$)/);
  return m ? parseInt(m[1], 10) : null;
}

export function setup() {
  const port = portOf(BASE_URL);
  if (FORBIDDEN_PORTS.includes(port)) {
    fail(`refusing to smoke-test production port ${port} (8787/8790 are forbidden; use a test port such as 18787)`);
  }
}

export default function () {
  const health = http.get(`${BASE_URL}/health`, { tags: { endpoint: 'health' } });
  check(health, {
    'health: status 200': (r) => r.status === 200,
    'health: status ok': (r) => r.json('status') === 'ok',
  });

  const status = http.get(`${BASE_URL}/api/v1/forge/status`, { tags: { endpoint: 'forge_status' } });
  check(status, {
    'forge/status: status 200': (r) => r.status === 200,
    'forge/status: has status field': (r) => typeof r.json('status') === 'string',
  });
}

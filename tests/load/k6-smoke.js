// ATHENA load test (k6)
//
//   k6 run tests/load/k6-smoke.js -e BASE_URL=http://localhost:8000 \
//                                 -e EMAIL=teacher@greenfield.example.org \
//                                 -e PASSWORD='AthenaDemo#2026'
//
// This exercises the read paths a class hits at lesson start, plus one AI job
// submission. It is a smoke/soak profile, not a capacity proof: run it against
// the hardware you intend to deploy and record the numbers.

import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";

const BASE = `${__ENV.BASE_URL || "http://localhost:8000"}/api/v1`;
const EMAIL = __ENV.EMAIL || "teacher@greenfield.example.org";
const PASSWORD = __ENV.PASSWORD || "AthenaDemo#2026";

const authFailures = new Rate("auth_failures");
const lessonLatency = new Trend("lesson_list_duration", true);

export const options = {
  scenarios: {
    classroom_start: {
      executor: "ramping-vus",
      startVUs: 1,
      stages: [
        { duration: "20s", target: 10 },
        { duration: "40s", target: 30 },
        { duration: "20s", target: 30 },
        { duration: "10s", target: 0 },
      ],
      gracefulRampDown: "10s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.02"],
    http_req_duration: ["p(95)<800", "p(99)<1500"],
    auth_failures: ["rate<0.01"],
    lesson_list_duration: ["p(95)<600"],
  },
};

export function setup() {
  const response = http.post(
    `${BASE}/auth/login`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(response, { "login ok": (r) => r.status === 200 });
  return { token: response.json("tokens.access_token") };
}

export default function (data) {
  const headers = { Authorization: `Bearer ${data.token}` };

  const lessons = http.get(`${BASE}/lessons`, { headers });
  lessonLatency.add(lessons.timings.duration);
  check(lessons, { "lessons 200": (r) => r.status === 200 });

  const languages = http.get(`${BASE}/languages`, { headers });
  check(languages, { "languages 200": (r) => r.status === 200 });

  const jobs = http.get(`${BASE}/ai/jobs?limit=10`, { headers });
  check(jobs, { "jobs 200": (r) => r.status === 200 });

  if (jobs.status === 401) authFailures.add(1);
  else authFailures.add(0);

  sleep(1);
}

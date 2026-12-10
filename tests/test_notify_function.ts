import { assertEquals } from "jsr:@std/assert@1";
import { buildPayload, shouldNotify } from "../supabase/functions/notify/index.ts";

const base = { id: 7, agent: "codex", action: "Bash", detail: "rm -rf build\nin lst-kit/", status: "pending" };

Deno.test("notifies only pending, non-logged rows", () => {
  assertEquals(shouldNotify(base), true);
  assertEquals(shouldNotify({ ...base, status: "approved" }), false);
  assertEquals(shouldNotify({ ...base, logged_only: true }), false);
  assertEquals(shouldNotify(undefined), false);
});

Deno.test("payload title and body", () => {
  assertEquals(JSON.parse(buildPayload(base)), {
    id: 7,
    title: "codex wants Bash",
    body: "rm -rf build\nin lst-kit/",
  });
  assertEquals(JSON.parse(buildPayload({ ...base, detail: null })).body, "");
});

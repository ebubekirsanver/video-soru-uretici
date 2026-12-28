import assert from "node:assert/strict";
import test from "node:test";
import { followJob } from "./jobs.ts";

const job = (status, extra = {}) => ({ job_id: "i", kind: "summary", video_id: "v", status, result_id: null, error: null, ...extra });
const failure = (kind) => Object.assign(new Error(kind), { kind });

/** Sırayla verilen yanıtları döndüren sahte sunucu. */
function server(...replies) {
  const get = async () => {
    get.calls += 1;
    const reply = replies.length > 1 ? replies.shift() : replies[0];
    if (reply instanceof Error) throw reply;
    return reply;
  };
  get.calls = 0;
  return get;
}

const follow = (get, seen = [], signal = new AbortController().signal) => followJob("i", get, (j) => seen.push(j.status), signal, 1);

test("iş bitene kadar sorulur ve her durum bildirilir", async () => {
  const seen = [];
  const result = await follow(server(job("queued"), job("running"), job("done", { result_id: "v" })), seen);
  assert.equal(result.result_id, "v");
  assert.deepEqual(seen, ["queued", "running", "done"]);
});

test("başarısız iş hatasıyla döner", async () => {
  const error = { status_code: 413, detail: "Bu video çok uzun." };
  assert.deepEqual((await follow(server(job("failed", { error })))).error, error);
});

test("sunucunun tanımadığı iş yarıda kalmış sayılır", async () => {
  assert.equal(await follow(server(job("running"), failure("not_found"))), "lost");
});

test("geçici bağlantı hatası izlemeyi bitirmez, sürekli hata bitirir", async () => {
  assert.equal((await follow(server(failure("network"), failure("server"), job("done")))).status, "done");
  const down = server(failure("network"));
  await assert.rejects(follow(down), { kind: "network" });
  assert.equal(down.calls, 6);
});

test("erişim hatası hemen bildirilir", async () => {
  const get = server(failure("no_access"));
  await assert.rejects(follow(get), { kind: "no_access" });
  assert.equal(get.calls, 1);
});

test("sayfa kapanınca sorma durur", async () => {
  const controller = new AbortController();
  const get = server(job("running"));
  const running = follow(get, [], controller.signal);
  setTimeout(() => controller.abort(), 15);
  await assert.rejects(running);
  const { calls } = get;
  await new Promise((resolve) => setTimeout(resolve, 15));
  assert.equal(get.calls, calls);
});

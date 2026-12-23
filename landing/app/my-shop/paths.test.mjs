import { test } from "node:test";
import assert from "node:assert/strict";
import { isShopFolder, newestDays, parseClip } from "./paths.ts";

test("shop folder accepts only what cloud_upload.safe() writes", () => {
  assert.equal(isShopFolder("nest_shop-1"), true);
  assert.equal(isShopFolder("../other"), false);
  assert.equal(isShopFolder(""), false);
  assert.equal(isShopFolder(42), false);
});

test("newest day folders first, test folder skipped", () => {
  assert.deepEqual(newestDays(["2026-12-21", "_test", "2026-12-23", "2026-12-22"], 2), ["2026-12-23", "2026-12-22"]);
});

test("clip file name gives time and kind", () => {
  assert.deepEqual(parseClip("shop", "ch2", "2026-12-23", "134501-theft.mp4"), {
    path: "shop/ch2/2026-12-23/134501-theft.mp4", camera: "2", date: "2026-12-23", time: "13:45:01", kind: "theft",
  });
  assert.equal(parseClip("shop", "ch2", "2026-12-23", "134501-theft.json"), null);
});

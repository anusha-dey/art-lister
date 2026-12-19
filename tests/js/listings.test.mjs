// Unit tests for the listing logic (node --test tests/js)
import test from "node:test";
import assert from "node:assert/strict";
import { normalize, nextId, refreshOverallStatus, sizeText } from "../../extension/lib/model.js";
import {
  cleanTags, etsyTitle, ebayTitle, fullDescription, listingFor, fillSuggestions, splitList, issuesFor,
  ETSY_TAG_COUNT, ETSY_TITLE_MAX, EBAY_TITLE_MAX,
} from "../../extension/lib/listings.js";

const SAMPLE = normalize({
  title: "Morning Tide", medium: "Acrylic", surface: "Stretched canvas", year: "2026", width: "16", height: "20",
  units: "in", price: "450", kind: "Original", framed: "N", signed: "Y", subject: "ocean, waves, sunrise",
  style: "Impressionist", colors: "blue, gold", description: "Painted after a dawn walk on the beach, when the water turned gold.",
});

test("ids and sizes", () => {
  assert.equal(nextId([]), "A0001");
  assert.equal(nextId(["A0001", "A0009", "junk"]), "A0010");
  assert.equal(sizeText(SAMPLE), "16 x 20 in");
});

test("tag cleaning", () => {
  const tags = cleanTags(["Ocean art!!", "ocean art", "a very long tag that goes on and on", "x".repeat(30), ...Array.from({ length: 20 }, (_, i) => `t${i}`)]);
  assert.equal(tags.length, ETSY_TAG_COUNT);
  assert.ok(tags.every((t) => t.length <= 20));
  assert.equal(tags[0], "Ocean art");
});

test("one title builds every site", () => {
  const art = { ...SAMPLE };
  assert.ok(etsyTitle(art).startsWith("Morning Tide | Original Acrylic Painting") && etsyTitle(art).length <= ETSY_TITLE_MAX);
  assert.ok(ebayTitle(art).startsWith("Original Morning Tide") && ebayTitle(art).length <= EBAY_TITLE_MAX);
  art.ebay_title_custom = "My own eBay title";
  assert.equal(ebayTitle(art), "My own eBay title");
  const desc = fullDescription(art);
  assert.ok(desc.startsWith(SAMPLE.description) && desc.includes("Size: 16 x 20 in") && desc.includes("signed by the artist"));
  const sa = listingFor(art, "saatchi");
  assert.equal(sa.title, "Morning Tide"); assert.equal(sa.category, "Painting"); assert.equal(sa.description, SAMPLE.description);
  const eb = listingFor(art, "ebay", "Jane");
  assert.equal(eb.specifics.Medium, "Acrylic"); assert.equal(eb.specifics.Signed, "Yes"); assert.equal(eb.specifics.Artist, "Jane");
  const et = listingFor(art, "etsy");
  assert.equal(et.width, "16"); assert.equal(et.signed, true); assert.equal(et.quantity, 1);
});

test("suggestions never overwrite her words", () => {
  const art = { ...SAMPLE, tags: "my tag" };
  const changed = fillSuggestions(art);
  assert.equal(art.description, SAMPLE.description); assert.ok(!changed.includes("description"));
  const tags = splitList(art.tags);
  assert.equal(tags[0], "my tag"); assert.equal(tags.length, ETSY_TAG_COUNT);
  const blank = normalize({ title: "Blue", medium: "Oil", subject: "sea" });
  fillSuggestions(blank, "Jane");
  assert.ok(blank.description.startsWith("Blue is an original oil painting by Jane."));
});

test("checks and overall status", () => {
  const bare = normalize({ title: "X" });
  assert.ok(issuesFor(bare, "ebay").some((i) => i.message === "Add a price."));
  const art = refreshOverallStatus({ ...SAMPLE, saatchi_status: "listed" });
  assert.equal(art.status, "listed");
  assert.equal(refreshOverallStatus({ ...SAMPLE, etsy_status: "sold" }).status, "sold");
});

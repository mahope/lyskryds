import assert from "node:assert/strict";
import { test } from "node:test";
import { directionsHtml } from "./directions.ts";

test("trin som nummereret liste med afstand", () => {
  const html = directionsHtml(
    [
      { tekst: "Kør ad Torvet", navn: "Torvet", m: 62 },
      { tekst: "Drej til højre ad Lindealleen", navn: "Lindealleen", m: 1682 },
    ],
    "den grønne rute",
  );
  assert.match(html, /<summary>Vejvisning for den grønne rute \(2 trin\)<\/summary>/);
  assert.match(html, /Kør ad Torvet<\/span><span class="d-dist">60 m/);
  assert.match(html, /Drej til højre ad Lindealleen<\/span><span class="d-dist">1,7 km/);
  assert.match(html, /Du er fremme/);
});

test("vejnavne escapes, og ét trin giver ingen liste", () => {
  assert.equal(directionsHtml([{ tekst: "Kør ad X", navn: "X", m: 5 }], "ruten"), "");
  assert.equal(directionsHtml(undefined, "ruten"), "");
  const html = directionsHtml(
    [{ tekst: "Kør ad <b>", navn: "<b>", m: 5 }, { tekst: "Fortsæt ad A&B", navn: "A&B", m: 5 }],
    "ruten",
  );
  assert.ok(!html.includes("<b>") && html.includes("&#60;b&#62;") && html.includes("A&#38;B"));
});

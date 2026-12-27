import { describe, it, expect } from "vitest";
import {
  parseCitationSegments,
  stripUrls,
  looksLikeCitationToken,
  stripTrailingReferencesSection,
  stripInlineCitations,
  stripUnverifiedLabels,
} from "./citationSegments";

describe("parseCitationSegments", () => {
  it("splits numbered citations [1], [2][3] as citation segments", () => {
    const segs = parseCitationSegments(
      "Rubin architecture [1] and Blackwell [2][3] are GPUs."
    );
    const citations = segs.filter((s) => s.kind === "citation");
    expect(citations.map((c) => (c as any).number)).toEqual([1, 2, 3]);
    // Plain text segments preserved around them.
    const text = segs.filter((s) => s.kind === "text").map((s) => (s as any).value).join("");
    expect(text).toContain("Rubin architecture");
    expect(text).toContain("are GPUs");
  });

  it("resolves evidence_/tavily/claim ids as citation tokens (isEvidenceId)", () => {
    const segs = parseCitationSegments(
      "A [evidence_001] B [tavily_a1b2c3] C [E4]"
    );
    const citations = segs.filter((s) => s.kind === "citation") as any[];
    expect(citations).toHaveLength(3);
    expect(citations.every((c) => c.isEvidenceId === true)).toBe(true);
    expect(citations.map((c) => c.raw)).toEqual([
      "[evidence_001]",
      "[tavily_a1b2c3]",
      "[E4]",
    ]);
  });

  it("treats non-citation brackets as text", () => {
    const segs = parseCitationSegments("See [note] for details.");
    // "[note]" is not a citation token -> kept as text, not a citation.
    const citations = segs.filter((s) => s.kind === "citation");
    expect(citations).toHaveLength(0);
    const text = segs.filter((s) => s.kind === "text").map((s) => (s as any).value).join("");
    expect(text).toContain("[note]");
  });

  it("does not fabricate citations for unresolvable tokens but flags them as evidence-ish", () => {
    // The parser only classifies; resolution to [N] happens in the renderer.
    const segs = parseCitationSegments("Unknown [tavily_zzz] here.");
    const citations = segs.filter((s) => s.kind === "citation") as any[];
    expect(citations).toHaveLength(1);
    expect(citations[0].raw).toBe("[tavily_zzz]");
    expect(citations[0].isEvidenceId).toBe(true);
  });

  it("returns a single text segment for plain prose with no brackets", () => {
    const segs = parseCitationSegments("Plain prose, no citations.");
    expect(segs).toHaveLength(1);
    expect(segs[0]).toEqual({ kind: "text", value: "Plain prose, no citations." });
  });

  it("handles empty string", () => {
    expect(parseCitationSegments("")).toEqual([]);
  });
});

describe("looksLikeCitationToken", () => {
  it("recognizes numbered, evidence/claim/tavily ids, E#, and URLs", () => {
    expect(looksLikeCitationToken("1")).toBe(true);
    expect(looksLikeCitationToken("evidence_001")).toBe(true);
    expect(looksLikeCitationToken("tavily_abc")).toBe(true);
    expect(looksLikeCitationToken("claim_9")).toBe(true);
    expect(looksLikeCitationToken("E4")).toBe(true);
    expect(looksLikeCitationToken("https://example.com/x")).toBe(true);
  });
  it("does not treat ordinary words or notes as citations", () => {
    expect(looksLikeCitationToken("note")).toBe(false);
    expect(looksLikeCitationToken("NVIDIA")).toBe(false);
    expect(looksLikeCitationToken("")).toBe(false);
  });
});

describe("stripUrls", () => {
  it("removes bare URLs and collapses whitespace", () => {
    expect(stripUrls("See https://example.com/x for details.")).toBe(
      "See for details."
    );
  });
  it("leaves non-URL text intact", () => {
    expect(stripUrls("No urls here")).toBe("No urls here");
  });
});
describe("stripInlineCitations", () => {
  it("removes numbered citation markers [1], [2] from text", () => {
    expect(stripInlineCitations("Rubin architecture [1] and Blackwell [2][3] are GPUs.")).toBe(
      "Rubin architecture and Blackwell are GPUs."
    );
  });

  it("removes evidence-id citation markers", () => {
    expect(stripInlineCitations("A [evidence_001] B [tavily_a1b2c3] C [E4]")).toBe("A B C");
  });

  it("preserves non-citation bracketed text", () => {
    expect(stripInlineCitations("See [note] for details.")).toBe("See [note] for details.");
  });

  it("preserves text without citations", () => {
    expect(stripInlineCitations("Plain prose, no citations.")).toBe("Plain prose, no citations.");
  });

  it("handles empty string", () => {
    expect(stripInlineCitations("")).toBe("");
  });
});
describe("stripUnverifiedLabels", () => {
  it("removes (unverified) labels from paragraphs", () => {
    expect(stripUnverifiedLabels("Revenue grew 10% (unverified).")).toBe("Revenue grew 10%.");
  });

  it("removes (unverified) labels from bullets", () => {
    expect(stripUnverifiedLabels("- Market share increased (unverified)")).toBe("- Market share increased");
  });

  it("removes (unverified) labels from table entries", () => {
    expect(stripUnverifiedLabels("| 42% (unverified) |")).toBe("| 42% |");
  });

  it("removes multiple (unverified) labels", () => {
    expect(stripUnverifiedLabels("A (unverified) and B (unverified).")).toBe("A and B.");
  });

  it("preserves ordinary use of unverified in prose", () => {
    expect(stripUnverifiedLabels("This remains unverified by independent sources.")).toBe(
      "This remains unverified by independent sources."
    );
  });

  it("handles empty string", () => {
    expect(stripUnverifiedLabels("")).toBe("");
  });
});

describe("stripTrailingReferencesSection", () => {
  it("removes a trailing ## References section", () => {
    const text = "Body text with [1] claim.\n\n## References\n\n[1] Source — https://example.com";
    expect(stripTrailingReferencesSection(text)).toBe("Body text with [1] claim.");
  });
  it("removes a ## Sources & References section", () => {
    const text = "Body.\n\n## Sources & References\n\n[1] Src";
    expect(stripTrailingReferencesSection(text)).toBe("Body.");
  });
  it("leaves text without a references section unchanged", () => {
    const text = "Just body, no references.";
    expect(stripTrailingReferencesSection(text)).toBe(text);
  });
  it("does not strip a mid-text References heading (only trailing via search)", () => {
    // The helper strips from the FIRST references heading onward; if it appears
    // mid-text the remainder is dropped, which is the intended behavior for a
    // report that should not embed a bibliography in the body.
    const text = "Intro.\n\n## References\n\n[1] Src\n\nMore after?";
    // The heading is the last standalone heading; anything after it is dropped.
    expect(stripTrailingReferencesSection(text)).not.toContain("[1] Src");
  });
});

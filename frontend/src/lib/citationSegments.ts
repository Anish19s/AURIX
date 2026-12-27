/**
 * Pure citation-token parsing for report prose.
 *
 * Splits a normalized report string into segments that are either plain text or
 * a citation token (a numbered `[N]`, or an evidence id such as
 * `evidence_001`/`tavily_<hash>`/`[E#]`).  Used by the report renderer so
 * citations can be rendered as clickable numbered references, and unit-tested
 * without a DOM.
 *
 * A token is treated as a citation when it:
 *   - is all digits (1-3 digits) => numbered citation [N], or
 *   - starts with evidence_ / claim_ / tavily_ / is E# / looks like a URL.
 * Bare URLs (not bracketed) are returned as text but flagged so callers can
 * strip them (they live in the References section).
 */

export type CitationSegment =
  | { kind: "text"; value: string }
  | { kind: "citation"; raw: string; number?: number; isEvidenceId: boolean };

export interface ParseOptions {
  /** Return true for a token that should be treated as a citation. */
  isCitationToken?: (token: string) => boolean;
}

export function looksLikeCitationToken(token: string): boolean {
  const t = token.trim();
  if (!t) return false;
  const low = t.toLowerCase();
  if (/^\d{1,3}$/.test(low)) return true;
  const ID_PREFIXES = ["evidence_", "claim_", "tavily_", "src-", "src_", "inv-", "doc-", "web-"];
  if (ID_PREFIXES.some((p) => low.startsWith(p))) return true;
  if (/^e\d+$/.test(low)) return true;
  if (low.startsWith("http://") || low.startsWith("https://")) return true;
  // anything with a path-like structure that is a url
  if (/^[^\s]*\.[^\s]*\/[^\s]*$/.test(low) && low.includes(".")) return true;
  return false;
}

export function parseCitationSegments(
  text: string,
  opts: ParseOptions = {}
): CitationSegment[] {
  if (!text) return [];
  const isCitation = opts.isCitationToken ?? looksLikeCitationToken;
  // Split on bracketed tokens; keep delimiters.
  const parts = text.split(/\[([^\]]*)\]/);
  const segments: CitationSegment[] = [];
  const pushText = (value: string) => {
    if (value) segments.push({ kind: "text", value });
  };

  parts.forEach((part, i) => {
    if (i % 2 === 0) {
      // Plain text (may contain bare URLs to strip downstream).
      pushText(part);
      return;
    }
    const inner = part;
    if (/^\d{1,3}$/.test(inner.trim())) {
      segments.push({
        kind: "citation",
        raw: `[${inner}]`,
        number: parseInt(inner, 10),
        isEvidenceId: false,
      });
      return;
    }
    if (isCitation(inner)) {
      segments.push({ kind: "citation", raw: `[${inner}]`, isEvidenceId: true });
      return;
    }
    // Non-citation bracket (e.g. prose) -> treat as text.
    pushText(`[${inner}]`);
  });

  return segments;
}

/** Strip a trailing markdown "## References"/"## Sources & References"
 * section so the executive summary does not duplicate the dedicated References
 * section rendered by the report component. */
export function stripTrailingReferencesSection(text: string): string {
  if (!text) return text;
  const match = text.match(/^#{1,4}\s*(?:References|Sources & References)\s*$/im);
  if (!match || match.index === undefined) return text;
  return text.slice(0, match.index).replace(/\s+$/, "");
}

/** Strip bare (unbracketed) URLs from a text segment. */
export function stripUrls(text: string): string {
  return text.replace(/https?:\/\/\S+/g, "").replace(/\s{2,}/g, " ").trim();
}

/**
 * Remove inline "(unverified)" qualifier labels from display text.
 * Display-layer transformation only — does not modify underlying data.
 * Only removes the parenthesized label form `(unverified)`; ordinary uses of
 * the word "unverified" in meaningful prose (e.g. "remains unverified") are
 * preserved.
 */
export function stripUnverifiedLabels(text: string): string {
  if (!text) return text;
  return text
    .replace(/\s*\(unverified\)\s*/gi, " ")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,;:!?])/g, "$1")
    .trim();
}

/**
 * Remove inline citation markers ([1], [2], evidence ids, etc.) from text,
 * preserving non-citation bracketed text and all other content.
 * Display-layer transformation only — does not modify underlying data.
 */
export function stripInlineCitations(text: string): string {
  if (!text) return text;
  const segments = parseCitationSegments(text);
  return segments
    .filter((s) => s.kind === "text")
    .map((s) => s.value)
    .join("")
    .replace(/[^\S\n]{2,}/g, " ")
    .trim();
}
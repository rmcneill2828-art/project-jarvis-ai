// The safety checker's state, in words (ESR-0063 WP10 C5-C7, EIP-ESR0063-010).
// One place for the wording, so Settings, first run, Children and safety and
// the sign-in warning always agree. The state comes from the checker's
// identity, never its name: `classifier` is `ollama_status`'s or
// `ollama_recommendation`'s `classifier`.

export const CHECKER_ADMIN_ROLE = "Administrator";

const UNKNOWN_TEXT = {
  not_running: "Ollama is not running, so JARVIS cannot check the safety checker.",
  not_downloaded: "The safety checker has not been downloaded.",
  unreadable: "JARVIS could not read the safety checker's details. Children and guests get no answers until it can.",
  needs_update: "JARVIS needs an update to use this safety checker. Children and guests get no answers until then.",
};

export const DIFFERENT_TEXT =
  "The safety checker on this computer is not the one JARVIS knows. Children and guests get no answers until it is downloaded again.";
export const NEEDS_UPDATE_TEXT = UNKNOWN_TEXT.needs_update;
export const ADDRESS_IGNORED_TEXT =
  "The Ollama address setting is not this computer, so the safety checker uses Ollama on this computer.";

// { ready, problem, text, offer } where problem is true when Child and Guest
// turns are refused because of the checker itself, and offer is "download",
// "download_again" or null.
export function checkerState(classifier) {
  // No report, or an older backend that reports the name only.
  if (!classifier?.state) {
    return classifier?.installed
      ? { ready: true, problem: false, text: "Installed and ready.", offer: null }
      : { ready: false, problem: false, text: UNKNOWN_TEXT.not_downloaded, offer: "download" };
  }
  if (classifier.state === "match") return { ready: true, problem: false, text: "Installed and ready.", offer: null };
  if (classifier.state === "different") {
    return classifier.needsUpdate
      ? { ready: false, problem: true, text: NEEDS_UPDATE_TEXT, offer: null }
      : { ready: false, problem: true, text: DIFFERENT_TEXT, offer: classifier.offer ?? "download_again" };
  }
  const text = UNKNOWN_TEXT[classifier.reason] ?? UNKNOWN_TEXT.unreadable;
  const problem = classifier.reason === "unreadable" || classifier.reason === "needs_update";
  return { ready: false, problem, text, offer: classifier.offer ?? null };
}

export function offerLabel(offer) {
  if (offer === "download_again") return "Download again";
  if (offer === "download") return "Download safety checker";
  return null;
}

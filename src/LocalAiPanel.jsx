import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { ADDRESS_IGNORED_TEXT, CHECKER_ADMIN_ROLE, checkerState, offerLabel } from "./checkerState.js";

// Local AI setup (ESR-0061 WP3c, EIP-ESR0061-003 6.9): is Ollama there, which
// model suits this computer, and fetching it. Functional and tested, not
// designed: WP4/WP5 restyle it and add first-run flow. JARVIS never installs
// Ollama; it only opens the download page and says what to do. Downloads are
// limited by the backend to a short list of models.

const MANAGER_ROLES = ["Administrator", "Adult"];

function percent(pull) {
  if (!pull || !pull.total) return 0;
  return Math.min(100, Math.floor((pull.completed / pull.total) * 100));
}

export function LocalAiPanel({ activeProfile, pullProgress, pullFinished, useWhenDoneRef, onPullFinishedHandled }) {
  const [status, setStatus] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  // Owned by the app when given one, so it outlives this panel being unmounted
  // by a view switch; a download's end that arrives while the panel is away is
  // acted on when it is shown again.
  const ownRef = useRef(null);
  const useWhenDone = useWhenDoneRef ?? ownRef;
  const canManage = MANAGER_ROLES.includes(activeProfile?.role);
  // Only an Administrator downloads the safety checker (ESR-0063 WP10 D-2).
  const canManageChecker = activeProfile?.role === CHECKER_ADMIN_ROLE;

  const refresh = useCallback(() => {
    setError(null);
    return Promise.all([invoke("ollama_status"), invoke("ollama_recommendation")])
      .then(([nextStatus, nextRecommendation]) => {
        setStatus(nextStatus);
        setRecommendation(nextRecommendation);
      })
      .catch((failure) => {
        setStatus(null);
        setRecommendation(null);
        setError(`Could not read the local AI status: ${failure}`);
      });
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh, activeProfile?.id]);

  // A finished download: say so if it failed, then re-read. Switching to the
  // downloaded model, when the person asked for that, is done by the app when
  // the download ends, whichever view is showing.
  useEffect(() => {
    if (!pullFinished) return;
    // refresh() clears the error, so the message is set once it has finished.
    refresh().then(() => {
      if (pullFinished.outcome === "failed") setError("The download did not finish. You can try again.");
      if (pullFinished.switchFailed) setError("The model downloaded, but JARVIS could not switch to it. Choose Use this model.");
    });
    if (onPullFinishedHandled) onPullFinishedHandled();
  }, [pullFinished, refresh, onPullFinishedHandled]);

  const pull = status?.pull;
  const downloading = Boolean(pull?.active);
  const live = downloading && pullProgress?.model === pull?.model ? { ...pull, ...pullProgress } : pull;

  const startDownload = (model, andUse) => {
    setBusy(true);
    setError(null);
    useWhenDone.current = andUse ? model : null;
    invoke("ollama_pull", { model })
      .then(() => refresh())
      .catch((failure) => {
        useWhenDone.current = null;
        setError(`Could not start the download: ${failure}`);
      })
      .finally(() => setBusy(false));
  };

  const cancelDownload = () => {
    useWhenDone.current = null;
    invoke("ollama_cancel_pull")
      .then(() => refresh())
      .catch((failure) => setError(`Could not cancel: ${failure}`));
  };

  const useModel = (model) => {
    setBusy(true);
    setError(null);
    invoke("ollama_use_model", { model })
      .then(() => refresh())
      .catch((failure) => setError(`Could not switch model: ${failure}`))
      .finally(() => setBusy(false));
  };

  const openDownloadPage = () => {
    invoke("open_ollama_download_page").catch((failure) => setError(String(failure)));
  };

  const checker = checkerState(recommendation?.classifier);
  const checkerOffer = offerLabel(checker.offer);
  const primary = recommendation?.primary;
  const fallback = recommendation?.fallback;
  const active = status?.activeModel;

  const modelAction = (model, isFallback) => {
    if (!model) return null;
    const isActive = model.tag === active;
    return (
      <div className="local-ai-model" key={model.tag}>
        <p>
          <strong>{isFallback ? "Smaller option" : "Recommended"}:</strong> {model.label}, {model.downloadGb} GB to
          download.
        </p>
        <p className="local-ai-note">{model.note}</p>
        {isActive ? (
          <p role="status">In use</p>
        ) : model.installed ? (
          <button type="button" onClick={() => useModel(model.tag)} disabled={!canManage || busy || downloading}>
            Use this model
          </button>
        ) : (
          <button
            type="button"
            onClick={() => startDownload(model.tag, true)}
            disabled={!canManage || busy || downloading || (!isFallback && recommendation?.diskOk === false)}
          >
            Download and use
          </button>
        )}
      </div>
    );
  };

  return (
    <section className="local-ai-panel" aria-labelledby="local-ai-heading">
      <h2 id="local-ai-heading">Local AI</h2>
      {!status && !error && <p>Checking this computer&hellip;</p>}
      {error && (
        <p className="conversation-error" role="alert">
          {error}
        </p>
      )}
      {status && !status.running && (
        <div className="local-ai-install">
          <p role="status">
            {status.installed
              ? "Ollama is installed but not running. Open Ollama, then check again."
              : "Ollama is not installed. JARVIS uses it to answer on this computer."}
          </p>
          {!status.installed && (
            <ol>
              {status.install.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          )}
          <div className="local-ai-actions">
            {!status.installed && (
              <button type="button" onClick={openDownloadPage}>
                Open download page
              </button>
            )}
            <button type="button" onClick={refresh}>
              Check again
            </button>
          </div>
        </div>
      )}
      {status?.running && (
        <div>
          <p role="status">
            Ollama {status.version} is running. Active model: {active}
            {status.activeModelInstalled ? "" : " (not downloaded yet)"}.
          </p>
          {status.modelSource === "environment" && (
            <p className="local-ai-note">The model is set by the JARVIS_OLLAMA_MODEL setting, which overrides this screen.</p>
          )}
          {recommendation && (
            <>
              <p className="local-ai-note">{recommendation.reason}</p>
              {recommendation.belowMinimum && (
                <p className="conversation-error" role="alert">
                  This computer is below the usual minimum, so answers may be slow.
                </p>
              )}
              {recommendation.diskOk === false && (
                <p className="conversation-error" role="alert">
                  Not enough free disk space for the recommended model: it needs about {recommendation.needsDiskGb} GB and{" "}
                  {recommendation.hardware.freeDiskGb} GB is free.
                </p>
              )}
              {modelAction(primary, false)}
              {fallback && modelAction(fallback, true)}
            </>
          )}
          {!canManage && <p className="local-ai-note">Only an Administrator or Adult profile can download or change models.</p>}
        </div>
      )}
      {recommendation?.classifier && (
        // The safety checker for Child and Guest profiles (ESR-0061 WP6b). Shown
        // whether or not the conversation's Ollama is running: in the installed
        // app the checker may use another address (WP10 C7; Antigravity M2). It is
        // downloaded like a model but never answers; without it, a Child or
        // Guest is told to ask a grown-up instead of being answered.
        <div className="local-ai-model local-ai-classifier" data-testid="safety-checker">
          <p>
            <strong>Safety checker for Child and Guest profiles:</strong> {recommendation.classifier.label},{" "}
            {recommendation.classifier.downloadGb} GB to download.
          </p>
          <p className="local-ai-note">
            {recommendation.classifier.note} Without it, JARVIS does not answer a Child or Guest profile: it asks
            them to ask a grown-up.
          </p>
          {/* WP10 C5: what the checker is, by identity, not name. */}
          <p role={checker.problem ? "alert" : "status"} className={checker.problem ? "conversation-error" : undefined}>
            {checker.text}
          </p>
          {recommendation.classifier.addressIgnored && <p className="local-ai-note">{ADDRESS_IGNORED_TEXT}</p>}
          {checkerOffer &&
            (canManageChecker ? (
              <button
                type="button"
                onClick={() => startDownload(recommendation.classifier.tag, false)}
                disabled={busy || downloading}
              >
                {checkerOffer}
              </button>
            ) : (
              <p className="local-ai-note">Only an Administrator can download the safety checker.</p>
            ))}
        </div>
      )}
      {downloading && (
        <div className="local-ai-progress">
          <p>Downloading {live.model}&hellip;</p>
          <div
            className="local-ai-bar"
            role="progressbar"
            aria-label="Model download progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent(live)}
          >
            <div className="local-ai-bar-fill" style={{ width: `${percent(live)}%` }} />
          </div>
          <p>{percent(live)}%</p>
          {canManage && (live.model !== (status?.classifier?.model ?? recommendation?.classifier?.tag) || canManageChecker) && (
            <button type="button" onClick={cancelDownload}>
              Cancel download
            </button>
          )}
        </div>
      )}
    </section>
  );
}

// Product analytics with PostHog. The only file that talks to PostHog.
//
// Off unless the server was started with POSTHOG_KEY (see /config.js).
// Privacy: we never send what people type, only which kind of search they used,
// the filters, and how many classes were found. No session recordings.

const config = window.APP_CONFIG || {};
let ready = false;

export function startAnalytics() {
  if (!config.posthogKey || ready) return;
  const script = document.createElement("script");
  script.src = "vendor/posthog/array.js";
  script.onload = () => {
    window.posthog.init(config.posthogKey, {
      api_host: config.posthogHost,
      autocapture: false,              // only the events below, so the data stays clean
      capture_pageview: true,
      disable_session_recording: true,
      person_profiles: "identified_only",
    });
    ready = true;
  };
  document.head.append(script);
}

// Safe to call any time: does nothing when analytics is off or still loading.
export function track(event, properties = {}) {
  if (ready && window.posthog) window.posthog.capture(event, properties);
}

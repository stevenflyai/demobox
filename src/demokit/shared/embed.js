// For a demo page shown inside the DemoBox hub.

// Calls apply(lang) when the hub's language menu changes, so the page switches in place and keeps its state:
// reloading the frame would end a live call and drop results that cost money to produce.
export function onHubLanguage(apply) {
  window.addEventListener('message', (e) => {
    if (window.parent === window || e.source !== window.parent) return;
    if (!/^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(e.origin)) return;
    if (e.data?.type === 'demobox.lang' && typeof e.data.lang === 'string') apply(e.data.lang);
  });
}

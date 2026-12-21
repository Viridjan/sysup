// Tor Browser preferences, applied at every start (prefs.js is rewritten each session).
// Linked by sysup (dotset package torbrowser, stowed --no-folding).

// Save dialogs: Tor's own GTK picker. The portal one delegates to Nautilus, which
// crashed on every request (2026-12-12), so PDFs could not be downloaded.
user_pref("widget.use-xdg-desktop-portal.file-picker", 0);
// Security level: Standard.
user_pref("browser.security_level.security_slider", 4);
// Connect to Tor at start without the connect screen.
user_pref("torbrowser.settings.quickstart.enabled", true);

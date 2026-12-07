# Consolidated source acceptance — 0.4.0 RC1

2026-12-07, Windows 11, Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, Node.js 24.20.0,
Microsoft Edge (Chromium) 158.0.4370.61.

| Check | Result |
|---|---|
| Installed wheel, package assets, CLI and Python/JS integration | PASS (26/26) |
| Static Web build | PASS |
| Offline packed desktop and standalone mobile browser playback | PASS (2 cases) |
| Static desktop/mobile and standalone browser encode/download/playback | PASS (3 cases; zero external requests, page/CSP errors) |
| Visual/accessibility invariants | PASS (5 viewports; bundled fonts, control size, contrast, keyboard focus, reduced motion, 200% mobile text) |
| Standalone MP3 helper tests using synthetic PCM | PASS (3/3) |
| Original vendored LAME archive SHA-256 | PASS |
| Native LAME compilation and MP3 decoder comparison | NOT RUN on this host (no POSIX C build toolchain) |

The workbench and WDE2 bitstream are unchanged from the approved source snapshot.
The independent LAME research module retains its opt-in extreme policy, upstream
source and license. The Linux/macOS native MP3 workflow is configured but remote
CI success must be checked on GitHub after publishing. Browser acceptance is
headless digital playback, not physical speaker measurement or listener assessment.

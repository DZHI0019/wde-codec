# Security considerations

WDE2 files are untrusted data. The reference readers validate dimensions, length, frame encoding and resource limits, but do not authenticate content. The browser workbench keeps audio on-device and does not autoplay. The static deployment applies CSP and does not contain an upload endpoint.

This is an engineering release candidate, not a formal security certification. Report suspected parser issues privately to the project owner through an agreed channel. A public disclosure channel has not yet been selected; do not publish working exploit code.

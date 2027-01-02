# Hello World

This is a skeleton, meant to demonstrate the minimum code required to create a
functional applet.

The original files in this directory are dedicated to the public domain under
[CC0 1.0 Universal](LICENSE).
Copy or adapt them without attribution. This dedication covers the template;
the SDK and shared build files it uses have their own license terms.

The native firmware draws the greeting. This Makefile selects
`OS3K_CRT = minimal`: the entry only dispatches messages, and a normal
linker-script assertion rejects any applet RAM. No SDK terminal renderer,
escape parser or input buffer is linked. The current native build uses
272 bytes of flash and zero declared applet RAM; stack and firmware-owned
state are separate.

Use `make OS3K_CRT=full` for normal initialization (372 flash bytes here).
To enable SDK font/scrolling behavior, build with
`make OS3K_CRT=full OS3K_TERMINAL=1`. SDK terminal stream functions also need full
startup because they introduce SDK RAM state.

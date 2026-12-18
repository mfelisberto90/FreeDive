# Third-party notices

FreeDive installs and builds on the following projects. They are not bundled in this repository; the installer
fetches them with pip.

## Freefall

FreeDive depends on Freefall, pinned to commit `8fc22dd0255aebf05d1aa777dd2920ebdcdd472a` (tag v0.3.0), from
<https://github.com/walidboulanouar/freefall>. FreeDive imports its command parser, safety gate, kill switch,
event planner, screen capture and Windows input modules, and on macOS starts its MCP server. FreeDive is an
independent project and is not affiliated with or endorsed by Freefall or its authors.

```
MIT License

Copyright (c) 2026 Freefall contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Other dependencies

| Package | License | Used for |
|---|---|---|
| python-xlib 0.33 | LGPL-2.1-or-later | X11 input and pointer on Linux (installed as a separate package, unmodified) |
| six 1.17.0 | MIT | python-xlib dependency |
| mss, Pillow, mcp and the rest | see each package | installed by Freefall with its own exact pins |

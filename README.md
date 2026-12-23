<div align="center">

<img src="assets/snip300.png" width="120" alt="Snip300 logo">

# Snip300

**300 dpi snip + 1000 dpi basic drawing**

[![Version](https://img.shields.io/github/v/release/sinemguntepe/Snip300?label=version)](https://github.com/sinemguntepe/Snip300/releases/latest)
[![Licence](https://img.shields.io/github/license/sinemguntepe/Snip300?label=licence)](LICENSE)

<img src="assets/screenshots/preview.png" width="820" alt="Preview window: a snip with an ellipse, an arrow and a text drawn on it">

## Download

| | |
|---|---|
| **Installer** | [Snip300-Setup-v1.3.1.exe](https://github.com/sinemguntepe/Snip300/releases/download/v1.3.1/Snip300-Setup-v1.3.1.exe) (21 MB) |
| **Portable** | [Snip300-v1.3.1.zip](https://github.com/sinemguntepe/Snip300/releases/download/v1.3.1/Snip300-v1.3.1.zip) (26 MB) |

The installer adds Snip300 to the Start menu and to the list of installed apps, without administrator rights.
For the portable version, extract the zip and run `Snip300.exe`. Python is not needed for either.

[All releases](https://github.com/sinemguntepe/Snip300/releases) · [Run with Python](#installation-with-python) · [Usage](#usage)

</div>

> [!NOTE]
> The program and its installer are not digitally signed, so SmartScreen or an antivirus program may show a warning.

<table align="center">
<tr>
<td align="center" width="25%"><h3>300 dpi</h3>screen snips<br><sub>PNG, TIFF, JPG, PDF</sub></td>
<td align="center" width="25%"><h3>1000 dpi</h3>simple drawings<br><sub>or vector PDF</sub></td>
<td align="center" width="25%"><h3>1063 / 2244 px</h3>single column / full page<br><sub>90 mm / 190 mm</sub></td>
<td align="center" width="25%"><h3>Offline</h3>works without internet<br><sub>MIT licence</sub></td>
</tr>
</table>

## Why Snip300

Academic articles often need screen snips at 300 dpi resolution, so Snip300 was designed differently
from the snipping app that comes with the computer. It captures the region of the screen you select and
saves it at 300 dpi, at the **photograph (color or grayscale)** sizes of especially academic article figures.
The program also lets you make simple drawings at **1000 dpi**.

| Image type | Accepted formats | Minimum resolution | Single column | Full page |
|---|---|---|---|---|
| Photograph (color or grayscale) | TIFF, JPG, PNG | 300 dpi | 1063 px | 2244 px |

Academic journals usually ask for these widths (1063 px for a single column, 2244 px for a full page), so
the current pixel sizes follow them; new sizes may be added in later versions.

## Features

<table>
<tr>
<td width="50%"><img src="assets/screenshots/drawing.png" alt="Drawing window with a simply supported beam"><br><b>Draw on a blank page</b><br>Lines, arrows, shapes and text, saved at 1000 dpi or as vector PDF. Column widths, A4 and A3.</td>
<td width="50%"><img src="assets/screenshots/preview-light.png" alt="Preview window in light mode"><br><b>Mark up a snip</b><br>Pen, highlighter, arrows, shapes, text and crop, right after the snip. Dark and light mode.</td>
</tr>
</table>

- **Exact sizes:** choose single column or full page; the pixel size, the printed size and the scale are shown before you save.
- **Clear warnings:** the program tells you when a snip has to be enlarged to reach the width.
- **Open existing files:** PNG, JPEG, TIFF and PDF open in the preview; draw on them, crop them, save them at 300 dpi.
- **Editable later:** save as an editable `.snip300` drawing to reopen it and change the marks.
- **One shortcut:** `Alt+S` captures the whole monitor while the program is running.
- **Zoom:** mouse wheel, or type a percentage.

## Installation with Python

1. Download and install Python 3 from https://www.python.org/downloads/.
   During installation, tick **"Add python.exe to PATH"**. The "tcl/tk and IDLE" option is selected
   by default; keep it.
2. Copy this folder anywhere on your computer.

## Running

- Double-click **`run.bat`**. On the first run it installs the required packages (Pillow, mss, pycairo,
  sv-ttk, pypdfium2) itself.
- **`create_shortcut.bat`** puts a **Snip300** shortcut on the desktop and in the Start menu; type
  "Snip300" in the Start menu search to start the program. Run it again if you move the folder.

### Optional: build the `.exe` yourself

- Double-click **`build_exe.bat`**. When it finishes, `dist\Snip300.exe` is created.
  You can move this file anywhere or put a shortcut on the desktop; it no longer needs Python.
- **`build_setup.bat`** makes the installer (`dist\Snip300-Setup-v1.3.1.exe`). It also needs
  [Inno Setup 7](https://jrsoftware.org/isinfo.php).
- SmartScreen or an antivirus program may warn about unsigned `.exe` files.

## Usage

1. Choose a **Mode**: *Rectangle* (select an area with the mouse) or *Full screen* (the monitor the
   mouse pointer is on).
2. Choose a **Delay** if needed (0, 3, 5, 10 s), for example to capture an open menu.
3. Press **＋ New** (or `Ctrl+N`). The screen freezes and darkens. While a preview window is open, the
   **＋** icon at the far left of its toolbar also takes a new snip.
4. Drag over the area with the mouse. The pixel size appears next to the selection.
   `Esc`, a click without dragging, or a right-click cancels.
5. In the preview window, choose the **output width**:
   - **Single column (90 mm) – 1063 px**
   - **Full page (190 mm) – 2244 px**
   - **Original size** (pixels unchanged; only the 300 dpi information is written)
6. The information line shows the pixel size of the snip and of the output, the printed size at
   300 dpi (cm), and the scale (e.g. `scale 0.55×` reduction, `scale 1.66×` enlargement).
7. **Save** (the disk icon at the right end of the toolbar, or `Ctrl+S`): PNG (default), TIFF, JPG
   or PDF. A file name is suggested automatically:
   `Snip300_YYYY-MM-DD_HH-MM-SS.png`. The program remembers the last folder you used.
8. **Copy** (the copy icon at the right end, or `Ctrl+C`): to paste into Word and other programs.
9. **Zoom** (preview window): the **mouse wheel** zooms in and out around the mouse pointer. The
   **− / +** buttons and the percentage at the bottom right do the same; 100% means one snip pixel per
   screen pixel (from 25% of the fitted size up to 1600%). You can also click the percentage, type a value (e.g. 100)
   and press **Enter**. **`Ctrl+E`** fits the snip to the window again. When zoomed in, drag with the **middle mouse button** (wheel) to
   move the picture. Zooming changes only the view, not the saved file.
10. **Full screen with one shortcut:** while the program is running, **`Alt+S`** captures the monitor the
    mouse pointer is on, also when you are working in another program. It ignores the Mode and Delay
    settings. Other programs do not receive `Alt+S` while Snip300 is running. If another program already
    uses the shortcut system-wide, it is not taken over and the main window does not mention it.
11. **Close the preview:** **`Esc`** closes the preview window and returns to the main window. If there are
    unsaved marks, the program asks first. If a crop is waiting, the first `Esc` cancels only the crop.

### Appearance

- The program is in English only and has a **dark** and a **light mode** (Sun Valley theme, `sv-ttk`). The sun / moon
  button in the main window switches between them; open windows change at once and the choice is remembered.
- In dark mode, where the system supports it, the main window has the translucent Mica background. The preview and
  drawing windows are dark but not transparent, so the snip and the drawing keep their true colors on
  screen.
- The main window is compact: **＋ New / Draw / Open** on the first row, **Mode**, **Delay** and the light / dark button on
  the second.
- If `sv-ttk` is not installed, the program runs with the standard system look.

### Marking up and drawing

When you take a snip, the toolbar appears right away at the top of the preview window. The **Draw** button in the main window opens a blank page with the same tools. Hover
over an icon to see its name.

- **Tools:** Select, Pen, Highlighter, Line, Arrow, Rectangle, Ellipse, Text, Eraser, Crop (snips only).
- **Color:** click the color box; a palette of 8 colors and "More…" opens. The pen and the highlighter
  remember their colors separately (the highlighter starts yellow and translucent).
- **Width:** 0.5 to 10 pt for the pen and shapes; 2 / 4 / 8 / 12 pt for the highlighter. Width and text
  size are printed sizes.
- **Line style:** solid, dashed or dotted (pen, line, arrow, rectangle, ellipse).
- **Fill** (rectangle and ellipse): "No fill", one of the 8 colors or "More…". The fill is opaque and covers what was
  drawn before it; the outline keeps its own color.
- **Order:** right-click a shape and choose **Bring to front** or **Send to back**, or select it and press `Page Up` or
  `Page Down`. For example, send a filled box behind a text it covers.
- **Straight lines:** hold **Shift** while drawing a line or an arrow to keep it horizontal or vertical.
- **Page size** (Draw window): single column (90 mm), full page (190 mm), **A4** or **A3**, portrait or
  landscape. An A4 or A3 page is shown whole; the mouse wheel zooms, `Ctrl+E` fits the page again and the
  middle mouse button moves it. The zoom percentage is at the bottom right and can be typed there too; 100% is about
  the printed size. The 90 mm and 190 mm pages always fill the window width.
- **Rotate page** (A4 and A3): turns the page and everything on it 90° clockwise. **Undo** turns it back.
- **Text:** click and type; **Enter** finishes, **Shift+Enter** starts a new line, **Esc** cancels. Font:
  Arial, Times New Roman or Courier New; text size 6–14 pt (warning below 7 pt). Double-click a text to change it.
- **Turning a text:** select it and drag the round handle above it (it settles at right angles; hold **Shift** for
  15° steps), or choose an angle from the toolbar. The angle is clockwise. An angle chosen before typing applies to
  the new text.
- **Editing:** click a shape to select it. This also works while a drawing tool is active: a click on a shape selects
  it, and the tool stays active, so the next drag draws again. Drag a selected shape by its line (a text anywhere) to
  move it, press `Delete` or `Backspace` (or right-click it and choose **Delete**) to delete it. The color, width, line style, fill or font of the selected shape can be
  changed from the toolbar. With the Select tool, a click anywhere inside a rectangle or an ellipse selects it too.
- **Selecting several shapes:** with the Select tool, hold the left mouse button and drag a frame around them; the
  shapes completely inside the frame are selected. They can be moved, deleted, restyled or reordered together, and one
  **Undo** takes the change back.
- **Eraser:** deletes the shapes it passes over. **Clear all** (trash can) deletes every mark. Both come
  back with **Undo** (`Ctrl+Z`); **Redo** is `Ctrl+Y`.
- **Crop:** drag over the part of the snip you want to keep; the rest darkens. **Enter** or ✓ crops, **Esc**
  or ✗ cancels. **Undo** (`Ctrl+Z`) brings the cropped part back. Marks move with the picture; marks outside
  the kept area are not deleted, they just do not appear in the output. There is no crop on the blank page.
- **When the window is enlarged** the picture grows too (small snips at most 2×), and the toolbar icons
  grow with the window width (at most 1.35×).
- **Save / Copy:** the icons at the right end of the toolbar, or `Ctrl+S` / `Ctrl+C`.
  - Snip: the chosen output width at 300 dpi; marks are drawn at that resolution. Formats PNG, TIFF,
    JPG and PDF (in the PDF the snip is embedded at 300 dpi and the marks stay vector). Without marks the
    file is the same as before.
  - Blank page: PNG/TIFF/JPG at **1000 dpi** (single column 3543 px, full page 7480 px), PDF vector; the
    height is cut to the drawing (2 mm at the top and bottom). A4 (8268 × 11693 px) and A3
    (11693 × 16535 px) are saved as whole pages; an uncompressed A3 TIFF is about 580 MB.
  - To change the marks later, save once more and choose **Editable drawing (Snip300)** as the file type in the
    save window. Open this `.snip300` file with **Open** (`Ctrl+O`) in the main window. In other file types
    the marks become part of the picture. The program writes no extra file.
- **Open** (`Ctrl+O`, main window): `.snip300` drawings, PNG, JPEG, TIFF and PDF.
  - A picture opens at its own pixel size, with **Original size** selected. The output is always 300 dpi, so check
    the printed size on the information line, especially for files with another dpi.
  - A PDF page is turned into a picture at 300 dpi. If a PDF or TIFF has several pages, the program asks which
    page to open. Password-protected PDF files are not opened.
  - Transparent parts become white. Pictures over 200 million pixels are not opened.
- If you close the window or take a new snip while there are unsaved marks, the program asks
  (Save / Don't save / Cancel).

### Information written to the file

- In all formats the resolution is written as **300 dpi**
  (PNG: `pHYs` = 11811 pixels/metre; TIFF: `XResolution/YResolution` = 300, unit inch;
  JPG: JFIF density = 300, unit inch).
- The color mode is RGB. TIFF is saved uncompressed, JPG at quality 95.
- Resizing uses classic Lanczos interpolation; no AI-based upscaling is used.

## Warnings and limits

- **Enlarging adds no detail.** If the snip is narrower than the target width, the program enlarges
  it and shows an orange warning (e.g. "The image will be enlarged 1.66×…"). The file meets the
  pixel and dpi requirement, but it is no sharper than the screen. For a better result, zoom in on
  the source (PDF, drawing, model) on screen and capture it again; the image is then reduced when
  saved.
- With **Original size** selected, the program warns if the width is below 1063 px.
- **Line drawings:** if an image consists mainly of lines and text, the journal may treat it as a
  "bitmapped line drawing", for which 1000 dpi (3543 px for a single column) is required. This
  program saves snips only to the 300 dpi photograph requirement. You can draw simple diagrams in the
  program's **Draw** window and save them as 1000 dpi PNG/TIFF/JPG or vector PDF; for drawings made in
  other programs, exporting vector output (PDF/EPS) directly from that program is more suitable.
- **Clipboard:** 300 dpi is written into the header of the image placed on the clipboard; there is
  no guarantee that the receiving program uses it. Use **Save** for the file you submit to the
  journal.
- **Display scaling** (125 %, 150 % …): the program is expected to capture the monitor's real pixels
  (the process is made DPI-aware before the window opens).
- If an unexpected error occurs, the program shows an error message and writes the details to
  `%TEMP%\snip300_error.log`.

## Test status

- The automated tests cover size calculation, warnings, writing 300 dpi in three formats, multiple
  monitors (including a second monitor with negative coordinates), area selection, the markup tools,
  cropping, saving, drawing files and the logo.
- A saved PNG was also read independently with ImageMagick: 118.11 pixels/cm (= 300 dpi).

### For developers

```bat
py -3 -m pip install -r requirements.txt pytest
py -3 -m pytest -q
```

This command also runs three system tests (DPI awareness, virtual screen size, clipboard); they are
skipped on Linux. The clipboard test replaces the current clipboard content with a small test image.

Files:

| File | Purpose |
|---|---|
| `snip300.py` | User interface (main window, selection screen, preview) |
| `snip_core.py` | Size calculation, warnings, saving at 300 dpi |
| `snip_platform.py` | Screen capture, monitors, DPI awareness, clipboard, `Alt+S` shortcut |
| `snip_i18n.py` | Text table (English) and decimal format |
| `snip_theme.py` | Dark and light mode, Mica background, title bars |
| `snip_drawing.py` | Drawing model: shapes, undo/redo, output size, `.snip300` format |
| `snip_render.py` | File renderer (cairo): PNG/TIFF/JPG and vector PDF |
| `snip_open.py` | Opening PNG, JPEG, TIFF and PDF files |
| `snip_draw.py` | Blank page window |
| `snip_markup.py` | Shared markup part: toolbar and canvas |
| `snip_icons.py` | Icons drawn by the program, tooltips |
| `tests/` | Automated tests |
| `installer/` | Recipe of the installer and the licence texts shipped with it |
| `assets/` | Logo: `snip300.png` (README) and `snip300.ico` (shortcut, `.exe`); `screenshots/`: pictures in this README |
| `LICENSE` | MIT licence text |

## Author

Sinem Guntepe

This program was developed on Windows 11 with the assistance of Claude Code (Anthropic).

## Libraries and licences

The program's code was not taken from another project.

Libraries used and their licences:

| Library | Used for | Licence |
|---|---|---|
| Python and Tkinter | Language and user interface | PSF License (Tcl/Tk, used by Tkinter: BSD-style Tcl/Tk licence) |
| Pillow | Image processing and saving | MIT-CMU |
| mss | Screen capture | MIT |
| pycairo (cairo) | File and screen rendering, PDF | LGPL-2.1 or MPL-1.1 |
| pypdfium2 (PDFium) | Opening PDF files | Apache-2.0 or BSD-3-Clause (PDFium: BSD-3-Clause / Apache-2.0 and bundled parts) |
| sv-ttk (Sun Valley ttk theme) | Dark and light theme | MIT |
| Inno Setup | Building the installer only | Inno Setup License |
| PyInstaller | Building the `.exe` only | GPLv2 or later, with a special exception for the programs it builds |
| pytest | Tests only | MIT |
| pypdf | Tests only (PDF checks) | BSD-3-Clause |

The icons and the logo are drawn by the program itself with Pillow (`snip_icons.py`); no external icon files
are used. The logo files in `assets/` are generated from that code (`py -3 snip_icons.py`). The logo text is
drawn with Arial Bold, or with Pillow's own font where Arial is not available.

If the `.exe` is distributed, the licence texts of the libraries above should be included with it
(PyInstaller puts these libraries inside the `.exe`). The installer and the release zip include them.

## Licence

MIT — see [LICENSE](LICENSE).

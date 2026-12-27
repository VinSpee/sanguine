# Sanguine brand kit

Direction: One bit. Black, white, and one red on a 16 by 16 pixel grid.

## Assets

- `mark.svg` holds the flat mark on a 24 by 24 rounded tile (`#F2F1EE`) with a 16 by 16 pixel drop half filled with a red (`#CC0000`) checker.
- `wordmark.svg` holds the vector wordmark set in Pixelify Sans 600 (`#0B0B0B`).
- `Sanguine.icns` holds the macOS app icon built from the rendered mark across 16 to 1024 px sizes, installed into `Sanguine.app/Contents/Resources/` by `tools/install.sh`.
- `menubar/` holds the three 18 by 18 pt menu bar template glyphs (`sanguine-offTemplate`, `sanguine-peekTemplate`, `sanguine-onTemplate`) in `@1x` (18 px), `@2x` (36 px), and SVG source. Off is the pixel drop outline, True color peek adds the lower-half pixel checker, and Mode on is the solid pixel drop.
- `colors.md` holds the interface palette and the six mode whites from `core/look.blood`.
- `voice.md` holds the one-page voice guide with the hook and sample lines.
- `fonts/` holds the unchanged webfont files and their SIL Open Font License 1.1 notices:
  - `pixelify-sans.woff2` (`pixelify-sans.OFL.txt`) for display
  - `instrument-sans.woff2` (`instrument-sans.OFL.txt`) for body text
  - `dm-mono.woff2` (`dm-mono.OFL.txt`) for code and numbers

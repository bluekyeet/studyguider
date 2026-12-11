# StudyGuider branding

`icon.png` and `wordmark.png` are the user-supplied originals, moved from `docs/`.
Keep these originals intact. Website-sized PNGs live in `server/branding/`;
Android launcher sizes live in `android/app/src/main/res/mipmap-*/`.

The wordmark derivative crops the original background to its central artwork.
The README uses that derivative as its repository banner. GitHub's repository
social-preview image is a separate repository setting, not configured by these files.

The Android launcher icon is adaptive: `scripts/make_adaptive_icon.py` lifts the
cap and book off `icon.png`'s tile into `mipmap-*/ic_launcher_foreground.png`,
and `res/drawable/ic_launcher_background.xml` redraws the tile's gradient, so
launchers that mask icons show it full-bleed instead of on a white square.
The plain `ic_launcher.png` files remain for launchers that ignore adaptive icons.

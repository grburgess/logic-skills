# Soundtoys in Logic: settings can be read and set by script, except plug-ins inside an EffectRack (2026-12-24)

Mind map node `learning-soundtoys-in-logic-2026-12-24`.

Tested live on a throwaway copy, Logic 13.0.1, Soundtoys 5.5.5 (self-graded). Full guide: logic-skills/skills/logic-mix/references/soundtoys.md.

- Read and written: EchoBoy, Decapitator, SuperPlate, Radiator. EffectRack: only its bypass and solos have names; contained plug-ins show as 'Unassigned' and stay manual. The other 18 are not tried.
- Third-party sliders accept a jump to any value; Logic's own move one step per write.
- A menu below the visible part of the Controls list does not open: set the scroll bar first.
- Some switches read 'On (Base Channel N)': go by the raw number.
- Plug-ins on unused tracks load only when clicked, behind a notice; loading redraws the strip and cuts the name to 10 letters.
- **Method:** Logic ProjectData holds each Audio Unit's saved state as a plist; the 'data' blob is big-endian (scope, element, count, then id and float32 pairs). That gives every past setting without opening Logic.
- **User, 2026-12-24:** settings found in songs 'just happened to be there' and get changed along the way; usage counts do not matter. Skills must know Soundtoys and never say they can only control Logic's built-ins. Decapitator is the usual saturation.


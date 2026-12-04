# Focus detection strategies for tvOS screenshots and recordings

Scope note: I read `notes/training/tried_inventory.md` first. These ideas are already covered there and are not re-proposed: crop-classifier variants (FocusRing, hard negatives, competitors), the comparative selector with a nested filter, `focused` as a detector class, transition augmentation (FOCUS348), and the ADR-0034 paired-frame scale-ratio cue. The new ideas below focus on the main failure mode, where the focused media card has no detector box (7 of 10 S0n wrong picks). Research budget: about 19 tool calls. appium.github.io could not be reached from this session (DNS blocked). arXiv content comes only from search-result extracts.

## Q1. How does tvOS render focus for each element type, and which specs could a detector exploit?

### Takeaway
Apple publishes **no numeric scale factor, shadow radius or halo colour** for tvOS focus. The documented signals are qualitative but consistent, and they are mostly geometric:
- the focused item grows larger;
- it gets a deeper drop shadow ("elevation");
- it gets illumination or a specular highlight, plus gimbal/parallax motion;
- text buttons get an opaque white platter with dark text;
- for borderless lockups, the title text beneath the focused image is displaced downward.

These cues hold for UIKit, TVUIKit and SwiftUI `.borderless`/`.card`. On tvOS 26, `.glass` decouples Liquid Glass from focus: it renders the same whether or not the button is focused. That weakens "glass = focused" as a cue.

### Cited Findings
- **Five focus states.** The HIG defines up to five visually distinct tvOS focus states: unfocused, focused, highlighted, selected and unavailable. It warns that "focusing an item often increases its scale", so assets must be supplied at "the larger, focused size", and designers must make sure "the larger item doesn't crowd the surrounding interface". — [HIG Focus and selection](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)
- **HIG state descriptions for a text button over a photo:**
  - Unfocused: "a small drop shadow … translucent background infused by the colors of the content, and a high-contrast text color".
  - Focused: "larger than an unfocused button, and a drop shadow makes it appear farther away … opaque white background and a black text label".
  - Highlighted: "same size as an unfocused button".
  - Selected: same size, opaque white, small shadow.
  - Unavailable: "lacks a drop shadow".

  So **size plus shadow depth** separates focused from selected. Colour alone does not, because selected buttons are also white. — [HIG Focus and selection](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)
- **Parallax.** "tvOS generally uses the parallax effect to give the focused item an appearance of depth and liveliness". A focused item stands out "through elevation to the foreground, illumination, and animation". — [HIG Focus and selection](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)
- **Fullscreen content.** "When an item displays in full screen, it doesn't show focus". This makes video playback and fullscreen screens legitimate *no-focus* frames. — [HIG Focus and selection](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)
- **SwiftUI `.borderless` (tvOS 18+ sample).** It is "the primary lockup style you use in tvOS". It attaches a `highlight` hover effect to the first `Image` in the label, "providing lift, a specular highlight, and gimbal motion effects". Also, "the button's title and any nearby section titles automatically move out of the way of the button's image as it scales up on focus". — [Creating a tvOS media catalog app in SwiftUI](https://developer.apple.com/documentation/swiftui/creating-a-tvos-media-catalog-app-in-swiftui.md)
- **Same sample, other styles and layout:**
  - `.card` "provides a platter and a more subtle motion effect on focus". This is weaker than `.borderless`, so card-style lockups carry a smaller scale cue.
  - Shelves need `.scrollClipDisabled()` "to allow the focus effects to scale up and lift each lockup". The focused item can therefore extend past its row's clip rect and overlap neighbours or the row header.
  - Typical shelf spacing is 40 pt, with `containerRelativeFrame(.horizontal, count: 6, spacing: 40)`. Lockups in a shelf are equal-size by construction.
  - "Shelves typically contain only a single style of lockup". — [Creating a tvOS media catalog app in SwiftUI](https://developer.apple.com/documentation/swiftui/creating-a-tvos-media-catalog-app-in-swiftui.md)
- **`CardButtonStyle` (tvOS 14+).** It "doesn't pad the content, and applies a motion effect when a button has focus", and the docs reference `TVCardView`. — [CardButtonStyle](https://developer.apple.com/documentation/swiftui/cardbuttonstyle.md). A search extract of the newer `PrimitiveButtonStyle.card` page says it applies "a Liquid Glass effect when the button has focus". I did not fetch or verify that text. — [PrimitiveButtonStyle.card (search extract)](https://developer.apple.com/documentation/swiftui/primitivebuttonstyle/card.md)
- **`.glass` (tvOS 26+).** "In tvOS, this button style applies a Liquid Glass effect regardless of whether the button has focus". — [PrimitiveButtonStyle.glass](https://developer.apple.com/documentation/swiftui/primitivebuttonstyle/glass.md)
- **tvOS 26 blur report.** A developer reports that a selected button inside a list with a glass effect renders *blurred* under `.glass`/automatic styles, but sharp under bordered, plain and glassProminent. There is no Apple answer in the extract. — [Apple forums 798545 (search extract)](https://developer.apple.com/forums/thread/798545)
- **UIKit `adjustsImageWhenAncestorFocused`.** It produces the system parallax, shadow and halo. On tvOS 16–18 the halo "always renders with square or nearly square corners" when the image `cornerRadius` is above about 20–30 pt. `UIFocusHaloEffect` exists on iOS/iPadOS but not on tvOS. — [Apple forums 808907](https://developer.apple.com/forums/thread/808907)
- **`masksFocusEffectToContents`.** When true, "the system masks the shadow based on the alpha channel of the image". The shadow shape can therefore follow non-rectangular artwork. — [search extract of UIImageView docs](https://developer.apple.com/tutorials/data/documentation/uikit/uiimageview/masksfocuseffecttocontents.md)
- **TVUIKit `focusSizeIncrease`** is defined as an `NSDirectionalEdgeInsets` value specifying "your content's size increase when in focus". No default numbers are documented.
  - `TVPosterView` sets its own value, derived from its image view.
  - A 2020 report (tvOS 12+) says that on base `TVLockupView` it had no visible effect.
  - Older material; FB7745746. — [Apple forums 649554](https://developer.apple.com/forums/thread/649554)
- **Custom cells hand-roll scale.** Custom cells commonly use `CGAffineTransform(scaleX: 1.1, y: 1.1)` on focus. This is developer practice, not an Apple spec. Older material (tvOS 9.2 era). — [search extract, Apple forums 48813](https://developer.apple.com/forums/thread/48813)
- **Android TV comparison.** Android TV publishes numbers that Apple does not: default focus scale "1.025, 1.05 and 1.1x", and glow/elevation "ranging from 2dp - 32dp". Its focus indicators are scale, border, glow and colour. This is a useful prior for third-party tvOS apps that imitate cross-platform designs. — [Android TV Focus system](https://developer.android.com/design/ui/tv/guides/styles/focus-system)

### Inferences
- With no Apple constants available, the project should **measure** the focused/unfocused ratios itself.
  - The method: use TTR or Fixture native renders of `.borderless`, `.card`, `TVPosterView` and `UIImageView(adjustsImageWhenAncestorFocused)`, then compare paired focused and unfocused bounding sizes and shadow extents per style.
  - Treat the result as a per-style lookup table rather than one global ratio.
  - The Android range (1.025–1.1) and the folklore value 1.1 suggest the effect is about 3–10% linear. That is small, but it is detectable when neighbours of equal size are visible.
- **Title-displacement cue (new).** In `.borderless` shelves, the title under the focused image shifts down, and section titles shift out of the way.
  - A text/label detector, which works well already, can find the label row. The focused card is the column where the title's baseline breaks the row's common baseline.
  - This cue does not need a box on the artwork at all.
- **The shadow is a dark, soft halo outside the artwork rectangle and below it.** A rule that looks for an elongated luminance drop just beyond the bottom edge of a grid cell could separate "elevated" from "flat" cells.
  - It is weaker on dark themes. That matches ADR-0010's concern about dark-only training.
- **Liquid Glass (tvOS 26).** For `.glass` buttons, glass appearance must not be used as a focus cue. Geometry (scale) and the white/opaque state of non-glass styles remain the reliable cues.

### Gaps
- No Apple numeric values for focus scale, shadow radius or offset, halo width or colour, or parallax tilt angle for any tvOS version. I searched HIG, UIKit, SwiftUI and TVUIKit docs, and none publish them.
- No authoritative description of how tvOS 26 changed the `.card` and `.borderless` focus look. The `.card` "Liquid Glass when focused" claim comes only from a search extract.
- I did not confirm whether the gimbal/parallax motion continues while the remote is idle. Idle motion would be a temporal cue usable without remote presses. Source material says the motion responds to touch-surface movement ([Xamarin guide, older](https://learn.microsoft.com/sv-se/xamarin/ios/tvos/app-fundamentals/navigation-focus)).
- I did not reach WWDC session transcripts (WWDC20 10042 and WWDC23 10073/10076 are referenced by the HIG) for numbers.

## Q2. Can focus be found geometrically (odd one out in equal-size rows and grids)?

### Takeaway
Yes, in principle. Apple's own layout guidance makes shelves and grids collections of lockups with **equal size and equal spacing** (`containerRelativeFrame`, `LazyVGrid` with fixed columns, 40 pt spacing). Focus is then a single item that is larger and overlaps its neighbours, and it can extend outside clipping. This supports a **row-periodicity / odd-one-out model** that infers the focused cell's box from the lattice of its neighbours, even when the detector produced no box for it. I found no published TV-specific method; this is an engineering inference built on documented layout behaviour.

### Cited Findings
- **Equal sizing is the default.** Shelves use `LazyHStack(spacing: 40)` and `containerRelativeFrame(.horizontal, count: 6, spacing: 40)`, so lockups in a shelf are equal-size. Search grids use `LazyVGrid` with 4 flexible columns and 40 spacing. — [Creating a tvOS media catalog app in SwiftUI](https://developer.apple.com/documentation/swiftui/creating-a-tvos-media-catalog-app-in-swiftui.md)
- **The focused item's image scales up** and nearby titles move away, with clipping disabled so it can lift. — [same source](https://developer.apple.com/documentation/swiftui/creating-a-tvos-media-catalog-app-in-swiftui.md)
- **Only one item can have focus at any given time.** — [About focus interactions for Apple TV](https://developer.apple.com/documentation/uikit/about-focus-interactions-for-apple-tv.md)
- **The HIG tells designers the focused item gets larger** and must not crowd the surroundings. — [HIG](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection.md)
- **Pixel sampling as a test method.** A practitioner post on TV focus testing samples pixels across the focused row in a screenshot. The test expects one distinct colour, and treats a two-colour ring-plus-fill as a defect. — [DEV Community](https://dev.to/usama_muhammad_d144933dd0/one-colour-behind-the-pointer-what-a-tv-remote-taught-us-about-focus-highlights-2i7o)

### Inferences (concrete strategies not in the tried inventory)
1. **Lattice completion for missing boxes.** This directly targets the "no detector box" failure.
   - Cluster detector boxes into rows by y-centre and height.
   - Fit pitch, width and height for each row; the detector reliably finds the *unfocused* neighbours.
   - Predict the expected lattice slots. A slot that has no box, has a larger box, or has a box displaced above the row's baseline becomes a synthetic candidate. Its size is the lattice size times about 1.05–1.15, centred on the slot.
   - Feed these candidates into the existing comparative selector.
   - This is cheap, needs no retraining, and the 7/10 misses are all media grids or lists, which is exactly where lattices exist.
2. **Odd-one-out scoring within a row.**
   - For each candidate in a row, compute a z-score against its row-mates on width, height, top-edge y (lift), and the luminance of a thin band below the box (shadow).
   - Then score the overlap or gap reduction with each neighbour: the gap shrinks on both sides of the focused cell.
   - The focused card should be the maximum on scale and lift and the minimum on gap.
   - This is a "set" formulation. It differs from a per-crop classifier: bright artwork scoring about 1.000 on FocusRing does not matter, because unfocused bright artwork has the same *size* as its neighbours.
3. **Title-baseline break.**
   - Detect `text`/`label` boxes beneath the cards.
   - Fit a row baseline robustly (median).
   - The column whose label sits lower, by roughly the scale increase times half the card height, marks the focused card.
4. **Edge-of-row and partial-visibility cases.** The first and last cells may be clipped by the safe area. With clipping disabled, the focused cell can overhang. Lattice fitting must allow a partial cell at the edges.
5. **Rows with a single item and hero headers** have no neighbours to compare against. For those, fall back to appearance cues such as the white opaque platter for text buttons, or the selector.

### Gaps
- No academic or industry paper on geometric or odd-one-out focus detection for TV UIs was found. Generic saliency methods were not researched in depth, because a lattice rule is better constrained.
- The actual scale ratios in real third-party apps (Swiftfin, Plozz and others) are unmeasured. The project's own paired data (ADR-0034) would provide them.

## Q3. Temporal methods: frame differencing, optical flow and "what changed" in GUI video

### Takeaway
Published work on GUI video segments actions with consecutive-frame similarity. It reports about 0.8 F1 for action and widget classification, and 70–80% for VLM-based action extraction. For tvOS, a focus move produces a **localized two-region change**: the old cell shrinks and the new cell grows. The bounding box of the changed pixels yields a focus box **independently of the detector**. This differs from FOCUS348, which augmented a transition model; here the pixel difference is used as a *box proposal source*.

### Cited Findings
- **SeeAction.** It reverse-engineers how/what/where of actions from screencasts, with "0.82 F1-score for command classification, 0.85 F1-score for widget classification". — [arXiv 2503.12873 (search extract; arXiv not fetched)](https://arxiv.org/html/2503.12873v1)
- **Sharingan.** It extracts user action sequences from desktop recordings with VLMs; the direct frame-based approach reaches "an accuracy of 70% to 80%". — [arXiv 2411.08768 (search extract)](https://arxiv.org/html/2411.08768v1)
- **"Read It, Don't Watch It".** It segments mobile bug recordings by consecutive-frame similarity: "a tap shows a drastic drop in similarity score". — [arXiv 2302.00886 (search extract)](https://arxiv.org/pdf/2302.00886)
- **Sparse optical flow for scroll detection.** A Stanford CS231 report uses it for GUI scroll detection; no accuracy figure was available in the extract. — [CS231 report](https://cs231n.stanford.edu/papers/text_file_840592285-CS231_Final_Report.pdf)
- **Detector plus tracker (unvetted).** A community document describes a smart-TV "remote action detector" that uses YOLOv8 with a single `focus` class, plus MOSSE/CSRT trackers to hold focus between detections. Treat it as a sketch with no accuracy numbers. — [Scribd document](https://www.scribd.com/document/921688061/Pytext)
- **Focus movement events.** UIKit broadcasts `movementDidFailNotification` when focus cannot move; in that case "the currently focused item stays in focus". — [About focus interactions](https://developer.apple.com/documentation/uikit/about-focus-interactions-for-apple-tv.md)
- **Automatic selection.** Some items, such as tab bars, "are automatically selected after a slight delay". A focus move on a tab bar can therefore trigger a whole-screen content change. — [same source](https://developer.apple.com/documentation/uikit/about-focus-interactions-for-apple-tv.md)

### Inferences (concrete strategies)
1. **Difference-mask proposals.**
   - After a directional press, wait for the animation to settle; the duration is unknown, so measure it.
   - Compute the absolute difference against the pre-press frame, then threshold and run connected components.
   - Expect two blobs, the old and the new focused cell, aligned along the press direction. The blob in the press direction is the new focus. Its tight box, refined by the lattice from Q2, becomes a candidate even when the detector missed it.
   - This needs only the press direction, which a remote-automation harness or TTR knows.
2. **Change-type gating to recover the lost correct movements (444→372).** FOCUS348 suppressed false changes but lost real movements. Classify the difference mask before deciding:
   - small, two-blob, direction-consistent: a focus move;
   - large, shelf-wide, uniform translation: a scroll. Here the focused cell often stays at a fixed screen position while content shifts. Phase correlation or optical flow on the row detects the uniform shift, and the focus is then the cell that did *not* move with the flow, or the one at the row's anchor position;
   - near-total change: a screen transition, including tab-bar auto-select;
   - no change: `movementDidFail`, so focus stays put. This is a legitimate negative and should not count as a missed movement.
3. **Scrolling shelves.** On tvOS many shelves keep the focused cell at a fixed leading position and scroll the content. Pixel differencing alone then shows a whole-row change. Flow-compensated differencing is needed: subtract the dominant row translation, and the residual is the scale/shadow change on the focused cell.
4. **Recordings without key logs.** Use the frame-similarity drop, as in "Read It, Don't Watch It", to find action boundaries, then apply the same two-blob analysis.

### Gaps
- No published accuracy for frame differencing or optical flow on TV or 10-foot focus moves specifically.
- The focus animation duration on tvOS, needed to choose the settle delay, is not documented in what I read.
- arXiv full texts were not fetched, so the method details above are limited to search extracts.

## Q4. Generating labels at scale from real apps (accessibility APIs, automation) and their reliability

### Takeaway
The reliable ground truth is **in-process**: `UIFocusSystem.focusedItem` plus `UIFocusSystem.didUpdateNotification` (tvOS 11+) in an SDK or debug build gives the exact focused item and the moment it changed. Out-of-process, XCUITest `hasFocus` with element frames, driven by `XCUIRemote`, is the standard tvOS route and works on third-party builds you can run tests against, but tvOS UI-test quirks are documented. The cross-platform lesson, strongly documented on Roku, is that **framework-reported focus can disagree with what is visually focused**, especially with lazy loading. Labels from these APIs should therefore be cross-checked with the temporal difference mask from Q3.

### Cited Findings
- **`UIFocusSystem`** "lists the currently focused item, if any, for a window or view hierarchy". It exposes `focusedItem`, `didUpdateNotification` and `movementDidFailNotification`. Availability: tvOS 11.0+. — [UIFocusSystem](https://developer.apple.com/documentation/uikit/uifocussystem.md)
- **Debugging aids.** The launch argument `-UIFocusLoggingEnabled YES` logs every focus event to the Xcode console and the Console app. `UIFocusDebugger.status()` and related LLDB commands report the focus engine state. Both are debug aids that could timestamp focus changes in a capture rig for apps you can launch from Xcode. — [Debugging focus issues](https://developer.apple.com/documentation/uikit/debugging-focus-issues-in-your-app.md)
- **XCUITest.** tvOS tests drive focus with `XCUIRemote.shared.press(...)`, and assert with `hasFocus` or an `NSPredicate("hasFocus == true")` query. — [alexilyenko tvOS automation](https://alexilyenko.github.io/apple-tv-automated-tests), [helpmetest blog](https://helpmetest.com/blog/tvos-testing-xctest/). That blog also claims XCUIRemote works in the Simulator only; this is unverified, single source. — [helpmetest](https://helpmetest.com/blog/tvos-testing-xctest/)
- **Known tvOS UI-test problems:**
  - tap and click are unsupported, so navigation must go through remote events. — [Apple forums 741731](https://developer.apple.com/forums/thread/741731)
  - tab-bar identifiers disappeared from UI tests. — [Apple forums 782094](https://developer.apple.com/forums/thread/782094)
  - SwiftUI-in-UICollectionView focus bugs. — [Apple forums 815915](https://developer.apple.com/forums/thread/815915)
- **Appium XCUITest driver.** It "performs all actions on the focused element (which has the focus attribute set)", and focus changes after `mobile: pressButton`. — search extract of [Appium tvOS guide](https://appium.github.io/appium-xcuitest-driver/10.11/guides/tvos). The direct fetch failed because the host is not allowed in this session.
- **Roku: API focus versus visual focus.**
  - The WebDriver endpoint `POST /element/active` returns the focused element. — [Roku WebDriver docs](https://developer.roku.com/dev/docs/web-driver)
  - Developers report it apparently returns the *last* node with `focused=true`. — [Roku community](https://community.roku.com/t5/Roku-Developer-Program/Roku-automation-framework-getFocusedElement-does-not-return-correct-focused-element/m-p/553577)
  - After lazy loading, WebDriver reported a row as focused while the tile was what appeared focused. — [Roku community](https://community.roku.com/t5/Roku-Developer-Program/Roku-automation-framework-getFocusedElement-does-not-return-correct-focused-element/m-p/731217)
  - Testers fall back to visual cues such as colour and opacity. — [same thread](https://community.roku.com/t5/Roku-Developer-Program/Roku-automation-framework-getFocusedElement-does-not-return-correct-focused-element/m-p/731217)
  - SceneGraph `hasFocus()` / `isInFocusChain()` distinguish the leaf from its ancestors. — [ifSGNodeFocus](https://sdkdocs-archive.roku.com/ifSGNodeFocus_1607871.html)
- **Android.** UI Automator dumps include a `focused` state with bounds. — [Android CLI interact reference](https://developer.android.com/agents/skills/devtools/android-cli/references/interact), [UI Automator docs](https://developer.android.com/training/testing/ui-automator). UIAutomatorViewer may not show the full tree on Android TV. — [Appium forum](https://discuss.appium.io/t/uiautomatorviewer-not-showing-entire-ui-tree-for-app-on-androidtv/30828)

### Inferences (label-generation recipe)
1. **Focus-walk harness.**
   - For each app you can build or test (open-source apps such as Swiftfin and the training apps, respecting the app-level split), run an XCUITest that walks a serpentine route through each screen with `XCUIRemote`.
   - After each press and a settle delay, capture a screenshot and the frame of the element matching `hasFocus == true`.
   - This yields (frame, focused box) pairs at scale. It specifically includes media grids, where the detector currently has no box.
2. **Ancestor-versus-leaf mismatch.** Expect the same problem Roku users report: `hasFocus` may sit on a cell's container rather than on the visible artwork. Normalize the label to the project's whole-cell box rule (ADR-0032), and record when the reported frame is not the visually scaled region.
3. **Two-source agreement filter.** Accept a label only when the API's focused frame overlaps the Q3 difference-mask blob for that press. Disagreements become a hard-case queue for review, and they directly measure the API's unreliability.
4. **In-process timestamps.** In TTR-instrumented apps, subscribe to `UIFocusSystem.didUpdateNotification` and log `focusedItem` with its frame in screen coordinates and a monotonic timestamp. This gives exact transition times for the temporal models and settles the animation-duration gap. `-UIFocusLoggingEnabled` is a zero-code alternative for apps launched from Xcode.
5. **No-focus labels for free.** Fullscreen playback "doesn't show focus" per the HIG. When the harness's `hasFocus` query returns nothing, mark the frame `known_no_focus`. This fills the "fewer than 10 no-focus screens" gap.

### Gaps
- No quantified reliability study of XCUITest `hasFocus` on tvOS (false and missing rates) was found. Only anecdotal forum reports exist.
- Whether `XCUIElement.frame` reflects the *scaled* (focused) frame or the layout frame is unverified. This matters for box size labels.
- Whether UI tests can run against App Store third-party apps on tvOS is not established. Assume only apps you build yourself.

## Q5. Industry and academic work on TV / 10-foot UI focus detection

### Takeaway
I found **no peer-reviewed paper that detects the focused element in TV screenshots with vision**, and no published accuracy figures. Industry tools rely on platform focus attributes (Roku WebDriver, Appium Roku, Appium XCUITest and UiAutomator2) or generic image matching. Commercial camera/HDMI tools (Witbe, and by reputation Suitest and Eggplant) do not document their focus method. Smart-TV testing research (AdapTV, EvoCreeper) is model-based or black-box navigation, not focus perception.

### Cited Findings
- **AdapTV** is a "model-based, black-box, and feedback-driven test adaptation approach for end-to-end UI testing" of smart TVs. The extract does not describe a vision focus detector. — [AdapTV record](https://libmast.utm.my/Record/doaj.art-0da33b1ab47d45bba50b087aad020cda)
- **Image-based UI detection outside TV.** ChromeOS Tast has an image-based UI detection library and recommends region-of-interest crops because "the API may fail to detect small UI elements in the whole screenshot". — [Tast UI detection codelab](https://chromium.googlesource.com/chromiumos/platform/tast/+/HEAD/docs/using_uidetection.md)
- **Witbe** markets smart-TV automation covering UI rendering errors, with no public focus method. — [Witbe](https://witbe.net/use-cases/smart-tv-automation)
- **Ambiguous focus is a real UX failure.** An OpenTV issue reports that on Android TV several elements use similar blue highlights at once, so the focus is hard to tell. That is a hard case for any appearance-based detector. — [GitHub opentv #24](https://github.com/opentvproject/opentv/issues/24)
- **Roku practitioners verify focus visually** (colour and opacity) because the API's focus attribute is unreliable. — [Roku community](https://community.roku.com/t5/Roku-Developer-Program/Roku-automation-framework-getFocusedElement-does-not-return-correct-focused-element/m-p/731217)
- **YOLO focus class plus tracker** (unvetted community sketch). — [Scribd](https://www.scribd.com/document/921688061/Pytext)

### Inferences
- The field offers no ready-made method to copy, and the project's problem is apparently novel for tvOS.
- The most transferable practices are:
  - pairing API focus with visual verification (Roku);
  - ROI-restricted detection (Tast);
  - tracking between detections (the YOLO plus CSRT sketch). Applied here, a cheap tracker seeded from the last confident focus box would carry focus through frames where the detector loses the media card, which is the same failure mode.
- **Ranked strategies for "the focused media card has no detector box", by expected value and cost:**
  1. lattice completion plus odd-one-out scoring (Q2), with no training;
  2. difference-mask box proposals with change-type gating (Q3);
  3. the XCUITest focus-walk label harness with two-source agreement (Q4), to train the detector on focused media cards from real apps;
  4. the title-baseline-break cue for `.borderless` shelves;
  5. tracker carry-over across frames.

### Gaps
- Suitest, Eggplant and Amazon Fire TV testing tools were not reached or documented in my results.
- No accuracy benchmarks for any TV focus-detection system exist in what I found.

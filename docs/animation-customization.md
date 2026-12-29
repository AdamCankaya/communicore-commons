# Character animation customization

## Change one animation

1. Open **Character Library** and create or edit a custom character. Built-in characters stay read-only.
2. In **Animations**, choose **Botanical**. Use **Play lifecycle** to watch Idle, Thinking, Using Tool, Thinking, Done and Idle. **Play error scenario** goes from Using Tool to Error and back to Idle.
3. Expand **Customize individual animations**. Change **Done** to **Star burst** and press its **Play** button. The character still sways while idle and folds its leaves on error.
4. Switch presets to compare inherited movement. The explicit Star burst stays selected. **Reset** returns one row to its current preset. **Reset all overrides** returns every row to inheritance without changing the preset.
5. **Save character** keeps your choices. **Cancel** discards the draft. Demo Mode keeps saved changes only while the demo server runs.

**Inherit** follows the preset, including its timing and decorative accents. A named effect replaces that state's movement and accents. **No animation** keeps the portrait still in that state, including after preset changes. The status indicator and dashboard labels remain visible. Stale activity uses Idle.

Use Tab to reach a selector, the arrow keys to change it, and Enter or Space to activate a button. **Pause preview** freezes the current movement and sequence clock. Resume to continue, select a state to stop a sequence, or use **Replay** to repeat Done or Error. These controls affect only the preview. A live card plays a one-shot on a new transition, never on initial display or a repeated task update.

Motion settings also apply in the editor. System honors the device's reduced-motion preference, Subtle softens movement and Off keeps all portraits still. Static keeps the entire character still even on Full. Its saved choices return when you switch to another preset.

## Effect identifiers

| State | Compatible effects |
| --- | --- |
| Idle | `gentle-breathing`, `organic-sway`, `floating`, `mechanical-movement`, `soft-pulse` |
| Thinking | `thinking-tilt`, `bouncing-dots`, `soft-pulse`, `mechanical-movement` |
| Using Tool (`tool`) | `activity-orbit`, `scanning-ring`, `soft-pulse`, `mechanical-movement` |
| Done | `happy-bounce`, `sparkle-burst`, `flower-bloom`, `star-burst`, `mechanical-celebration`, `soft-glow` |
| Error | `gentle-shake`, `leaf-fold`, `warning-pulse` |

All five states also accept `none`. Keys are lowercase. In a roster entry or [character API request](api.md), include only the states you customize.

```json
{
  "animation": {
    "preset": "botanical",
    "overrides": { "done": "star-burst", "tool": "none" }
  }
}
```

## Registering an effect

1. Add a stable ID to the definitions in [animation-effects.ts](../frontend/src/app/animation-effects.ts). Specify its display name, description, compatible states, behavior, full and subtle durations in milliseconds, and layers. Continuous effects belong to Idle, Thinking or Using Tool. One-shots belong to Done or Error. Keep IDs stable across upgrades.
2. Reuse a layer in [animated-avatar.ts](../frontend/src/app/animated-avatar.ts) and add a matching `.fx-<id>` selector in [animated-avatar.css](../frontend/src/app/animated-avatar.css). Use a literal CSS keyframe name so Angular can scope it. Read `--duration` for timing and `--stagger` for continuous phase offsets. Include restrained Subtle styling and hide decorative markup from assistive technology. Keep effect IDs independent of portrait format.
3. To change a preset default, update the inheritance map and the corresponding preset styling. The [resolver](../frontend/src/app/avatar-animation.ts) applies motion restrictions, Static, a compatible override, the preset, Classic and finally still. The avatar handles transition history. The [preview controller](../frontend/src/app/animation-preview.ts) owns the editor's single sequence timer.
4. Add the ID only to compatible states in [roster.py](../communicore/roster.py) and the [roster schema](../schemas/agents.roster.schema.json). Never interpolate imported identifiers into styling or load code or resources from configuration.
5. Update this table and run the Angular and Python suites, production build and [browser smoke test](../tests/browser-smoke.cjs). The browser check compares the selector choices with the schema and exercises every effect. Verify both one-shot replay and the inactive initial frame.

# Diagrams and images

## Why lessons now contain real pictures

Until this change a lesson's `diagram` block carried only a written description
(`alt_text`) — accurate, but nothing to look at. Every diagram block now ships an
image asset attached to that block.

## How images are produced

Two paths, in order of preference:

| Path | When | Cost | Output |
| --- | --- | --- | --- |
| **Structured SVG** (default) | always | none | `image/svg+xml`, rendered from the lesson's own structure |
| Hosted text-to-image model | only if `IMAGE_PROVIDER` and `IMAGE_API_KEY` are set | per image | `image/png` |

The SVG renderer is the default deliberately. A diffusion image of "the digestive
system" is attractive but *unlabelable*: the text inside it cannot be selected,
translated, read aloud or indexed, and it costs money and tens of seconds per
lesson. Rendering from structure gives diagrams whose labels are real text — they
translate with the lesson, scale without blur, and work offline.

On this deployment no image model is available: the OpenCode Go plan lists 37 text
models and no image endpoint, and the pay-as-you-go image models return `402`.
So every diagram here is SVG, and the asset records `provider: "athena-svg"` rather
than pretending otherwise.

## What the renderer does

`app/services/diagrams.py` extracts nodes from the block's `structured` payload:

| Structure in the block | Layout | Example |
| --- | --- | --- |
| `stages`, `organs`, `steps`, `sequence`, `cycle` | horizontal flow with arrows | water cycle, digestion order |
| `structures`, `parts`, `roles`, `terms` | card grid | leaf anatomy, villi |
| `equation` | two-node reactants → products | photosynthesis equation |
| `pairs` | grid of label/detail cards | matching content |
| nothing usable | grid of the block's own sentences | prose-only explanations |

Rendering is **deterministic**: the same lesson always produces byte-identical
SVG, so caching and diffing work and no two learners see different diagrams.

Accessibility properties, all enforced by tests:

- `<svg role="img">` with `<title>` and `<desc>`;
- the `<img>` element carries `alt` from the block's `alt_text`, so the picture and
  its description cannot drift apart;
- labels wrap by measured card width, so text never overflows its container;
- the written "Text description" panel stays visible under every figure — it is not
  hover-only, so sighted learners with low vision or cognitive needs get it too.

## Where images appear

- **Learner lesson reader**, inside the diagram block's `<figure>`, above the text
  description.
- **Teacher lesson editor → Accessibility assets**, as a thumbnail with an *Open*
  link.
- Served through the signed-URL endpoint (`/api/v1/assets/{token}`), so images are
  never publicly listable.

## Generating images

Automatically: every `lesson_generation` and `document_structuring` job enqueues a
`diagram_generation` job, which runs immediately after the lesson is drafted.

Backfill for lessons created earlier:

```bash
.venv/Scripts/python scripts/generate_diagrams.py
```

Re-running is safe: existing diagram assets for a block are replaced, not stacked.

## Enabling a hosted image model

```dotenv
IMAGE_PROVIDER=openai
IMAGE_API_KEY=sk-...
IMAGE_BASE_URL=https://api.openai.com/v1
IMAGE_MODEL=gpt-image-1
IMAGE_SIZE=1024x1024
```

If the call fails — no balance, wrong model, network — the job logs the reason and
falls back to SVG. It never leaves a broken image element behind.

## Known limits

- SVGs are diagrams, not photographs. For "what a villus looks like under a
  microscope" you still need a real photograph, which a school can upload as a
  lesson asset.
- The renderer handles up to eight nodes; longer sequences are truncated rather
  than squeezed.
- Diagram labels are readable text, so they are only as translated as the lesson
  block they came from — an unapproved translation does not produce a translated
  diagram.

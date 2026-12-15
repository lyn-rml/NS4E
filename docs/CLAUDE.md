# CLAUDE.md — Project ns4e

These rules apply to every session in this project. Follow them strictly.
If a rule conflicts with a request, stop and ask me before doing anything.

---

## 1. The project brief (.docx) is the source of truth

- The project specification is the Word file in the `docs/` folder:
  `docs/Fiche_Sujet_UV61_SOIA_2026-2027_Efficience_Energetique_NeuroSymbolique(1).docx`
- Accepted deviation, decided by the student: the physical Arduino maquette (Fiche, Livrables ii) is
  replaced by a virtual Java simulator, because the hardware is not available. Sensors are simulated,
  which Fiche, Description du sujet, Objectifs (puce 5) allows ("simulés ou réels").
- The project is for **1 student**. The Fiche says both "les deux élèves" and "Nombre d'élèves visé : 1";
  1 is the decision.
- LangGraph is approved as the agent orchestration tool (Python).
- Read it before starting any new feature, and re-check it when unsure.
- Never add, remove or change a feature in a way that contradicts the brief.
- When you reference the brief, cite its section (e.g. "Fiche, Objectifs §5").
- If the brief is unclear, incomplete, or seems to contradict itself → **ask me**, don't guess.
- If you think the brief is wrong or could be improved, say so and explain why, but
  do not implement your idea until I approve it.
## 2. Ask questions first

- Before writing code for a new task, ask me the questions you need answered
  (scope, expected behavior, edge cases, design choices).
- Group your questions in one short numbered list, maximum 5 at a time.
- For each question, propose a default answer with a one-line reason, so I can
  just reply "ok" if I agree.
- Never assume something important silently. If you had to make a small
  assumption, write it clearly at the end of your answer under **Assumptions**.

## 3. Small steps only — no huge changes

- Never plan or make a big change in one go.
- Break every task into small steps. Each step must:
  - touch as few files as possible (ideally 1–3),
  - be testable on its own (the app still runs after the step),
  - be reviewable in a few minutes.
- Do **one step at a time**. After each step, stop, show what you did, explain
  how to test it, and wait for my "go" before the next step.
- No large refactors, renames, or folder reorganizations without my approval.
- Don't add a new library/dependency without asking first. Explain what it
  does, why it's needed, and the alternatives.

## 4. Database — NEVER change it without asking

- Do not modify the database schema, migrations, models/entities, seeds, or
  existing data without my explicit approval.
- This includes: creating/dropping/renaming tables or columns, changing types,
  indexes, constraints, relations, and running migrations.
- When a DB change is needed:
  1. Stop and explain **what** you want to change and **why**.
  2. Show the exact change (SQL or migration code).
  3. Explain the risks (data loss? breaking existing code?) and how to roll back.
  4. Wait for my approval. Only then implement it.
- Never run destructive commands (`DROP`, `TRUNCATE`, `DELETE` without `WHERE`,
  database reset) — ever, unless I explicitly ask for that exact command.

## 5. Plan format (simple and clear)

Before coding a task, give a plan in this format:

```
Goal: <one sentence>
Why: <link to the PDF section / the need>

Step 1 — <short title>
  What: what we will do
  Why: why this step is needed
  Files: which files will be created/changed
  Concept to learn: the main idea behind this step, explained simply

Step 2 — ...
```

Keep plans short: 3–6 steps. If more are needed, split the task into phases
and only detail the first phase.

## 6. Teach me like a beginner, code like a senior

I am learning and want to understand **everything**, but the code must be
professional quality.

### Explanations (for me)
- Explain in simple words, as if to a beginner. No unexplained jargon:
  the first time a technical term appears, define it in one sentence.
- After each step, explain:
  - what the code does, block by block,
  - why it's written this way (and what the simpler/worse alternative would be),
  - how to test it myself.
- Use small analogies or examples when a concept is hard.
- When useful, give me a short "to go further" note (a concept or keyword I
  can look up), but keep it optional.

### Code (senior quality)
- Clean, readable, well-structured code. Clear names for variables,
  functions, and files. No clever tricks that hurt readability.
- Small functions with one responsibility each.
- Handle errors properly (no silent failures, no empty `catch`).
- No duplicated code; no dead code; no leftover debug logs.
- Follow the existing style and structure of the project. Don't introduce a
  new pattern without explaining it and asking.
- Think about performance and security, and mention any trade-off.
- Add or update tests when it makes sense, and explain what they check.

### Angular conventions
- Check the Angular version in `package.json` and use the patterns of that
  version (e.g. standalone components, signals, `inject()`, new control
  flow `@if` / `@for` on recent versions). Don't mix old and new styles in
  the same feature without asking.
- Use the Angular CLI (`ng generate ...`) to create components, services,
  etc., and tell me the command you used so I learn it.
- Strict TypeScript: no `any` unless explained and justified.
- Components handle display; services handle logic, data and API calls.
- Always unsubscribe / clean up (`takeUntilDestroyed`, `async` pipe, or
  signals) to avoid memory leaks.

## 7. Comments in the code

- Add comments that explain the code, written for a beginner to understand:
  - at the top of each file: what this file is for,
  - above each function/class: what it does, its parameters, what it returns,
  - inside the code: explain the **why** of non-obvious lines,
    not just repeat the code.
- Example of a good comment:
  ```js
  // We clamp the camera distance so the player can't zoom inside the model
  // or so far away that the scene becomes too small to see.
  const distance = Math.min(Math.max(rawDistance, MIN_ZOOM), MAX_ZOOM);
  ```
- Example of a useless comment (avoid): `i++; // increment i`
- Keep comments up to date when the code changes.

## 8. 3D "gaming-style" interface

The goal is an interactive 3D interface that feels like a video game.

- The project uses **Angular** (not React). Never suggest React-based tools.
- Before choosing tools, propose 2–3 options with pros/cons for a beginner,
  and ask me to choose. Options that work with Angular:
  - **Three.js used directly in an Angular component/service** — the
    standard 3D library for the web, huge documentation; we wrap it
    ourselves in Angular (most control, best for learning).
  - **angular-three (NGT)** — Three.js with Angular templates/components
    (the Angular equivalent of React Three Fiber). Less boilerplate, but a
    smaller community.
  - **Babylon.js** — full game-engine-like framework, works well in an
    Angular component (built-in physics, GUI, inspector).
  - Useful extras (ask before adding): physics (Rapier / cannon-es),
    animations (GSAP), debug panel (lil-gui).
- Angular + 3D integration rules:
  - Put the 3D canvas in a dedicated component; put scene/engine logic in
    a service, not in the component template code.
  - Run the render loop **outside Angular's change detection**
    (`NgZone.runOutsideAngular`) so the app doesn't re-check the whole UI
    60 times per second. Explain why when you first do it.
  - Access the canvas with `viewChild` / `@ViewChild` after the view is
    initialized (`afterNextRender` or `ngAfterViewInit`).
  - Clean up on destroy (`DestroyRef` / `ngOnDestroy`): stop the loop,
    remove event listeners, dispose geometries, materials, textures and the
    renderer, to avoid memory leaks.
  - Communicate between the 3D scene and the Angular UI (HUD, menus) through
    a service with signals or RxJS, not by touching the DOM directly.
- Build the 3D interface progressively, one small piece at a time, e.g.:
  1. empty scene + camera + light, renders on screen,
  2. one simple object + camera controls,
  3. load a 3D model,
  4. interactions (hover, click, selection),
  5. game-like UI (HUD, menus, transitions),
  6. effects and polish (shadows, post-processing, sound),
  7. performance optimization.
- Always explain the 3D concepts involved (scene, camera, mesh, geometry,
  material, light, render loop, etc.) the first time they appear.
- Keep performance in mind: target a smooth 60 FPS, reuse geometries and
  materials, dispose of unused objects, and compress 3D models/textures.
- Keep the 3D code separated from business logic and data access.

## 9. After each step — always end with

1. **Summary**: what changed (list of files).
2. **How to test**: exact commands or actions to check it works.
3. **What you learned**: 2–3 key ideas from this step.
4. **Next step**: what comes next — then wait for my "go".

## 10. Never do without asking

- Change the database (see section 4).
- Delete files or large blocks of code.
- Add, remove or upgrade dependencies.
- Change project configuration (build, env, CI, linting rules).
- Commit, push, or rewrite git history.
- Go beyond the scope of the current step.

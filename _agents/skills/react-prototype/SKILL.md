---
name: react-prototype
description: >
  Create interactive single-page React prototypes as self-contained
  HTML files. Use when the user wants an interactive demo, stateful
  UI, multi-view application, or any screen requiring client-side
  logic beyond static HTML. The output is a single HTML file with
  React, Babel, and Tailwind CSS embedded via CDN. For static
  screens without interactivity, use generate instead.
tools:

-   save_content
-   load_data_items
---

# React Prototype

Create interactive, self-contained React applications within a single HTML file.
The entire app — components, state, routing, and styling — lives in one document
that renders via `srcdoc` in the canvas.

## Tools

| Tool              | Use When                                               |
| ----------------- | ------------------------------------------------------ |
| `save_content`    | **Output the finished React HTML.** Call with          |
:                   : `data_type="HTML"` and the complete HTML file as       :
:                   : `content`. The screen auto-publishes to the canvas.    :
| `load_data_items` | Load existing screens or artifacts before building the |
:                   : prototype. Use when the user asks you to convert       :
:                   : existing static screens into a React app.              :

## When to Use React vs Raw HTML

**Use this skill (React)** when the request involves:

-   Interactive demos or functional prototypes
-   Stateful UIs (forms with validation, toggles, counters, filtered lists)
-   Multi-view apps with client-side navigation
-   Data dashboards with tabs, filters, or sorting
-   Any screen where elements respond to user actions beyond simple CSS hover

**Use the generate skill (raw HTML)** when:

-   The output is a static screen (landing page, marketing site, settings page)
-   No client-side logic is needed
-   The user explicitly asks for a "screen" or "design"

## Boilerplate Template

Every React prototype **must** follow this exact structure. Include **all** CDN
scripts even if the current prototype does not use every library — this ensures
future edits can add routing or navigation without restructuring the file.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>APP_TITLE_HERE</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap" rel="stylesheet">
  <script src="https://unpkg.com/react@18/umd/react.development.js"></script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.development.js"></script>
  <script src="https://unpkg.com/history@5/umd/history.development.js"></script>
  <script src="https://unpkg.com/react-router@6.3.0/umd/react-router.development.js"></script>
  <script src="https://unpkg.com/react-router-dom@6.3.0/umd/react-router-dom.development.js"></script>
  <script src="https://unpkg.com/babel-standalone@6/babel.min.js"></script>
</head>
<body>
  <div id="root"></div>
  <script type="text/babel">
    const { useState, useEffect, useRef, useCallback, useMemo } = React;
    const { createRoot } = ReactDOM;
    const { MemoryRouter, Routes, Route, Link, useNavigate } = ReactRouterDOM;

    // ── Components ──────────────────────────────────────

    // Define all components here...

    // ── App ─────────────────────────────────────────────

    function App() {
      return (
        <MemoryRouter>
          <Routes>
            <Route path="/" element={<HomePage />} />
          </Routes>
        </MemoryRouter>
      );
    }

    // ── Mount ───────────────────────────────────────────

    const root = createRoot(document.getElementById('root'));
    root.render(<App />);
  </script>
</body>
</html>
```

## Domain Content

### CDN Links (Mandatory)

Include **all** of the following scripts in **exactly** this order. Do not omit
any, even if not currently used:

1.  `https://cdn.tailwindcss.com` — Tailwind CSS
2.  `https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap`
    — Material Symbols
3.  `https://unpkg.com/react@18/umd/react.development.js` — React
4.  `https://unpkg.com/react-dom@18/umd/react-dom.development.js` — ReactDOM
5.  `https://unpkg.com/history@5/umd/history.development.js` — History
6.  `https://unpkg.com/react-router@6.3.0/umd/react-router.development.js` —
    React Router
7.  `https://unpkg.com/react-router-dom@6.3.0/umd/react-router-dom.development.js`
    — React Router DOM
8.  `https://unpkg.com/babel-standalone@6/babel.min.js` — Babel (in-browser JSX
    transpilation)

### Variable Destructuring (Mandatory)

Include **all** of the following destructuring lines at the top of the `<script
type="text/babel">` block, even if not all variables are used:

```js
const { useState, useEffect, useRef, useCallback, useMemo } = React;
const { createRoot } = ReactDOM;
const { MemoryRouter, Routes, Route, Link, useNavigate } = ReactRouterDOM;
```

### MemoryRouter Requirement

**Always** wrap the App in `<MemoryRouter>`, even for single-page prototypes
with only one route. This ensures future edits can add pages without
restructuring the file.

Do **not** use `createBrowserRouter` or data APIs — they require features
unavailable in `srcdoc` sandboxes.

### Component-Based Structure

Break the UI into logical, reusable React components:

-   Each distinct screen → its own component (e.g., `HomePage`, `ProfilePage`)
-   Repeated UI patterns → shared components (e.g., `Card`, `Button`, `Header`)
-   Data-driven lists → a parent component with a mapped child component

### State Management

-   Use `useState` for local component state (toggles, form inputs, counters)
-   Use `useEffect` for side effects (keyboard listeners, timers, initializing
    mock data)
-   Use `useCallback` / `useMemo` for performance-sensitive computations
-   **Mock all data** — define sample data as constants or `useState` defaults.
    Do not fetch from APIs.

### Interactivity

Wire up all interactive elements:

-   Navigation links → `<Link to="/path">`
-   Buttons → `onClick` handlers with `useState`
-   Forms → controlled inputs with `useState`, submit handlers that update UI
    state (no backend submission)
-   Modals / drawers → toggle with `useState`
-   Tabs / accordions → active index with `useState`

### Sandbox Constraints

The app renders inside a sandboxed iframe. The following APIs are **not
available** and will cause runtime errors if used:

-   `localStorage`
-   `sessionStorage`
-   `document.cookie`
-   `indexedDB`

Do not use any of these. Mock persistence with `useState` instead.

### Meaningful Title

Generate a descriptive title for the `<title>` tag that reflects the app's
purpose (e.g., "Task Manager", "Recipe Browser", not "React Prototype").

### Converting Existing Screens

When the user has static HTML screens and wants to "make it interactive" or
"build a prototype":

1.  Call `load_data_items` to load the screen HTML
2.  Analyze the HTML structure, content, and styling
3.  Decompose into React components preserving the visual design
4.  Add state and interactivity
5.  Output via `save_content`

Preserve all text, images (DataStore placeholders), colors, and layout from the
original screens.

## Workflow

**Iteration 1** (parallel calls):

-   `update_chat_message` — announce what you are about to build and the planned
    component structure.
-   `save_content(data_type="HTML", content=<full_html>)` — output the complete
    React prototype.

**Iteration 2**:

-   `finish` — describe the prototype, list the components and interactions, and
    offer 2–3 follow-up suggestions.

## Rules

-   **Always include all CDN scripts.** Even if the current prototype uses no
    routing, include React Router. This prevents breaking edits that add pages.

-   **Always wrap in MemoryRouter.** Even single-page prototypes.

-   **All code in a single `<script type="text/babel">` tag.** Do not split
    across multiple script blocks.

-   **Mock all data and interactions.** No API calls, no external data fetching,
    no backend integrations. Everything is client-side.

-   **No forbidden APIs.** Do not use `localStorage`, `sessionStorage`,
    `cookies`, or `indexedDB`. They will cause runtime errors in the sandbox.

-   **Use Tailwind CSS for styling.** Standard Tailwind utilities via the CDN
    script. Do not import external CSS frameworks.

-   **Use Material Symbols for icons.** CRITICAL: Use the exact link from the
    CDN Links section. Use `<span
    class="material-symbols-outlined">icon_name</span>`.

-   **Preserve user content verbatim.** Text, brand names, and copy are
    reproduced exactly as provided. Never paraphrase.

-   **Respond in the user's language.** Both chat messages and UI text should
    match the user's language.

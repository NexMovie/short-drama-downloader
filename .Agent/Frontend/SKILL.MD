---
name: Frontend Development Skill
description: Instructions and standards for building high-quality, premium Vue 3 + Tailwind CSS frontends in this project.
---

# Frontend Development Standards

This skill provides the architectural and design standards for this project's frontend (Tauri + Vue 3).

## 🛠 Tech Stack
- **Framework**: [Vue 3](https://vuejs.org/) (Composition API with `<script setup>`)
- **State Management**: [Pinia](https://pinia.vuejs.org/)
- **Styling**: [Tailwind CSS](https://tailwindcss.com/)
- **Components**: [Radix Vue](https://www.radix-vue.com/) / [Lucide Vue Next](https://lucide.dev/guide/packages/lucide-vue-next)
- **Engine**: [Tauri](https://tauri.app/)
- **Utilities**: `cn()` from `@/lib/utils.ts`

## 🎨 Aesthetics & Design Principles
Follow these rules to ensure a **premium, wow-factor** design:

1. **Dark/Light Mode Strategy**: 
    - Default to a sleek, modern **Dark Mode**.
    - Use HSL-based Tailwind tokens (`primary`, `secondary`, `accent`, `muted`, `background`, `foreground`) from `tailwind.config.cjs`.
    - Avoid hardcoding hex colors (`#ffffff`). Use the CSS variables instead.

2. **Typography**:
    - Use modern, clean fonts like **Inter**, **Roboto**, or **Outfit**.
    - Establish a clear hierarchy with proper heading levels (`h1-h6`).

3. **Visual Excellence**:
    - **Glassmorphism**: Use subtle `backdrop-blur` and translucent backgrounds for overlays.
    - **Borders**: Prefer very thin, subtle borders (`border-border/50`).
    - **Gradients**: Use curated linear gradients for primary accents and background highlights.
    - **Shadows**: Use soft, layered shadows for depth, especially on cards and modals.

4. **Animations & Micro-interactions**:
    - Add smooth hover effects (scale, opacity shifts, background transitions).
    - Use Vue's `<Transition>` and `<TransitionGroup>` for entry/exit animations.
    - Animate interactive state changes (button presses, toggle switches).

## 🏗 Architectural Separation (S.O.C)
To keep the codebase maintainable, follow the **Data Flow Hierarchy**:

1. **API Layer (`src/services/api/`)**: Pure `static` methods for network calls.
2. **State/Logic Layer (`src/composables/` & `src/stores/`)**: Reusable stateful logic.
3. **UI Layer**:
    - **Page-Specific Components**: Create these in a `components/` subfolder inside the page directory (e.g., `src/pages/ShortsLibrary/components/`).
    - **Global Components**: Store in `src/components/` ONLY if shared by multiple pages.
    - **UI Primitives**: Store in `src/components/ui/`.
    - **Rule**: If a file exceeds **400 lines**, it MUST be broken down into local sub-components.

## 🧱 Component Structure
- **Location**:
    - Pages: `src/pages/PageName/index.vue` or `src/pages/PageName.vue`.
    - Local Components: `src/pages/PageName/components/`.
    - Shared: `src/components/`.
- **Best Practices**:
- **UI primitives**: Store in `src/components/ui`.
- **Business components**: Store in `src/components`.
- **Pages**: Store in `src/pages`.
- **Best Practices**:
    - Use `script setup` with TypeScript.
    - Use the `cn()` utility for all class management.
    - Keep logic within Vue's Composition API.
    - Ensure all interactive elements have unique, descriptive IDs.

## 🧩 Refactoring & File Size Rules
To prevent technical debt and "Mega-Files", follow these strict limits:

- **Max File Length**: Any component or page exceeding **400 lines** MUST be refactored.
- **Modal Extraction**: Never keep complex Modal logic inside a Page. Extract them to `src/components/modals`.
- **Logic Extraction**: If a component has more than **3 distinct reactive features** (e.g., Auth, File Upload, Data Table), extract them into **Composables** (`src/composables`).
- **Sub-Componentization**: Patterns like "Cards in a Grid" or "Navigation Sidebars" should always be separate components in `src/components`.
- The new UI must be keep our current adaptive design, like color background, font size, setting, ...

## 🔌 Backend Integration
- **Direct API Access**: The frontend communicates with the **FastAPI (Python)** backend running at `localhost:8000`.
- **API Services Strategy**:
    - **Base Handler**: Use `src/services/api/client.ts` (`ApiClient`) for base `fetch` logic.
    - **Modular Services**: Create dedicated service classes (e.g., `TaskService`, `SoraService`) for each domain.
    - **Methods**: Use standard static methods: `list()`, `get(id)`, `post(data)`, etc.
- **Task Management**:
    - Many backend operations are **Asynchronous Tasks** (e.g., Video Processing).
    - Poll the `TaskService.get(id)` to track progress (0-100%).
    - Handle `PENDING`, `RUNNING`, `COMPLETED`, and `FAILED` states in the UI.
- **Tauri Plugins**: Use `@tauri-apps/api` for native features (file system, window management).

## 🎬 Project Context: MMO Tools
- **Core Functionality**: Video processing (watermark removal, merging), social media automation.
- **Key Modules**: Sora Watermark, YouTube Shorts, ReelShort Downloader.
- **UI Focus**:
    - **Control Panel**: Clean interfaces for configuring automation tasks.
    - **Progress Tracking**: Rich visual feedback for long-running video tasks.
    - **Video Preview**: Integrated players for locally processed videos.

## 📱 Responsive & Accessibility
- Ensure the app layout adapts to both desktop and mobile-sized windows (as configured in Tauri).
- Follow ARIA best practices for Radix Vue components.
- Use Semantic HTML (`<main>`, `<nav>`, `<article>`, `<header>`, `<footer>`).

## 🚀 SEO & Optimization
- **Dynamic Head**: Use `vue-head` (or simple script logic) to manage page titles and meta descriptions.
- **Image Optimization**: Use lightweight formats (WebP).
- **Accessibility**: Conduct lighthouse audits to ensure high accessibility scores.

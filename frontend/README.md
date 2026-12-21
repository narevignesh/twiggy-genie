# Twiggy Genie — React Frontend (Module 3.1 Foundation)

This directory contains the Vite + React UI foundation and API service layer for **Twiggy Genie**.

## Technology Stack

- **React 18 + Vite**
- **Bootstrap 5** (grid and layout utilities) + custom twilight-violet glassmorphism design system (`src/styles/`)
- **React Router** (`src/routes/AppRouter.jsx`)
- **Axios** (`src/services/api.js`) with modular backend service wrappers matching the FastAPI backend
- **Framer Motion** (`MotionConfig reducedMotion="user"`) + CSS animations (`src/styles/animations.css`)
- **Lucide React** icons

## Scope (Module 3.1)

Module 3.1 delivers all 12 core UI pages (`Welcome`, `Login`, `Register`, `Home`, `RestaurantDetails`, `Menu`, `Cart`, `OrderPreview`, `Orders`, `OrderTracking`, `AIChat`, `Profile`), reusable UI components, and the API service foundation. Live authentication, order submission, and Gemini/MCP chat wiring belong to Module 3.2; preview screens are explicitly labeled as UI preview mode.

## Commands

```powershell
cd frontend
npm install
npm run dev      # Start Vite dev server at http://127.0.0.1:5173
npm run build    # Production bundle build to frontend/dist/
```

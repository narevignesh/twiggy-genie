# Twiggy Genie — React Frontend

Single-page React 18 + Vite application for **Twiggy Genie**, integrated with the FastAPI REST API, Server-Sent Events (SSE) streams, and MCP-backed Gemini AI assistant.

## Technology Stack

- **React 18 + Vite 6**
- **Bootstrap 5** grid utilities + custom midnight-violet glassmorphism design system (`src/styles/`)
- **React Router DOM v6** (`12` routes in `src/routes/AppRouter.jsx`)
- **Axios** + native Fetch **ReadableStream SSE** (`src/services/api.js`)
- **Framer Motion** (`MotionConfig reducedMotion="user"`) & **Lucide React** icons

## Integrated Features

- User signup, login, Bearer JWT session persistence, and profile preferences (`diet`, `allergens`, `budget`, `city`, `delivery_address`)
- Restaurant discovery (`q`, `city`, `cuisine`, `veg_only`, `is_open`, `max_eta`) and dietary/allergen-safe menu browsing (`veg_type`, `jain_friendly`, price, spice level, `max_prep_minutes`)
- Real backend cart synchronization, optimistic `version` handling, and server-verified order preview + explicit confirmation (`> ₹2,000` gate)
- Live streaming Gemini AI chat (`POST /api/agent/chat/stream`) with real-time MCP tool traces, embedded **Live Cart** panel, and multi-turn order confirmation
- Simulated order lifecycle tracking with live SSE updates (`GET /api/orders/{order_id}/stream`), cancellation (`PLACED`/`ACCEPTED`), and user-scoped AI Preference Memory controls (`/profile`)

## Live Deployment

- **Production Web App (Vercel):** https://twiggy-genie-sigma-mauve.vercel.app
- **Production Backend API (Render):** https://twiggy-genie-backend-13qy.onrender.com
- **Environment Variable:** `VITE_API_BASE_URL` points production builds to `https://twiggy-genie-backend-13qy.onrender.com` (falling back to `http://127.0.0.1:8000` locally).
- **SPA Routing:** [`vercel.json`](vercel.json) rewrites all client-side routes to `/index.html` so direct page loads and refreshes work across all 12 React Router routes.

## Commands

```powershell
cd frontend
npm install
npm run dev      # Start Vite dev server at http://127.0.0.1:5173
npm run build    # Production bundle build to frontend/dist/
```

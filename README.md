# 🚦 TRAFFIQ — Traffic Intelligence Command Center

Real-time traffic detection dashboard powered by **YOLOv8n** on Google Colab T4 GPU,
streamed over WebSocket to a React.js frontend.

---

## Architecture

```
YouTube / MP4 Video
       │
       ▼
YOLOv8n (Colab T4 GPU)
       │  detections + annotated frames
       ▼
WebSocket Server (port 8765)
       │
  ngrok TCP tunnel
       │
       ▼
React Dashboard (localhost:3000)
  ├── Live video feed (annotated frames)
  ├── Trend line chart (rolling 40 points)
  ├── Pie chart (class distribution)
  ├── Bar chart (peak indicator)
  └── Event log (scrolling detections)
```

---

## Quick Start

### 1 — Frontend (React)

```bash
git clone https://github.com/YOUR_USERNAME/traffiq-dashboard
cd traffiq-dashboard
npm install
npm start
# Opens at http://localhost:3000
```

> Click **"DEMO MODE"** in the header to test charts with mock data — no backend needed.

### 2 — Backend (Google Colab)

1. Open `traffiq_yolov8_streaming.ipynb` in [Google Colab](https://colab.research.google.com)
2. Set runtime: **Runtime → Change runtime type → T4 GPU**
3. In Cell 5, replace `YOUR_NGROK_TOKEN_HERE` with your token from [ngrok.com](https://ngrok.com) (free)
4. Run all cells in order
5. Copy the printed `Public WebSocket URL` (looks like `ws://X.tcp.ngrok.io:PORT`)
6. Paste it as `WS_URL` in `src/App.js` (line ~18), then `npm start` again

---

## Cloudflare Pages Hosting

```bash
# Build the React app
npm run build

# Deploy to Cloudflare Pages (one-time setup)
npx wrangler pages deploy build --project-name traffiq-dashboard
```

Or drag-and-drop the `build/` folder at [pages.cloudflare.com](https://pages.cloudflare.com).

> **Note:** The hosted frontend connects to your *ngrok WebSocket URL* from Colab.
> Update `WS_URL` before building for production.

---

## Submission Checklist

| Item | What to submit |
|------|----------------|
| **Colab Notebook** | `traffiq_yolov8_streaming.ipynb` (this repo) |
| **Frontend Code** | GitHub repo link |
| **Video Demo** | Screen recording showing live inference + charts (OBS / Loom) |
| **Hosted Dashboard** | Cloudflare Pages URL |

### How to record the demo video
- Use **OBS Studio** (free) or **Loom**
- Show: Colab running inference → dashboard loading → charts updating → event log scrolling
- Aim for 60–90 seconds
- Upload to YouTube (unlisted) or Google Drive and share the link

---

## Project Structure

```
traffiq-dashboard/
├── public/
│   └── index.html
├── src/
│   ├── App.js          ← main dashboard (all components)
│   └── index.js
├── traffiq_yolov8_streaming.ipynb   ← Colab backend
├── package.json
└── README.md
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| ML Model | YOLOv8n (Ultralytics) |
| GPU | Google Colab T4 |
| Video | yt-dlp / MP4 |
| Streaming | WebSocket (websockets library) |
| Tunnel | ngrok TCP |
| Frontend | React 18 |
| Charts | Recharts |
| Styling | Inline CSS (design system) |
| Hosting | Cloudflare Pages |

---

## Originality & Plagiarism

All code in this repository is **original work**:
- The React dashboard components, layout, color system, and event log are written from scratch
- The Colab inference pipeline wraps the Ultralytics public API (properly attributed)
- The WebSocket + ngrok streaming pattern is a standard integration, not copied from any source
- Recharts is used under its MIT license

---

## License

MIT — free to use and modify.
# traffic-dashboard
# traffic-dashboard

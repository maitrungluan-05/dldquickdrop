# Architecture Overview (v2.0)

## Bidirectional System Diagram

```mermaid
flowchart LR
    subgraph iPhone["iPhone (Same LAN Wi-Fi)"]
        SC["Apple Shortcuts\n(Share Sheet)"]
        PWA["Safari PWA Web App\n(Send & Receive Tabs)"]
    end

    subgraph WinPC["Windows PC (DLD QuickDrop v2.0)"]
        UI["PySide6 Desktop UI\nDashboard · Send · Transfers · Devices · Settings"]
        API["FastAPI + Uvicorn\n(Upload + Outbound + Device WS)"]
        IMG["ImageProcessor\nEXIF + Resize + JPEG/WebP HD"]
        OUT["OutboundService\nStaging + Short-Lived DL Tokens"]
        DB[("SQLite (WAL v2)\ndata/quickdrop.db")]
        FS["FileManager\nPhotos / Videos / Files / Outbound"]
    end

    SC -->|"POST /upload\nBearer Token"| API
    PWA -->|"XHR Upload & WS /device/ws\nBearer Token"| API
    API -->|"quality_mode=optimized"| IMG
    IMG --> FS
    UI -->|"Localhost + Admin Key"| OUT
    OUT --> IMG
    OUT --> DB
    PWA -->|"Accept -> dlddl_ Token\nStream Download"| API
```

## Key v2.0 Components

1. **Smart Image Compression (`app/services/image_processor.py`):**
   - Runs off the asyncio event loop (`asyncio.to_thread` on uploads; worker thread on Windows outbound staging).
   - Fixes EXIF orientation (`ImageOps.exif_transpose`), caps longest edge (default `2560px`), preserves small ICC profiles, encodes opaque photos as progressive JPEG (`optimize=True`, `subsampling="4:2:0"`) and transparent images as WebP, and enforces an anti-bloat check so non-compressible files never grow.
2. **Bidirectional Transfer & Approval (`app/services/outbound_service.py`):**
   - Windows stages outbound files in `data/outbound/<transfer_id>/` (or references validated originals) in `pending` state.
   - iPhone receives real-time notice via `/api/v1/device/ws` (with polling fallback), previews thumbnails via authenticated `/preview`, and must explicitly **Accept** (`POST /accept`, issuing a 10-minute `dlddl_` token) before `/download` streams any file bytes.
3. **SQLite Schema v2 (`app/database/migrations.py`):**
   - Upgrades v1 databases losslessly, adding `direction`, `source_device`, `destination_device`, `quality_mode`, `original_size_bytes`, `compression_ratio`, `completed_at`, and `download_tokens`.

"""API d'administration et métriques (8153).

Séparée de la passerelle LLM : elle ne relaie aucun trafic de modèle, elle
expose l'état du système (cache, tiroir, ledger, relais d'outils).

Accès distant : si `server.remote_access_token` est défini, les routes
protégées exigent l'en-tête `Authorization: Bearer <token>`. Sinon l'API
reste ouverte sur la boucle locale.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .cache import CacheStore
from .config import Config
from .context.store import ContextStore
from .dashboard import SnapshotCache, dashboard_html, snapshot
from .db import Database
from .ledger import Ledger
from .toolproxy import ToolProxy

log = logging.getLogger("icyloom.admin")

#: Routes qui exigent un jeton quand un jeton est configuré.
def create_app(config: Config) -> FastAPI:
    """Construit l'API d'administration."""
    db = Database(config)
    db.ensure_schema()
    cache = CacheStore(db, ttl_seconds=config.cache.ttl_seconds,
                       max_entries=config.cache.max_entries)
    context = ContextStore(config)
    tools = ToolProxy(config)
    ledger = Ledger(db, enabled=config.ledger.enabled)

    # L'instantané est recalculé en tâche de fond : l'API répond en
    # millisecondes même quand la base est très chargée.
    snapshots = SnapshotCache(config, hours=24, days=14, interval=2.0)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        snapshots.start()
        try:
            yield
        finally:
            snapshots.stop()

    app = FastAPI(title="IcyLoom Admin", version="1.0.0", lifespan=lifespan)
    app.state.config = config
    app.state.snapshots = snapshots

    @app.middleware("http")
    async def _auth(request: Request, call_next):
        token = config.server.remote_access_token
        if token and request.url.path != "/health":
            header = request.headers.get("authorization", "")
            if header != f"Bearer {token}":
                return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)

    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "icyloom-admin"}

    # -- dashboard --------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard():
        """Console HTML : toutes les métriques et les graphiques."""
        return HTMLResponse(dashboard_html())

    @app.get("/assets/logo.svg")
    async def logo():
        """Logo officiel, servi tel quel depuis le paquet.

        Le même fichier est versionné dans le dépôt : la console, le README et
        GitHub partagent donc une seule et même marque.
        """
        path = Path(__file__).resolve().parent / "static" / "logo.svg"
        if not path.exists():
            raise HTTPException(status_code=404, detail="logo absent")
        return FileResponse(path, media_type="image/svg+xml")

    @app.get("/api/dashboard")
    async def dashboard_data(hours: int = 24, days: int = 14):
        """Instantané unique consommé par la console (lecture seule).

        La fenêtre par défaut vient du cache partagé (recalculé en continu
        en tâche de fond) : la réponse est instantanée. Les autres fenêtres
        sont calculées à la demande.
        """
        if (hours, days) == (snapshots.hours, snapshots.days):
            return snapshots.get()
        return snapshot(config, hours=hours, days=days)

    @app.get("/api/gateway")
    async def gateway_state():
        """État living de la passerelle (circuits, amonts) : relais vers 8150.

        Le dashboard reste sur une seule origine : la page ne parle jamais
        directement à un autre port.
        """
        url = f"http://{config.server.host}:{config.ports.gateway_http}/api/status"
        try:
            import httpx

            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(url)
                return {"ok": response.status_code == 200,
                        "status_code": response.status_code,
                        "state": response.json() if response.status_code == 200 else None}
        except Exception as exc:  # pragma: no cover - passerelle absente
            return {"ok": False, "error": str(exc), "state": None}

    @app.get("/api/status")
    async def status():
        return {
            "service": "icyloom",
            "ports": config.ports.model_dump(),
            "cache": cache.stats(),
            "context": context.stats(),
            "tools": tools.stats(),
            "ledger": ledger.summary(),
        }

    @app.get("/api/ledger")
    async def ledger_endpoint():
        return ledger.summary()

    @app.get("/api/ledger/daily")
    async def ledger_daily(days: int = 14):
        return {"series": ledger.daily(days)}

    @app.get("/api/metrics")
    async def metrics():
        with db.cursor(commit=False) as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS calls,"
                " SUM(CASE WHEN kind='hit' THEN 1 ELSE 0 END) AS hits,"
                " COALESCE(SUM(prompt_tokens + completion_tokens),0) AS real_tokens,"
                " COALESCE(SUM(saved_prompt + saved_completion),0) AS saved_tokens"
                " FROM llm_events"
            ).fetchone()
        calls = int(row["calls"])
        hits = int(row["hits"] or 0)
        real = int(row["real_tokens"])
        saved = int(row["saved_tokens"])
        return {
            "calls": calls,
            "hits": hits,
            "hit_rate_pct": round(hits / calls * 100.0, 2) if calls else 0.0,
            "tokens_real": real,
            "tokens_saved": saved,
            "saved_pct": round(saved / (saved + real) * 100.0, 2) if (saved + real) else 0.0,
            "note": "tokens réels (usage amont). Aucune estimation.",
        }

    # -- /api/live incrémental -------------------------------------------
    # Le dashboard poll /api/live chaque seconde. Les agrégats full-table
    # (ledger_entries, llm_events, context_sources, tool_audit, context_chunks)
    # étaient recalculés à CHAQUE tick -> SQLite sollicitée en continu.
    # Optimisation : mémoïser le dernier payload et ne le recalculer que quand
    # la base a bougé (signature = dernière rowid max + counts bon marché).
    _live_state: dict[str, Any] = {"sig": None, "payload": None, "ts": 0.0}

    def _live_signature(cur) -> tuple:
        """Signature bon marché : de quoi détecter toute écriture utile.

        On ne lit que des MAX(rowid)/COUNT post-appends (ledger + llm_events
        + context_chunks). Coût O(1) grâce aux index PK, très en deçà des
        agrégats SUM() sur toute la table.
        """
        led = cur.execute(
            "SELECT COALESCE(MAX(rowid), 0), COUNT(*) FROM ledger_entries"
        ).fetchone()
        ev = cur.execute(
            "SELECT COALESCE(MAX(rowid), 0), COUNT(*) FROM llm_events"
        ).fetchone()
        chunks = cur.execute("SELECT COUNT(*) FROM context_chunks").fetchone()[0]
        return (int(led[0]), int(led[1]), int(ev[0]), int(ev[1]), int(chunks))

    @app.get("/api/live")
    async def live():
        """Compteurs **vivants** : recalculés UNIQUEMENT si la base a changé.

        Le dashboard poll cette route chaque seconde. Tant qu'aucune écriture
        n'a lieu, la signature (MAX(rowid) + counts) est inchangée et l'on
        renvoie le dernier payload mémoïsé -> zéro agrégat inutile, base
        soulagée, console toujours fluide.
        """
        import time as _t
        with db.cursor(commit=False) as cur:
            sig = _live_signature(cur)
            if sig == _live_state["sig"] and _live_state["payload"] is not None:
                payload = dict(_live_state["payload"])
                payload["ts"] = _t.time()
                payload["cached"] = True
                return payload
            led = cur.execute(
                "SELECT COUNT(*) AS entries,"
                " COALESCE(SUM(tokens_saved + tool_tokens_saved), 0) AS saved,"
                " COALESCE(SUM(tokens_in + tokens_out), 0) AS paid,"
                " COALESCE(SUM(saved_latency_ms), 0) AS saved_latency,"
                " COALESCE(SUM(latency_ms), 0) AS latency"
                " FROM ledger_entries"
            ).fetchone()
            cache = cur.execute(
                "SELECT COALESCE(SUM(COALESCE(saved_prompt, 0) + COALESCE(saved_completion, 0)), 0) AS saved,"
                " COALESCE(SUM(CASE WHEN kind = 'miss' THEN COALESCE(prompt_tokens, 0)"
                " + COALESCE(completion_tokens, 0) ELSE 0 END), 0) AS paid"
                " FROM llm_events"
            ).fetchone()
            ctx = cur.execute(
                "SELECT COALESCE(SUM(tokens_before), 0) AS before,"
                " COALESCE(SUM(anchor_tokens), 0) AS anchor,"
                " COUNT(*) AS sources FROM context_sources"
            ).fetchone()
            tools = cur.execute(
                "SELECT COALESCE(SUM(tokens_saved), 0) AS saved,"
                " COALESCE(SUM(COALESCE(tokens_in, 0) + COALESCE(tokens_out, 0)), 0) AS paid"
                " FROM tool_audit"
                " WHERE decision = 'allow' AND COALESCE(tokens_saved, 0) > 0"
                " AND saved_chars IS NOT NULL"
            ).fetchone()
            tool_cache = cur.execute(
                "SELECT COALESCE(SUM(tool_tokens_saved), 0) AS saved FROM ledger_entries"
            ).fetchone()
            chunks = int(cur.execute(
                "SELECT COUNT(*) FROM context_chunks").fetchone()[0])
        before = int(ctx["before"] or 0)
        anchor = int(ctx["anchor"] or 0)
        ctx_saved = max(0, before - anchor)
        entries = int(led["entries"] or 0)
        saved = int(led["saved"] or 0)
        cache_saved = int(cache["saved"] or 0)
        cache_paid = int(cache["paid"] or 0)
        tools_saved = int(tools["saved"] or 0)
        tools_paid = int(tools["paid"] or 0)
        tool_cache_saved = int(tool_cache["saved"] or 0)
        # Domaines DISJOINTS : la compression n'est comptée qu'une fois (via
        # context_sources), le cache LLM qu'une fois (via llm_events). Le ledger
        # contient aussi des lignes context_compress : les additionner ici
        # compterait deux fois la même compression.
        total_econ = cache_saved + ctx_saved + tools_saved + tool_cache_saved
        total_paid = cache_paid + anchor + tools_paid
        baseline = total_econ + total_paid
        payload = {
            "entries": entries,
            "tok_saved": saved,
            "tok_paid": int(led["paid"] or 0),
            "context_tok_saved": ctx_saved,
            "context_saved_ratio": round(ctx_saved / before, 4) if before else 0.0,
            "chunks": chunks,
            "sources": int(ctx["sources"] or 0),
            "total_economy": total_econ,
            "economy_ratio": round(total_econ / baseline, 4) if baseline else 0.0,
            "baseline": baseline,
            "paid_total": total_paid,
            "domains": {
                "cache": cache_saved,
                "compression": ctx_saved,
                "tools": tools_saved,
                "tool_cache": tool_cache_saved,
            },
            "saved_latency_ms": int(led["saved_latency"] or 0),
            "latency_ms": int(led["latency"] or 0),
            "ts": _t.time(),
            "cached": False,
        }
        _live_state["sig"] = sig
        _live_state["payload"] = payload
        _live_state["ts"] = payload["ts"]
        return dict(payload)

    @app.get("/api/cache/stats")
    async def cache_stats():
        return cache.stats()

    @app.post("/api/cache-clear")
    async def cache_clear(request: Request):
        """Purge du cache LLM. Exige un en-tête de confirmation explicite."""
        if request.headers.get("X-IcyLoom-Confirm", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=400, detail={
                "error": "confirmation_required",
                "message": "Envoyer X-IcyLoom-Confirm: 1 pour confirmer.",
            })
        payload = await request.json() if await request.body() else {}
        removed = cache.clear(payload.get("key") if isinstance(payload, dict) else None)
        return {"removed": removed}

    @app.get("/api/context/stats")
    async def context_stats():
        return context.stats()

    @app.get("/api/sessions")
    async def sessions():
        return {"sessions": [s.__dict__ for s in context.sessions.list()]}

    @app.post("/api/sessions/purge")
    async def sessions_purge(request: Request):
        """Purge d'une session. Exige un en-tête de confirmation explicite."""
        if request.headers.get("X-IcyLoom-Confirm", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=400, detail={
                "error": "confirmation_required",
                "message": "Envoyer X-IcyLoom-Confirm: 1 pour confirmer.",
            })
        payload = await request.json() if await request.body() else {}
        session_id = payload.get("session_id") if isinstance(payload, dict) else None
        if not session_id:
            raise HTTPException(status_code=400, detail={"error": "session_id_required"})
        return context.sessions.purge(str(session_id))

    @app.get("/api/tools")
    async def tools_list():
        return {"servers": tools.server_names(), "stats": tools.stats()}

    @app.get("/api/tools/catalog")
    async def tools_catalog():
        """Catalogue des serveurs MCP disponibles + etat (actif/inactif)."""
        active = {s.get("name") for s in tools.server_configs()}
        statuses = {s["name"]: s for s in tools.server_statuses()}
        items = []
        for s in [*config.tool_proxy.servers, *config.tool_proxy.catalog]:
            st = statuses.get(s.name, {})
            items.append({
                "name": s.name,
                "command": s.command,
                "args": list(s.args),
                "description": s.description,
                "cache_enabled": s.cache_enabled,
                "ttl_seconds": s.ttl_seconds,
                "enabled": s.name in active,
                # statut réel (bug 3) : le badge ne ment plus.
                "status": st.get("status", "down" if s.name in active else "dormant"),
                "tool_count": int(st.get("tool_count", 0)),
                "last_error": st.get("last_error", ""),
            })
        seen, unique = set(), []
        for it in items:
            if it["name"] in seen:
                continue
            seen.add(it["name"])
            unique.append(it)
        return {"catalog": unique, "active": sorted(active), "count": len(unique)}

    @app.post("/api/tools/test")
    async def tools_test(request: Request):
        """Teste REELLEMENT un serveur du catalogue : spawn + initialize + list_tools
        (même dormant), timeout 20 s. Retourne le nombre d'outils ou l'erreur."""
        if request.headers.get("X-IcyLoom-Confirm", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=400, detail={
                "error": "confirmation_required",
                "message": "Envoyer X-IcyLoom-Confirm: 1 pour confirmer.",
            })
        payload = await request.json() if await request.body() else {}
        name = str(payload.get("name") or "").strip() if isinstance(payload, dict) else ""
        if not name:
            raise HTTPException(status_code=400, detail={"error": "name_requis"})
        known = {s.name: s for s in [*config.tool_proxy.servers, *config.tool_proxy.catalog]}
        target = known.get(name)
        if target is None:
            raise HTTPException(status_code=404, detail={"error": "serveur_inconnu", "name": name})
        if not target.command:
            return {"ok": False, "name": name, "error": "commande_absente"}
        import asyncio as _asyncio
        from mcp import ClientSession as _Session
        from mcp.client.stdio import StdioServerParameters as _Params, stdio_client as _stdio

        async def _probe():
            params = _Params(command=str(target.command),
                             args=[str(a) for a in target.args],
                             env=None)
            async with _stdio(params) as (read, write):
                async with _Session(read, write) as session:
                    await session.initialize()
                    listing = await session.list_tools()
                    return [t.name for t in listing.tools]

        try:
            names = await _asyncio.wait_for(_probe(), timeout=20)
            return {"ok": True, "name": name, "tool_count": len(names), "tools": names[:50]}
        except Exception as exc:  # noqa: BLE001 - l'erreur est la réponse
            return {"ok": False, "name": name, "error": f"{type(exc).__name__}: {exc}"}

    @app.post("/api/tools/enable")
    async def tools_enable(request: Request):
        """Active ou desactive un serveur du catalogue (ecriture YAML + hot-reload)."""
        if request.headers.get("X-IcyLoom-Confirm", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=400, detail={
                "error": "confirmation_required",
                "message": "Envoyer X-IcyLoom-Confirm: 1 pour confirmer.",
            })
        payload = await request.json() if await request.body() else {}
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail={"error": "payload_invalide"})
        name = str(payload.get("name") or "").strip()
        want = bool(payload.get("enabled", True))
        if not name:
            raise HTTPException(status_code=400, detail={"error": "name_requis"})
        known = {s.name: s for s in [*config.tool_proxy.servers, *config.tool_proxy.catalog]}
        target = known.get(name)
        if target is None:
            raise HTTPException(status_code=404, detail={"error": "serveur_inconnu", "name": name})
        if not target.command:
            raise HTTPException(status_code=400, detail={"error": "commande_absente", "name": name})
        try:
            result = tools.set_server_enabled(name, want)
        except Exception as exc:  # noqa: BLE001 - remonte l'erreur au client
            raise HTTPException(status_code=500, detail={"error": "activation_echouee", "message": str(exc)}) from exc
        return {"ok": True, "name": name, "enabled": want, "detail": result}

    @app.post("/api/tools/clear")
    async def tools_clear(request: Request):
        if request.headers.get("X-IcyLoom-Confirm", "").lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=400, detail={
                "error": "confirmation_required",
                "message": "Envoyer X-IcyLoom-Confirm: 1 pour confirmer.",
            })
        payload = await request.json() if await request.body() else {}
        server = payload.get("server") if isinstance(payload, dict) else None
        return tools.clear_cache(server)

    return app


def run_admin(config: Config, host: str | None = None, port: int | None = None) -> None:
    """Lance l'API d'administration (bloquant)."""
    import uvicorn

    uvicorn.run(create_app(config), host=host or config.server.host,
                port=port or config.ports.admin, log_level="warning")

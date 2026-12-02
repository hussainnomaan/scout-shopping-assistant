"""Capture actual Project 1 and Project 2 scenarios, using local sample rules or a running server.

python run_demo.py                                   # Project 1 scenarios, labeled sample engine
python run_demo.py --project2                        # Project 2: agents, web demo failures, shared deals
python run_demo.py --project2 --source web --server http://127.0.0.1:8000 --engine gemini
                                                     # live Gemini + Tavily/Parallel keys held by the webapp
"""
import argparse
import json
from pathlib import Path
import secrets
import time
from uuid import uuid4

import httpx
from shopping_assistant import ROOT, ShoppingService, records


class RemoteService:
    """Drives a running webapp the way the browser does: one signed-in account (session cookie) per demo user.

    The demo names its users; each name becomes a fresh account with a random password that lives only in
    this process. The server never receives a user ID, only the session cookie of the right account.
    """

    def __init__(self, server, request_delay=0):
        self.server, self.request_delay = server, request_delay
        self.client = httpx.Client(base_url=server, timeout=55)  # signed in as the first demo account
        self.accounts = {}

    def as_user(self, user_id):
        if user_id not in self.accounts:
            client = self.client if not self.accounts else httpx.Client(base_url=self.server, timeout=55)
            response = client.post("/api/auth/signup", json={"username": f"{user_id}-{uuid4().hex[:6]}",
                                                              "password": secrets.token_urlsafe(18), "display_name": user_id})
            response.raise_for_status()
            self.accounts[user_id] = (client, response.json()["user"]["id"])
        return self.accounts[user_id][0]

    def account_id(self, user_id):
        self.as_user(user_id)
        return self.accounts[user_id][1]

    def wait(self, client, response):
        response.raise_for_status()
        job_id = response.json()["job_id"]
        deadline = time.monotonic() + 160
        while time.monotonic() < deadline:
            data = client.get(f"/api/jobs/{job_id}").json()
            if data["state"] == "error":
                raise RuntimeError(data["error"])
            if data["state"] == "complete":
                return data["result"]
            time.sleep(.3)
        raise TimeoutError("Scenario exceeded its execution limit.")

    def start(self, user_id, request, mode="shop", engine="sample", use_memory=True, data_source="catalog", faults=()):
        client = self.as_user(user_id)
        if engine == "gemini" and self.request_delay:
            time.sleep(self.request_delay)
        return self.wait(client, client.post("/api/runs", json={"request": request, "mode": mode, "engine": engine,
                                                                "use_memory": use_memory, "data_source": data_source, "faults": list(faults)}))

    def share(self, user_id, thread_id):
        client = self.as_user(user_id)
        return self.wait(client, client.post(f"/api/runs/{thread_id}/share"))

    def deals(self):
        return self.client.get("/api/deals").json()["deals"]

    def resume(self, user_id, thread_id, value):
        client = self.as_user(user_id)
        return self.wait(client, client.post(f"/api/runs/{thread_id}/resume", json={"value": value}))

    def memory(self, user_id):
        return self.as_user(user_id).get("/api/memories").json()["records"]


def demonstrate(service, engine="sample", user_id="demo-student", on_record=None, existing=None):
    results, checks = dict(existing or {}), []
    def record(name, result, expected):
        results[name] = result
        if result.get("error"):
            if on_record:
                on_record(results, checks + [f"FAIL {name}: {result['error']}"])
            raise RuntimeError(result["error"])
        assert result["status"] == expected, (name, result["status"], expected)
        line = f"PASS {name}: expected={expected}; actual={result['status']}; thread={result['thread_id'][:8]}; engine={result['engine_label']}"
        checks.append(line)
        print(line, flush=True)
        if on_record:
            on_record(results, checks)

    def case(name, expected, action):
        prior = results.get(name, {})
        if prior.get("status") == expected and not prior.get("error"):
            record(name, prior, expected)
            return prior
        result = action()
        record(name, result, expected)
        return result

    goal = "Find the cheapest wireless headphones under $150 with noise cancellation."
    r = case("normal_paused", "WAITING_APPROVAL", lambda: service.start(user_id, goal, engine=engine, use_memory=False))
    case("normal_approved", "SIMULATED_CONFIRMED", lambda: service.resume(user_id,r["thread_id"],True))
    for name,text in [("fit","I generally prefer over-ear headphones."),("condition","I generally buy new products only.")]:
        r = case("memory_"+name+"_paused", "MEMORY_PROPOSED", lambda: service.start(user_id,text,mode="remember",engine=engine))
        case("memory_"+name+"_saved", "MEMORY_SAVED", lambda: service.resume(user_id,r["thread_id"],True))
    r = case("later_using_two_memories", "WAITING_APPROVAL", lambda: service.start(user_id,goal,engine=engine))
    assert len(r["selected_memories"]) == 2
    assert r["effective_constraints"]["condition"] == "new"
    assert r["effective_constraints"]["form_factor"] == "over-ear"
    case("purchase_rejected", "CANCELLED", lambda: service.resume(user_id,r["thread_id"],False))
    r = case("correction_paused", "MEMORY_PROPOSED", lambda: service.start(user_id,"From now on, refurbished products are acceptable.",mode="remember",engine=engine))
    case("correction_saved", "MEMORY_SAVED", lambda: service.resume(user_id,r["thread_id"],True))
    r = case("later_after_correction", "WAITING_APPROVAL", lambda: service.start(user_id,goal,engine=engine))
    assert r["effective_constraints"]["condition"] == "any"
    case("temporary_not_saved", "NOT_STORED", lambda: service.start(user_id,"Refurbished is acceptable for this purchase.",mode="remember",engine=engine))
    r = case("memory_rejection_paused", "MEMORY_PROPOSED", lambda: service.start(user_id,"I generally prefer in-ear headphones.",mode="remember",engine=engine))
    case("memory_rejected", "MEMORY_REJECTED", lambda: service.resume(user_id,r["thread_id"],False))
    case("no_matching_offer", "NO_MATCHES", lambda: service.start(user_id,"Find new headphones under $20 with noise cancellation.",engine=engine))
    results["memory_history"] = service.memory(user_id) if isinstance(service,RemoteService) else records(service.store,user_id,True)
    assert len([m for m in results["memory_history"] if m["status"]=="active"]) == 2
    assert len(results["memory_history"]) == 3
    before=results["normal_paused"]["recommendation"]["offer_id"]
    after=results["later_using_two_memories"]["recommendation"]["offer_id"]
    assert before != after
    checks.append(f"PASS memory comparison: without={before}; with={after}; corrected condition=any")
    return results, checks


def demonstrate_project2(service, engine="sample", source="web_demo", user_id="demo-p2", other_user="demo-p2-friend"):
    """Collaborating agents, failure handling, and shared memory. Decisions are scripted mock-human inputs."""
    results, checks = {}, []
    def record(name, result, expected, note=""):
        results[name] = result
        if result.get("error"):
            raise RuntimeError(f"{name}: {result['error']}")
        assert result["status"] == expected, (name, result["status"], expected)
        agents = sorted({e.get("agent") for e in result.get("audit_log", [])} & {"planner", "researcher", "reviewer"})
        line = (f"PASS {name}: expected={expected}; actual={result['status']}; agents={'+'.join(agents) or '-'}; "
                f"source={result.get('source_label', '-')}" + (f"; {note}" if note else ""))
        checks.append(line)
        print(line, flush=True)
        return result

    goal = "Find over-ear headphones under $150 with noise cancellation. Ship to 60056."
    r = record("web_search_paused", service.start(user_id, goal, engine=engine, data_source=source), "WAITING_APPROVAL")
    offer = r["proposed_action"]["offer"]
    assert offer["source_type"] == source and offer.get("evidence"), "web offer must carry a source quote"
    checks[-1] += f"; pick={offer['product_name']} @ {offer['retailer']} {offer['total_price']}; tax={(r['proposed_action'].get('tax') or {}).get('tax')}"
    bought = record("web_purchase_approved", service.resume(user_id, r["thread_id"], True), "SIMULATED_CONFIRMED")
    s = record("share_paused", service.share(user_id, bought["thread_id"]), "SHARE_PROPOSED")
    record("share_rejected", service.resume(user_id, s["thread_id"], False), "SHARE_REJECTED")
    s = record("share_again_paused", service.share(user_id, bought["thread_id"]), "SHARE_PROPOSED")
    record("deal_shared", service.resume(user_id, s["thread_id"], True), "DEAL_SHARED")
    other = record("other_user_uses_shared_lead", service.start(other_user, goal, engine=engine, data_source=source), "WAITING_APPROVAL")
    assert other["community_leads"] and not other["selected_memories"], "lead shared, private memory not shared"
    checks[-1] += f"; leads={len(other['community_leads'])}; re-found={sum(1 for o in other['offers'] if o.get('community_lead'))}"
    if source == "web_demo":
        for fault, expected in [("provider_timeout", "WAITING_APPROVAL"), ("all_providers_down", "WAITING_APPROVAL"),
                                ("prompt_injection", "WAITING_APPROVAL"), ("stale_results", "WAITING_APPROVAL"),
                                ("bad_extraction", "WAITING_APPROVAL")]:
            f = record("failure_" + fault, service.start(user_id, goal, engine=engine, data_source=source, faults=[fault]), expected)
            research = f["research"]
            checks[-1] += (f"; providers={[(a['provider'], a['ok']) for a in research['attempts']]}; fallback={research['fallback']}; "
                           f"quarantined={len(research['quarantined'])}; revisions={f['revision_count']}; rejected={f['review']['rejected']}")
    record("no_verified_match", service.start(user_id, "Find over-ear headphones under $15 with noise cancellation.", engine=engine, data_source=source), "NO_MATCHES")
    results["shared_deals"] = service.deals()
    return results, checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server")
    parser.add_argument("--engine", choices=["sample","gemini"], default="sample")
    parser.add_argument("--output-dir", default=str(ROOT/"evidence"/"sample"))
    parser.add_argument("--request-delay", type=float, default=25, help="Seconds between live starts to respect model rate limits")
    parser.add_argument("--continue-evidence", action="store_true", help="Continue saved scenarios in the same running server without repeating approved writes")
    parser.add_argument("--project2", action="store_true", help="Capture Project 2 multi-agent and failure scenarios")
    parser.add_argument("--source", choices=["web_demo", "web", "catalog"], default="web_demo")
    args = parser.parse_args()
    if args.project2:
        folder = Path(args.output_dir if args.output_dir != str(ROOT/"evidence"/"sample") else ROOT/"evidence"/f"project2-{args.engine}-{args.source}")
        folder.mkdir(parents=True, exist_ok=True)
        if args.engine == "gemini" and not args.server:
            parser.error("Use --server to run live Gemini with the keys held by the webapp.")
        service = RemoteService(args.server, args.request_delay) if args.server else ShoppingService(search_keys={})
        tag = uuid4().hex[:8]
        results, checks = demonstrate_project2(service, args.engine, args.source, f"demo-{tag}", f"demo-{tag}-friend")
        (folder/"scenarios.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        (folder/"scenario_output.txt").write_text("\n".join(checks)+"\n", encoding="utf-8")
        graph = service.client.get("/api/architecture").json() if args.server else service.architecture()
        (folder/"graph.mmd").write_text(graph["mermaid"], encoding="utf-8")
        print(f"Saved {len(results)} Project 2 scenario states to {folder}")
        raise SystemExit(0)
    if args.engine=="gemini" and not args.server:
        parser.error("Use --server to run live Gemini with the key held by the webapp.")
    folder = Path(args.output_dir)
    folder.mkdir(parents=True,exist_ok=True)
    def capture(results, checks):
        (folder/"scenarios.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
        (folder/"scenario_output.txt").write_text("\n".join(checks)+"\n",encoding="utf-8")
    service = RemoteService(args.server,args.request_delay) if args.server else ShoppingService()
    if args.continue_evidence and args.server:
        parser.error("--continue-evidence cannot sign back in to the earlier demo account (its password is never saved). Run a fresh demonstration.")
    existing = json.loads((folder/"scenarios.json").read_text()) if args.continue_evidence else None
    user_id = existing["normal_paused"]["user_id"] if existing else "demo-"+uuid4().hex[:10]
    metadata = {"engine": args.engine, "user_id": user_id,
                "model": service.client.get('/api/meta').json()['model'] if args.server else 'sample-rules',
                "continued_from_saved_states": bool(existing)}
    (folder/'run_metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    results, checks = demonstrate(service,args.engine,user_id,on_record=capture,existing=existing)
    capture(results,checks)
    graph = service.client.get("/api/architecture").json() if args.server else service.architecture()
    (folder/"graph.mmd").write_text(graph["mermaid"],encoding="utf-8")
    print(f"Saved {len(results)-1} actual scenario states to {folder}")

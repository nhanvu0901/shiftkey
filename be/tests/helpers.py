import json


SAMPLES = {
    "n1": "swap_result",
    "n2": "swap_result",
    "n3": "team_schedule",
    "n4": "deadline",
    "n5": "deadline",
    "n6": "new_shift",
    "n7": "team_schedule",
    "n8": "not_related",
    "n9": "not_related",
    "n10": "swap_result",
    "n11": "new_shift",
    "n12": "new_shift",
}


def decisions(category="new_shift", confidence=0.95):
    return {
        "id": "decision-test", "model": "perplexity/pplx-decider-flash-v1.3:free",
        "answers": {
            "category": {"type": "choice", "choice": category, "confidence": confidence,
                         "probabilities": {category: 0.98}},
        },
        "usage": {"input_tokens": 100, "output_tokens": 0, "cost": 0.001},
    }


class SampleClient:
    def __init__(self):
        self.states = []

    def post_json(self, path, body):
        assert path == "/api/alpha/decisions"
        assert set(body["questions"]) == {"category"}
        state = json.loads(body["state"])
        self.states.append(state)
        return decisions(SAMPLES[state["id"]])


class SampleMatchingClient:
    """Fixed chat fixtures for integration tests, not a matching implementation."""

    def __init__(self):
        self.states = []

    def post_json(self, path, body):
        assert path == "/api/v1/chat/completions"
        state = json.loads(body["messages"][1]["content"])
        assert set(state) == {"notification", "calendar_events"}
        notification = state["notification"]
        self.states.append(notification)
        references = {
            "n1": [("Harbour Foods shift", "2026-10-24")],
            "n2": [("Harbour Foods shift", "2026-10-23")],
            "n3": [("Team bus to Saint John", "2026-10-23")],
            "n4": [], "n5": [],
            "n6": [("Harbour Foods shift", "2026-11-14")],
            "n7": [("Atlantic Winter Champs", "2026-11-28"), ("Atlantic Winter Champs", "2026-11-29")],
            "n10": [("Harbour Foods shift", "2026-10-24")],
            "n11": [("Harbour Foods shift", "2026-11-14")],
            "n12": [],
        }
        ids = [event["id"] for event in state["calendar_events"]
               if (event["title"], event["start"][:10]) in references[notification["id"]]]
        status = "partial" if notification["id"] in {"n3", "n7"} else "matched" if ids else "not_found"
        content = {
            "matched_event_ids": ids, "candidate_event_ids": [], "match_status": status,
            "needs_review": status != "matched", "reason": "Fixed test fixture.",
        }
        return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]}


class SampleDraftClient:
    def __init__(self):
        self.states = []

    def post_json(self, path, body):
        if path == "/api/alpha/decisions":
            state = json.loads(body["state"])
            self.states.append(state)
            return {"answers": {"draft_ok": {"type": "noul", "noul": .95}}}
        state = json.loads(body["messages"][1]["content"])
        self.states.append(state)
        shifts = [conflict["work_shift"] for conflict in state["conflicts"]]
        lines = [f"- {shift['start'][:10]} {shift['start'][11:16]}-{shift['end'][11:16]}" for shift in shifts]
        text = "Hi Dana, could we adjust these shifts because of required team commitments?\n" + "\n".join(lines) + "\nThank you, Chloe"
        return {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}


class SampleContextClient:
    def __init__(self):
        self.states = []

    def post_json(self, path, body):
        assert path == "/api/v1/chat/completions"
        state = json.loads(body["messages"][1]["content"])
        assert set(state) == {"notification"}
        self.states.append(state)
        changes = {
            "n6": {"change_type": "add", "new_start": "2026-11-14T10:00:00-04:00",
                   "new_end": "2026-11-14T16:00:00-04:00"},
            "n10": {"change_type": "covered", "old_start": "2026-10-24T09:00:00-03:00"},
            "n11": {"change_type": "reschedule", "old_start": "2026-11-14T10:00:00-04:00",
                    "new_start": "2026-11-14T18:00:00-04:00", "new_end": "2026-11-14T22:00:00-04:00"},
            "n12": {"change_type": "add", "new_start": "2026-10-25T10:00:00-03:00",
                    "new_end": "2026-10-25T16:00:00-03:00"},
        }
        change = changes.get(state["notification"]["id"])
        content = {"confirmed_change": change is not None, **(change or {})}
        return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]}


def review_reply(path, body, drafting, context):
    if path == "/api/v1/chat/completions" and "notification" in json.loads(body["messages"][1]["content"]):
        return context.post_json(path, body)
    if path == "/api/alpha/decisions":
        assert set(body["questions"]) == {"draft_ok"}
    return drafting.post_json(path, body)
